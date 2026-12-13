from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .database_credentials import connection_environment
from .models import DeployConfig, Project, Technology, Template, TemplateCategory, UserDatabase
from .services.mysql import CreatedDatabase


class ProjectDatabaseTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user(username="database-owner")
        self.outsider = users.create_user(username="other-customer")
        self.client = APIClient()
        self.client.force_login(self.owner)
        self.technology = Technology.objects.create(name="PHP")
        self.template = Template.objects.create(
            name="Laravel", technology=self.technology, category=TemplateCategory.objects.create(name="Backend"),
        )
        DeployConfig.objects.create(template=self.template, requires_database=True)
        self.route = "/api/workspace-databases/"

    def test_external_connection_is_private_and_can_be_selected(self):
        response = self.client.post(self.route, {
            "kind": "external", "label": "Office server", "host": "192.168.1.20", "port": 3307,
            "name": "filetools", "username": "app_user", "password": "test:db-pass",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertNotIn(b"test:db-pass", response.content)
        self.assertNotIn("password", response.json())
        database = UserDatabase.objects.get(pk=response.json()["id"])
        self.assertNotIn("test:db-pass", database.encrypted_password)
        self.assertEqual(connection_environment(database)["DB_PASSWORD"], "test:db-pass")

        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(self.route).json()["results"], [])
        project = Project.objects.create(owner=self.outsider, name="Foreign project", technology=self.technology, template=self.template)
        path = f"/api/projects/{project.uuid}/"
        self.assertEqual(self.client.patch(path, {"database": database.pk}, format="json").status_code, 400)

        self.client.force_login(self.owner)
        payload = {
            "name": "Laravel app", "technology": self.technology.pk, "template": self.template.pk,
            "source_type": "git", "git_url": "https://github.com/example/project",
        }
        self.assertIn("database", self.client.post("/api/projects/", payload, format="json").json())
        with patch("hosting.views.provision_workspace"), patch("hosting.views.sync_git_source", return_value={"revision": "", "error": ""}):
            response = self.client.post("/api/projects/", {**payload, "database": database.pk}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["database"], database.pk)
        self.assertNotIn(b"test:db-pass", response.content)

    @override_settings(CPANEL_USERNAME="hosting-account", CPANEL_PASSWORD="test-secret")
    def test_member_can_provision_without_access_to_shared_admin(self):
        self.assertEqual(self.client.get("/api/mysql/databases/").status_code, 403)
        with patch("hosting.database_views._client"), patch("hosting.database_views.MySQLService") as factory:
            service = factory.return_value
            service.create_database_with_user.return_value = CreatedDatabase("acct_database", "acct_user", "secret")
            response = self.client.post(self.route, {"kind": "managed", "label": "New project"}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["name"], "acct_database")
        self.assertNotIn("password", response.json())
        self.assertTrue(service.create_database_with_user.call_args.args[0].startswith("fp_"))
        self.assertEqual(UserDatabase.objects.get().owner, self.owner)
