from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import patch

from django.test import SimpleTestCase

from .services.git_source import checkout_directory, git_sync_report, git_sync_state, sync_git_source


@skipUnless(shutil.which("git"), "Requires Git")
class GitSourceTests(SimpleTestCase):
    def test_clone_pull_and_preserve_local_edits(self):
        run = subprocess.run

        def fixture_git(cwd, *args):
            return run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

        with TemporaryDirectory() as directory:
            root = Path(directory)
            origin = root / "origin"
            origin.mkdir()
            fixture_git(origin, "init", "-b", "main")
            fixture_git(origin, "config", "user.email", "tests@example.test")
            fixture_git(origin, "config", "user.name", "Fireploy test")
            (origin / "README.md").write_text("first")
            fixture_git(origin, "add", "README.md")
            fixture_git(origin, "commit", "-m", "First commit")
            initial = fixture_git(origin, "rev-parse", "HEAD")

            url = "https://github.com/example/project.git"
            project = SimpleNamespace(git_url=url, git_branch="main", owner_id=7, slug="example-project")

            def use_local_fixture(args, **kwargs):
                if url in args:
                    args = [origin.as_uri() if arg == url else arg for arg in args]
                    kwargs["env"]["GIT_ALLOW_PROTOCOL"] = "file"
                return run(args, **kwargs)

            with (
                self.settings(GIT_SOURCE_ROOT=root / "private", LOCAL_WORKSPACE_ROOT=str(root / "public")),
                patch("hosting.services.git_source.subprocess.run", side_effect=use_local_fixture),
            ):
                self.assertEqual(sync_git_source(project), {"revision": initial, "error": ""})
                checkout = checkout_directory(project) / "checkout"
                self.assertEqual((checkout / "README.md").read_text(), "first")
                self.assertEqual(git_sync_report(project)["checkout"], str(checkout))
                with patch("hosting.services.git_source.Path.home", return_value=root):
                    self.assertEqual(git_sync_report(project)["checkout"], f"~/{checkout.relative_to(root).as_posix()}")

                (origin / "README.md").write_text("second")
                fixture_git(origin, "commit", "-am", "Second commit")
                updated = fixture_git(origin, "rev-parse", "HEAD")
                self.assertEqual(sync_git_source(project), {"revision": updated, "error": ""})
                self.assertEqual(git_sync_state(project)["revision"], updated)
                self.assertEqual((checkout / "README.md").read_text(), "second")
                self.assertEqual(sync_git_source(project)["revision"], updated)

                (checkout / "README.md").write_text("local edit")
                self.assertEqual(sync_git_source(project), {"revision": updated, "error": "conflict"})
                self.assertEqual((checkout / "README.md").read_text(), "local edit")

                project.git_branch = "unknown"
                self.assertEqual(sync_git_source(project), {"revision": "", "error": "failed"})
                self.assertFalse((checkout_directory(project) / "checkout").exists())
                fixture_git(origin, "branch", "unknown")
                self.assertEqual(sync_git_source(project), {"revision": updated, "error": ""})

    def test_rejects_hosts_and_public_checkout_storage(self):
        project = SimpleNamespace(
            git_url="https://not-github.example/project/repo", git_branch="main",
            owner_id=7, slug="example-project",
        )
        self.assertEqual(sync_git_source(project)["error"], "unsupported")
        project.git_url = "https://github.com/example/project"
        with TemporaryDirectory() as directory, self.settings(
            GIT_SOURCE_ROOT=Path(directory) / "sources", LOCAL_WORKSPACE_ROOT=directory,
        ):
            self.assertEqual(sync_git_source(project)["error"], "unavailable")
