from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, MagicMock
from uuid import UUID

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .exceptions import CPanelError, ResourceAlreadyExists, ResourceNotFound
from .models import DeployConfig, Domain, Project, Technology, Template, TemplateCategory
from .services import AddDomainResult, CreatedDatabase, DatabaseInfo, MySQLService
from .services.subdomains import Subdomain


@override_settings(CPANEL_USERNAME="test", CPANEL_PASSWORD="test-password")
class HostingManagementTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(username="manager", is_staff=True)
        self.member = get_user_model().objects.create_user(username="member")
        self.client = APIClient()
        self.client.force_login(self.staff)
        factory = patch("hosting.views._client")
        self.domain_client = factory.start()
        self.addCleanup(factory.stop)
        factory = patch("hosting.mysql_views._client")
        self.mysql_client = factory.start()
        self.addCleanup(factory.stop)
        service = patch("hosting.mysql_views.MySQLService")
        self.mysql = service.start().return_value
        self.addCleanup(service.stop)
        self.mysql.list_databases.return_value = [DatabaseInfo("test_site", 2048, ("test_user",))]
        self.mysql.create_database_with_user.return_value = CreatedDatabase("test_site", "test_user", "test-generated-secret", True)
        service = patch("hosting.views.DomainService")
        self.domains = service.start().return_value
        self.addCleanup(service.stop)
        self.domains.list_domains.return_value = []
        self.domains.add_domain.return_value = AddDomainResult("example.com", False, [])

    def test_profile_exposes_only_staff_capability(self):
        response = self.client.get("/api/auth/profile")
        self.assertTrue(response.json()["is_staff"])
        self.assertEqual(set(response.json()), {"id", "email", "is_staff"})
        self.client.force_login(self.member)
        self.assertFalse(self.client.get("/api/auth/profile").json()["is_staff"])

    def test_permissions_on_every_shared_account_view(self):
        for user in (None, self.member):
            self.client.logout()
            if user:
                self.client.force_login(user)
            for path in ("/api/domains/", "/api/subdomains/", "/api/zones/", "/api/mysql/databases/"):
                with self.subTest(user=user, path=path):
                    self.assertEqual(self.client.get(path).status_code, 403)
                    self.assertEqual(self.client.post(path, {}, format="json").status_code, 403)
            self.assertEqual(self.client.patch("/api/domains/example.com/docroot/", {}, format="json").status_code, 403)
            self.assertEqual(self.client.delete("/api/domains/example.com/").status_code, 403)
        self.domain_client.assert_not_called()
        self.mysql_client.assert_not_called()

    def test_mysql_list_and_creation_keep_secrets_out_of_list(self):
        response = self.client.get("/api/mysql/databases/")
        self.assertEqual(response.json(), {"count": 1, "results": [{"name": "test_site", "size_bytes": 2048, "users": ["test_user"]}]})
        self.assertIn("no-store", response["Cache-Control"])
        response = self.client.post("/api/mysql/databases/", {"name": "site"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.mysql.create_database_with_user.assert_called_once_with(name="site")
        self.assertEqual(response.json()["password"], "test-generated-secret")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(self.client.get("/api/mysql/databases").status_code, 200)

    def test_validation_and_provider_errors(self):
        for data in ([], {}, {"name": "../bad"}, {"name": ["bad"]}):
            self.assertEqual(self.client.post("/api/mysql/databases/", data, format="json").status_code, 400)
        self.mysql_client.assert_not_called()
        self.assertEqual(self.client.post("/api/domains/", {"domain": ["bad"]}, format="json").status_code, 400)
        self.assertEqual(self.client.patch("/api/domains/example.com/docroot/", {"docroot": "../outside"}, format="json").status_code, 400)
        self.domain_client.assert_not_called()
        self.mysql.create_database_with_user.side_effect = ResourceAlreadyExists("Duplicate")
        self.assertEqual(self.client.post("/api/mysql/databases/", {"name": "site"}, format="json").status_code, 409)
        self.mysql.list_databases.side_effect = CPanelError("Unavailable")
        self.assertEqual(self.client.get("/api/mysql/databases/").status_code, 502)

    def test_domain_aliases_and_pending_creation(self):
        self.assertEqual(self.client.get("/api/domains/").status_code, 200)
        self.assertEqual(self.client.get("/api/domains").status_code, 200)
        response = self.client.post("/api/domains/", {"domain": "Example.COM"}, format="json")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(self.domains.add_domain.call_args.args, ("example.com",))

    def test_mutations_require_session_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.staff)
        for path in ("/api/mysql/databases/", "/api/domains/"):
            self.assertEqual(client.post(path, {}, format="json").status_code, 403)
        self.assertEqual(client.patch("/api/domains/example.com/docroot/", {}, format="json").status_code, 403)
        self.assertEqual(client.delete("/api/domains/example.com/").status_code, 403)
        token = client.get("/api/auth/options").json()["csrfToken"]
        self.assertEqual(client.post("/api/mysql/databases/", {"name": "site"}, format="json", HTTP_X_CSRFTOKEN=token).status_code, 201)

    @override_settings(CPANEL_PASSWORD="")
    def test_missing_configuration(self):
        for path in ("/api/domains/", "/api/mysql/databases/"):
            self.assertEqual(self.client.get(path).status_code, 503)

    @override_settings(CPANEL_USERNAME="", CPANEL_PASSWORD="")
    def test_catalog_filters_and_project_workspace_contract(self):
        technology = Technology.objects.create(name="Python")
        category = TemplateCategory.objects.create(name="Web")
        other_category = TemplateCategory.objects.create(name="Other")
        path = "/api/templates/"
        response = self.client.post(path, {
            "name": "Starter",
            "technology": technology.pk,
            "category": category.pk,
            "deploy_config": {"document_root": "public", "required_files": ["index.html"]},
        }, format="json")
        self.assertEqual(response.status_code, 201)
        template_id = response.json()["id"]

        response = self.client.get(path, {"category": category.pk, "technology": technology.pk})
        self.assertEqual([row["id"] for row in response.json()], [template_id])
        self.assertEqual(self.client.get(path, {"category": other_category.pk}).json(), [])
        response = self.client.get(path, {"category": "invalid"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("category", response.json())

        self.client.force_login(self.member)
        state = {"revision": "a" * 40, "error": ""}
        with (
            TemporaryDirectory() as root,
            self.settings(LOCAL_WORKSPACE_ROOT=root),
            patch("hosting.views.sync_git_source", return_value=state) as sync,
        ):
            response = self.client.post("/api/projects/", {
                "name": "Sample",
                "technology": technology.pk,
                "template": template_id,
                "source_type": "git",
                "git_url": "https://github.com/example/project",
            }, format="json")
            self.assertEqual(response.status_code, 201, response.content)
            project = response.json()
            self.assertEqual(project["owner"], self.member.pk)
            self.assertEqual(UUID(project["uuid"]).version, 4)
            self.assertEqual(project["git_sync"], state)
            sync.assert_called_once()
            self.assertTrue((Path(root) / str(self.member.pk) / project["slug"]).is_dir())
            path = f"/api/projects/{project['uuid']}/"
            self.assertEqual(self.client.get(f"/api/projects/{project['id']}/").json()["uuid"], project["uuid"])
            renamed = self.client.patch(path, {"name": "New name"}, format="json")
            self.assertEqual(renamed.status_code, 200, renamed.content)
            self.assertEqual(renamed.json()["slug"], project["slug"])
            self.assertEqual(renamed.json()["uuid"], project["uuid"])
            self.assertEqual(self.client.post(f"{path}sync-source/").json(), state)
            self.assertEqual(sync.call_count, 2)

            self.client.force_login(get_user_model().objects.create_user(username="outsider"))
            self.assertEqual(self.client.get(path).status_code, 404)
            self.assertEqual(self.client.post(f"{path}sync-source/").status_code, 404)
            self.assertEqual(sync.call_count, 2)

    @override_settings(CPANEL_USERNAME="sc4agha6919", PLATFORM_DOMAIN="sites.example.test")
    def test_project_default_domain_uses_template_root_and_can_reconcile_existing_mapping(self):
        technology = Technology.objects.create(name="PHP")
        template = Template.objects.create(
            name="Laravel", technology=technology, category=TemplateCategory.objects.create(name="Web"),
        )
        DeployConfig.objects.create(template=template, document_root="public")
        payload = {
            "name": "Test website", "technology": technology.pk, "template": template.pk,
            "source_type": "git", "git_url": "https://github.com/example/project", "default_subdomain": "testwebsite",
        }
        self.client.force_login(self.member)
        self.assertEqual(self.client.get("/api/projects/domain-options/").json(), {"platform_domain": "sites.example.test"})
        with (
            patch("hosting.views.provision_workspace"),
            patch("hosting.views.sync_git_source", return_value={"revision": "", "error": ""}),
            patch("hosting.services.project_domains.CPanelClient") as client,
            patch("hosting.services.project_domains.SubdomainService") as service,
        ):
            subdomains = service.return_value
            fileman = client.return_value.__enter__.return_value.api2
            fileman.return_value = {"cpanelresult": {"event": {"result": 1}, "data": []}}
            subdomains.get.side_effect = ResourceNotFound("Missing")
            subdomains.create_subdomain.side_effect = CPanelError("Provider temporarily unavailable")
            response = self.client.post("/api/projects/", payload, format="json")
            self.assertEqual(response.status_code, 201, response.content)
            project = response.json()
            self.assertEqual(project["domain"], "testwebsite.sites.example.test")
            self.assertEqual(project["default_domain_status"], "pending")
            workspace = f"www/users/{self.member.pk}/{project['slug']}"
            docroot = f"{workspace}/public"
            self.assertEqual(project["docroot"], docroot)
            subdomains.create_subdomain.assert_not_called()
            retry = f"/api/projects/{project['id']}/retry-default-domain/"
            fileman.return_value["cpanelresult"]["data"] = [{"file": "public", "type": "link"}]
            self.assertEqual(self.client.post(retry).json()["default_domain_status"], "pending")
            subdomains.create_subdomain.assert_not_called()
            fileman.return_value["cpanelresult"]["data"] = [{"file": "public", "type": "dir"}]
            self.assertEqual(self.client.post(retry).json()["default_domain_status"], "failed")
            subdomains.create_subdomain.assert_called_once_with(
                "testwebsite", rootdomain="sites.example.test", docroot=f"public_html/{docroot[4:]}",
            )

            self.client.force_login(get_user_model().objects.create_user(username="another-member"))
            self.assertEqual(self.client.post(retry).status_code, 404)
            duplicate = self.client.post("/api/projects/", {**payload, "name": "Other"}, format="json")
            self.assertEqual(duplicate.status_code, 400)
            self.assertIn("default_subdomain", duplicate.json())
            self.assertEqual(Project.objects.count(), 1)

            self.client.force_login(self.member)
            subdomains.get.side_effect = None
            subdomains.get.return_value = Subdomain(project["domain"], "testwebsite", "sites.example.test", "public_html/other")
            self.assertEqual(self.client.post(retry).json()["default_domain_status"], "failed")
            subdomains.change_docroot.assert_not_called()

            Domain.objects.filter(name=project["domain"]).update(docroot=workspace, status=Domain.Status.ACTIVE)
            Project.objects.filter(pk=project["id"]).update(docroot=workspace)
            self.assertEqual(self.client.get(f"/api/projects/{project['id']}/").json()["default_domain_status"], "pending")
            subdomains.get.return_value = Subdomain(project["domain"], "testwebsite", "sites.example.test", workspace)
            subdomains.change_docroot.return_value = Subdomain(project["domain"], "testwebsite", "sites.example.test", docroot)
            response = self.client.post(retry).json()
            self.assertEqual(response["default_domain_status"], "active")
            self.assertEqual(response["docroot"], docroot)
            subdomains.change_docroot.assert_called_once_with(project["domain"], f"public_html/{docroot[4:]}")
            subdomains.create_subdomain.assert_called_once()


class MySQLRollbackTests(TestCase):
    def test_failed_grant_rolls_back_new_objects(self):
        client = MagicMock()
        def uapi(module, action, **kwargs):
            if action == "get_restrictions":
                return {"prefix": "test_", "max_database_name_length": 64, "max_username_length": 32}
            if action in ("list_databases", "list_users"):
                return []
            if action == "set_privileges_on_database":
                raise CPanelError("Grant failed")
        client.uapi.side_effect = uapi
        with self.assertRaises(CPanelError):
            MySQLService(client).create_database_with_user("site")
        actions = [call.args[1] for call in client.uapi.call_args_list]
        self.assertEqual(actions[-2:], ["delete_user", "delete_database"])
