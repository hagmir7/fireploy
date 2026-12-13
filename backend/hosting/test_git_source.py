import errno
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
                    if "clone" in args:
                        result = run(args, **kwargs)
                        fixture_git(Path(args[-1]), "remote", "set-url", "origin", url)
                        return result
                return run(args, **kwargs)

            with (
                self.settings(GIT_SOURCE_ROOT=root / "private", LOCAL_WORKSPACE_ROOT=str(root / "public"), GIT_WORKSPACE_CHECKOUTS=False),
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

                project.git_branch = "main"
                with self.settings(GIT_WORKSPACE_CHECKOUTS=True):
                    self.assertEqual(git_sync_report(project)["checkout"], str(checkout))
                    destination = root / "public" / "7" / project.slug
                    (destination / "cgi-bin").mkdir(parents=True)
                    self.assertEqual(sync_git_source(project), {"revision": updated, "error": "conflict"})
                    self.assertFalse(checkout.exists())
                    self.assertEqual((destination / "README.md").read_text(), "local edit")
                    self.assertTrue((destination / "cgi-bin").is_dir())
                    self.assertEqual(git_sync_report(project)["checkout"], str(destination))

                    fixture_git(destination, "restore", "README.md")
                    (destination / "host-file.txt").write_text("untracked host file")
                    (origin / "README.md").write_text("third")
                    fixture_git(origin, "commit", "-am", "Third commit")
                    latest = fixture_git(origin, "rev-parse", "HEAD")
                    self.assertEqual(sync_git_source(project), {"revision": latest, "error": ""})
                    self.assertEqual((destination / "README.md").read_text(), "third")
                    self.assertEqual((destination / "host-file.txt").read_text(), "untracked host file")

                    # The previous workspace layout put the checkout below source/<version>.
                    staged = destination.rename(root / "staged")
                    nested = destination / "source" / checkout.parent.name
                    nested.parent.mkdir(parents=True)
                    staged.rename(nested)
                    (destination / "existing.txt").write_text("keep this file")
                    self.assertEqual(sync_git_source(project)["error"], "workspace_occupied")
                    self.assertTrue((nested / ".git").is_dir())
                    self.assertEqual((destination / "existing.txt").read_text(), "keep this file")
                    self.assertEqual(git_sync_report(project)["checkout"], str(nested))
                    (destination / "existing.txt").unlink()
                    self.assertEqual(sync_git_source(project), {"revision": latest, "error": ""})
                    self.assertEqual((destination / "README.md").read_text(), "third")
                    self.assertFalse(nested.exists())

                    project.git_url = "https://github.com/example/another-project"
                    self.assertEqual(sync_git_source(project)["error"], "conflict")
                    self.assertEqual((destination / "README.md").read_text(), "third")
                    project.git_url = url

                    project.slug = "new-project"
                    new_checkout = root / "public" / "7" / project.slug
                    (new_checkout / "cgi-bin").mkdir(parents=True)
                    self.assertEqual(sync_git_source(project), {"revision": latest, "error": ""})
                    self.assertEqual((new_checkout / "README.md").read_text(), "third")
                    self.assertFalse(any((new_checkout / "cgi-bin").iterdir()))
                    self.assertFalse((checkout_directory(project) / "checkout").exists())

                    ignored = new_checkout / "incoming.txt"
                    ignored.write_text("local ignored content")
                    (new_checkout / ".git" / "info" / "exclude").write_text("incoming.txt\n")
                    (origin / "incoming.txt").write_text("upstream content")
                    fixture_git(origin, "add", "incoming.txt")
                    fixture_git(origin, "commit", "-m", "Track incoming file")
                    self.assertEqual(sync_git_source(project), {"revision": latest, "error": "conflict"})
                    self.assertEqual(ignored.read_text(), "local ignored content")
                    self.assertEqual(fixture_git(new_checkout, "rev-parse", "HEAD"), latest)

                    project.slug = "occupied-project"
                    occupied_cgi = root / "public" / "7" / project.slug / "cgi-bin"
                    occupied_cgi.mkdir(parents=True)
                    (occupied_cgi / "existing.txt").write_text("keep this file")
                    self.assertEqual(sync_git_source(project)["error"], "workspace_occupied")
                    self.assertEqual((occupied_cgi / "existing.txt").read_text(), "keep this file")

                    project.slug = "unsafe-project"
                    redirected = root / "public" / "7" / project.slug
                    redirected.symlink_to(root / "private", target_is_directory=True)
                    self.assertEqual(sync_git_source(project)["error"], "conflict")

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
            self.assertEqual(sync_git_source(project)["error"], "storage_path")

    def test_cpanel_root_checkout_requires_http_protection_setting(self):
        project = SimpleNamespace(
            git_url="https://github.com/example/project", git_branch="main",
            owner_id=7, slug="example-project",
        )
        with (
            TemporaryDirectory() as directory,
            self.settings(GIT_SOURCE_ROOT=directory, GIT_WORKSPACE_CHECKOUTS=True, GIT_PROJECT_ROOT_HTTP_PROTECTED=False),
            patch("hosting.services.git_source.Path.home", return_value=Path("/home/sc4agha6919")),
        ):
            self.assertEqual(sync_git_source(project), {"revision": "", "error": "workspace_protection"})

    def test_failed_workspace_move_keeps_the_existing_checkout_and_revision(self):
        project = SimpleNamespace(
            git_url="https://github.com/example/project", git_branch="main",
            owner_id=7, slug="example-project",
        )
        with TemporaryDirectory() as directory, self.settings(
            GIT_SOURCE_ROOT=Path(directory) / "state",
            LOCAL_WORKSPACE_ROOT=str(Path(directory) / "workspace"),
            GIT_WORKSPACE_CHECKOUTS=True,
        ):
            state_dir = checkout_directory(project)
            checkout = state_dir / "checkout"
            (checkout / ".git").mkdir(parents=True)
            revision = "a" * 40
            (state_dir / "state.json").write_text(f'{{"revision": "{revision}", "error": ""}}')
            for code, expected in ((errno.EXDEV, "storage_filesystem"), (errno.EACCES, "storage_permissions")):
                with patch.object(Path, "rename", side_effect=OSError(code, "Cannot move checkout")):
                    self.assertEqual(sync_git_source(project), {"revision": revision, "error": expected})
                self.assertEqual(git_sync_report(project)["checkout"], str(checkout))
