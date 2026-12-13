import hashlib
import io
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from unittest.mock import patch
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import DeployConfig, Deployment, Project, Technology, Template, TemplateCategory


@skipUnless(shutil.which("bash"), "Deployment worker requires Bash")
class DeploymentWorkerTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        settings = self.settings(
            LOCAL_WORKSPACE_ROOT=str(root / "workspaces"), GIT_SOURCE_ROOT=root / "worker", MEDIA_ROOT=root / "uploads",
        )
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = get_user_model().objects.create_user(username="deployment-member")
        self.client = APIClient()
        self.client.force_login(self.user)
        technology = Technology.objects.create(name="PHP")
        template = Template.objects.create(
            name="PHP example", technology=technology, category=TemplateCategory.objects.create(name="Web"),
        )
        self.config = DeployConfig.objects.create(
            template=template, document_root="public", required_files=["public/index.php"],
            entry_point="public/index.php", env_defaults={"DEPLOY_LABEL": "template"},
            install_commands=['[ -f .env ] || printf "%s\n" "APP_KEY=fixture" > .env'],
            build_commands=['printf "%s\n" "$DEPLOY_LABEL" > public/build.txt'],
            post_deploy_commands=['cat public/build.txt'],
        )
        self.project = Project.objects.create(owner=self.user, technology=technology, template=template, name="Website")
        self.project.workspace_path.mkdir(parents=True)

    def start(self, revision):
        with (
            self.settings(DEPLOY_TRUSTED_SOURCES={str(self.project.uuid): revision}),
            patch("hosting.deploy.subprocess.Popen") as launch,
            patch("hosting.deploy.Thread") as watcher,
        ):
            response = self.client.post("/api/deployments/", {"project": self.project.pk}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        deployment = Deployment.objects.get(pk=response.json()["id"])
        self.assertEqual(deployment.status, Deployment.Status.RUNNING)
        self.assertEqual(launch.call_args.args[0][-2:], ["run_deployment", str(deployment.pk)])
        watcher.return_value.start.assert_called_once()
        return deployment

    def run_process(self, deployment, revision):
        with self.settings(DEPLOY_TRUSTED_SOURCES={str(self.project.uuid): revision}):
            call_command("run_deployment", deployment.pk, stdout=io.StringIO())

    def test_zip_worker_uses_frozen_commands_and_publishes_output(self):
        archive = io.BytesIO()
        with ZipFile(archive, "w") as files:
            files.writestr("site/public/index.php", "<?php echo 'test';")
        contents = archive.getvalue()
        self.project.source_archive.save("site.zip", SimpleUploadedFile("site.zip", contents))
        cgi_bin = self.project.workspace_path / "cgi-bin"
        cgi_bin.mkdir()
        previous = Deployment.objects.create(project=self.project)
        revision = hashlib.sha256(contents).hexdigest()
        deployment = self.start(revision)
        previous.refresh_from_db()
        self.assertEqual(previous.status, Deployment.Status.FAILED)
        self.config.build_commands = ["exit 7"]
        self.config.save(update_fields=["build_commands"])

        self.run_process(deployment, revision)
        deployment.refresh_from_db()
        self.assertEqual(deployment.status, Deployment.Status.SUCCESS, deployment.logs)
        self.assertIn("install step 1/1", deployment.logs)
        self.assertIn("build step 1/1", deployment.logs)
        self.assertIn("post deploy step 1/1", deployment.logs)
        self.assertEqual((self.project.workspace_path / "public/build.txt").read_text(), "template\n")
        self.assertEqual((self.project.workspace_path / ".env").read_text(), "APP_KEY=fixture\n")
        self.assertTrue(cgi_bin.is_dir())

    @skipUnless(shutil.which("git"), "Requires Git")
    def test_git_worker_checks_approved_revision_and_preserves_existing_env(self):
        root = self.project.workspace_path
        (root / "public").mkdir()
        (root / "public" / "index.php").write_text("<?php echo 'test';")
        (root / ".env").write_text("APP_KEY=existing\n")

        def git(*args):
            return subprocess.run(["git", *args], cwd=root, capture_output=True, check=True, text=True).stdout.strip()

        git("init", "-b", "main")
        git("add", "public/index.php")
        git("-c", "user.name=Test", "-c", "user.email=test@example.test", "commit", "-m", "Initial")
        self.project.source_type = Project.Source.GIT
        self.project.save(update_fields=["source_type"])

        rejected = self.start("a" * 40)
        self.run_process(rejected, "a" * 40)
        rejected.refresh_from_db()
        self.assertEqual(rejected.status, Deployment.Status.FAILED)
        self.assertIn("differs from the approved", rejected.logs)
        self.assertFalse((root / "public" / "build.txt").exists())

        revision = git("rev-parse", "HEAD")
        deployment = self.start(revision)
        self.run_process(deployment, revision)
        deployment.refresh_from_db()
        self.assertEqual(deployment.status, Deployment.Status.SUCCESS, deployment.logs)
        self.assertEqual((root / ".env").read_text(), "APP_KEY=existing\n")
        self.assertEqual((root / "public" / "build.txt").read_text(), "template\n")

    @override_settings(DEPLOY_TRUSTED_SOURCES={})
    def test_missing_approval_reports_failure_immediately(self):
        with patch("hosting.deploy.subprocess.Popen") as launch:
            response = self.client.post("/api/deployments/", {"project": self.project.pk}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["status"], Deployment.Status.FAILED)
        self.assertIn("No approved source revision", response.json()["logs"])
        launch.assert_not_called()
