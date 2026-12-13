import os
import re
import runpy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialLogin
from allauth.socialaccount.adapter import get_adapter
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings


AUTH = "/api/auth/browser/v1/"
PASSWORD = "River!Cloud-7319-spark"


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    CPANEL_USERNAME="",
    CPANEL_PASSWORD="",
    LOCAL_WORKSPACE_ROOT="",
)
class AuthenticationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client(enforce_csrf_checks=True)

    def request(self, path, data=None, method="post", client=None, language="en"):
        client = client or self.client
        options = client.get("/api/auth/options", HTTP_ACCEPT_LANGUAGE=language).json()
        return getattr(client, method)(
            AUTH + path, data=data or {}, content_type="application/json",
            HTTP_X_CSRFTOKEN=options["csrfToken"],
            HTTP_ACCEPT_LANGUAGE=language,
        )

    def make_user(self, verified=True):
        user = get_user_model().objects.create_user(username="member", email="member@example.com", password=PASSWORD)
        EmailAddress.objects.create(user=user, email=user.email, verified=verified, primary=True)
        return user

    def email_key(self, route):
        body = mail.outbox[-1].body
        link = re.search(r"https?://[^\s<>]+/" + route + r"\?key=[^\s<>]+", body)
        self.assertIsNotNone(link, body)
        return parse_qs(urlparse(link.group()).query)["key"][0]

    def login_rate_limits(self, debug):
        # Execute the real settings branch, rather than duplicating its policy here.
        path = Path(__file__).resolve().parents[1] / "main" / "settings.py"
        with patch.dict(os.environ, {"DEBUG": "True" if debug else "False"}):
            return runpy.run_path(str(path))["ACCOUNT_RATE_LIMITS"]

    def test_development_failed_logins_do_not_lock_out_correct_password(self):
        from allauth.account import app_settings
        user = self.make_user()
        with override_settings(DEBUG=True, ACCOUNT_RATE_LIMITS=self.login_rate_limits(True)):
            self.assertIsNone(app_settings.RATE_LIMITS["login_failed"])
            # Other account protections still use allauth defaults.
            self.assertTrue(app_settings.RATE_LIMITS["login"])
            self.assertTrue(app_settings.RATE_LIMITS["reset_password"])
            for _ in range(8):
                response = self.request("auth/login", {"email": user.email, "password": "incorrect"})
                self.assertEqual(response.status_code, 400)
                self.assertNotIn("too_many_login_attempts", [e["code"] for e in response.json().get("errors", [])])
            response = self.request("auth/login", {"email": user.email, "password": PASSWORD})
            self.assertEqual(response.status_code, 200, response.content)
            self.assertTrue(response.json()["meta"]["is_authenticated"])

    def test_production_lockout_remains_and_dev_ignores_existing_lockout(self):
        from allauth.account import app_settings
        user = self.make_user()
        with override_settings(DEBUG=False, ACCOUNT_RATE_LIMITS=self.login_rate_limits(False)):
            self.assertTrue(app_settings.RATE_LIMITS["login_failed"])
            for _ in range(5):
                response = self.request("auth/login", {"email": user.email, "password": "incorrect"})
                self.assertEqual(response.status_code, 400)
            response = self.request("auth/login", {"email": user.email, "password": PASSWORD})
            self.assertEqual(response.status_code, 400)
            self.assertIn("too_many_login_attempts", [e["code"] for e in response.json().get("errors", [])])
            self.assertFalse(self.client.get(AUTH + "auth/session").json()["meta"]["is_authenticated"])
        # Switching to development must work without flushing unrelated cache state.
        with override_settings(DEBUG=True, ACCOUNT_RATE_LIMITS=self.login_rate_limits(True)):
            response = self.request("auth/login", {"email": user.email, "password": PASSWORD})
            self.assertEqual(response.status_code, 200, response.content)
            self.assertTrue(response.json()["meta"]["is_authenticated"])

    def test_registration_verification_login_and_logout(self):
        response = self.request("auth/signup", {"email": "new@example.com", "password": PASSWORD})
        self.assertEqual(response.status_code, 401, response.content)
        self.assertFalse(response.json()["meta"]["is_authenticated"])
        self.assertEqual(len(mail.outbox), 1)
        user = get_user_model().objects.get(email="new@example.com")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotEqual(user.password, PASSWORD)
        self.assertEqual(self.client.get("/api/auth/profile").status_code, 403)
        response = self.request("auth/email/verify", {"key": self.email_key("verify-email")})
        self.assertIn(response.status_code, (200, 401), response.content)
        self.assertTrue(EmailAddress.objects.get(user=user).verified)
        response = self.request("auth/login", {"email": user.email.upper(), "password": PASSWORD})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["meta"]["is_authenticated"])
        self.assertTrue(response.cookies["sessionid"]["httponly"])
        self.assertEqual(self.client.get("/api/auth/profile").json()["email"], user.email)
        response = self.request("auth/session", method="delete")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.client.get("/api/auth/profile").status_code, 403)

    def test_login_and_logout_require_csrf(self):
        self.make_user()
        response = self.client.post(AUTH + "auth/login", {"email": "member@example.com", "password": PASSWORD}, content_type="application/json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.request("auth/login", {"email": "member@example.com", "password": PASSWORD}).status_code, 200)
        self.assertEqual(self.client.delete(AUTH + "auth/session").status_code, 403)

    @override_settings(CPANEL_USERNAME="sc4agha6919", CPANEL_PASSWORD="test-password")
    def test_workspace_is_created_only_after_successful_email_verification(self):
        with (
            TemporaryDirectory() as temporary_root,
            self.settings(LOCAL_WORKSPACE_ROOT=temporary_root),
            patch("hosting.services.workspace.CPanelClient") as client_class,
        ):
            client = client_class.return_value.__enter__.return_value

            def mkdir(module, operation, *, path, name, **kwargs):
                self.assertEqual((module, operation), ("Fileman", "mkdir"))
                return {"cpanelresult": {"event": {"result": 1}, "data": [{"name": name}]}}

            client.api2.side_effect = mkdir
            with self.captureOnCommitCallbacks(execute=True):
                self.request("auth/signup", {"email": "new@example.com", "password": PASSWORD})
                self.request("auth/email/verify", {"key": "invalid"})
            client_class.assert_not_called()

            user = get_user_model().objects.get(email="new@example.com")
            workspace = Path(temporary_root) / str(user.pk)
            self.assertFalse(workspace.exists())
            key = self.email_key("verify-email")
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    AUTH + "auth/email/verify", {"key": key}, content_type="application/json",
                )
                self.assertEqual(response.status_code, 403)
            client_class.assert_not_called()

            with self.captureOnCommitCallbacks(execute=True):
                response = self.request("auth/email/verify", {"key": key})
                self.assertIn(response.status_code, (200, 401))
                self.assertTrue(EmailAddress.objects.get(user=user).verified)
                client_class.assert_not_called()
                self.assertFalse(workspace.exists())

            self.assertEqual(list(workspace.iterdir()), [])
            self.assertEqual(
                [(call.kwargs["path"], call.kwargs["name"]) for call in client.api2.call_args_list],
                [
                    ("/home/sc4agha6919/www", "users"),
                    ("/home/sc4agha6919/www/users", str(user.pk)),
                ],
            )
            with self.captureOnCommitCallbacks(execute=True):
                self.request("auth/email/verify", {"key": key})
            self.assertEqual(client_class.call_count, 1)

    @override_settings(CPANEL_USERNAME="sc4agha6919", CPANEL_PASSWORD="test-password")
    def test_workspace_retry_recovers_partial_creation(self):
        user = self.make_user(verified=False)
        with patch("hosting.services.workspace.CPanelClient") as client_class:
            with self.assertRaisesMessage(CommandError, "must have a verified email"):
                call_command("provision_workspace", user.pk)
            client_class.assert_not_called()

            client = client_class.return_value.__enter__.return_value
            created = set()
            reject_user_directory = True

            def fileman(module, operation, **params):
                if operation == "mkdir":
                    directory = (params["path"], params["name"])
                    failed = directory in created or (
                        reject_user_directory and params["name"] == str(user.pk)
                    )
                    if not failed:
                        created.add(directory)
                    rows = [{"result": 0}] if failed else [{"name": params["name"]}]
                else:
                    rows = [
                        {"file": name, "type": "dir"}
                        for parent, name in created if parent == params["dir"]
                    ]
                return {"cpanelresult": {"event": {"result": 1}, "data": rows}}

            client.api2.side_effect = fileman
            with self.assertLogs("hosting.signals", level="ERROR"):
                with self.captureOnCommitCallbacks(execute=True):
                    self.request("auth/login", {"email": user.email, "password": PASSWORD})
                    response = self.request("auth/email/verify", {"key": self.email_key("verify-email")})
                    self.assertIn(response.status_code, (200, 401))

            workspace = ("/home/sc4agha6919/www/users", str(user.pk))
            self.assertIn(("/home/sc4agha6919/www", "users"), created)
            self.assertNotIn(workspace, created)
            self.assertTrue(EmailAddress.objects.get(user=user).verified)

            reject_user_directory = False
            call_command("provision_workspace", user.pk, stdout=StringIO())
            self.assertIn(workspace, created)

    @override_settings(CPANEL_USERNAME="sc4agha6919", CPANEL_PASSWORD="test-password")
    def test_local_workspace_failure_does_not_prevent_cpanel_provisioning(self):
        user = self.make_user()
        with TemporaryDirectory() as temporary_root:
            blocked_root = Path(temporary_root) / "users"
            blocked_root.touch()
            with (
                self.settings(LOCAL_WORKSPACE_ROOT=str(blocked_root)),
                patch("hosting.services.workspace.provision_cpanel_workspace") as provision,
            ):
                with self.assertRaisesMessage(CommandError, "Local workspace"):
                    call_command("provision_workspace", user.pk)
                provision.assert_called_once_with(user.pk, None)

    def test_unverified_email_cannot_log_in(self):
        self.make_user(verified=False)
        response = self.request("auth/login", {"email": "member@example.com", "password": PASSWORD})
        self.assertEqual(response.status_code, 401)
        self.assertFalse(response.json()["meta"]["is_authenticated"])

    def test_authenticated_item_writes_require_csrf_and_reject_foreign_origins(self):
        user = self.make_user()
        self.request("auth/login", {"email": user.email, "password": PASSWORD})
        csrf = self.client.get("/api/auth/options").json()["csrfToken"]
        self.assertEqual(self.client.post("/api/items/", {"title": "Item"}, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.post("/api/items/", {"title": "Item"}, content_type="application/json", HTTP_X_CSRFTOKEN=csrf, HTTP_ORIGIN="https://untrusted.example").status_code, 403)
        self.assertEqual(self.client.post("/api/items/", {"title": "Item"}, content_type="application/json", HTTP_X_CSRFTOKEN=csrf).status_code, 201)

    def test_weak_password_and_wrong_login_are_rejected(self):
        self.assertEqual(self.request("auth/signup", {"email": "new@example.com", "password": "password"}).status_code, 400)
        self.make_user()
        self.assertEqual(self.request("auth/login", {"email": "member@example.com", "password": "incorrect"}).status_code, 400)

    def test_password_reset_single_use_and_session_invalidation(self):
        user = self.make_user()
        self.request("auth/login", {"email": user.email, "password": PASSWORD})
        other = Client(enforce_csrf_checks=True)
        response = self.request("auth/password/request", {"email": user.email}, client=other)
        self.assertEqual(response.status_code, 200)
        key = self.email_key("reset-password")
        new_password = "Updated!Quartz-8217-flower"
        response = self.request("auth/password/reset", {"key": key, "password": new_password}, client=other)
        self.assertIn(response.status_code, (200, 401), response.content)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new_password))
        self.assertEqual(self.client.get("/api/auth/profile").status_code, 403)
        self.assertEqual(self.request("auth/password/reset", {"key": key, "password": PASSWORD}, client=other).status_code, 400)
        self.assertEqual(self.request("auth/login", {"email": user.email, "password": PASSWORD}, client=other).status_code, 400)
        self.assertEqual(self.request("auth/login", {"email": user.email, "password": new_password}, client=other).status_code, 200)

    def test_password_reset_does_not_disclose_unknown_accounts(self):
        self.make_user()
        known = self.request("auth/password/request", {"email": "member@example.com"})
        unknown = self.request("auth/password/request", {"email": "unknown@example.com"})
        self.assertEqual(known.status_code, unknown.status_code)
        self.assertEqual(known.json(), unknown.json())

    def test_invalid_reset_and_verification_keys_are_rejected(self):
        self.assertEqual(self.request("auth/password/reset", {"key": "invalid", "password": PASSWORD}).status_code, 400)
        self.assertEqual(self.request("auth/email/verify", {"key": "invalid"}).status_code, 400)

    def test_localized_verification_and_reset_links(self):
        for locale in ("en", "ar", "fr", "es"):
            with self.subTest(locale=locale):
                client = Client(enforce_csrf_checks=True)
                email = f"{locale}@example.com"
                response = self.request("auth/signup", {"email": email, "password": PASSWORD}, client=client, language=locale)
                self.assertEqual(response.status_code, 401, response.content)
                self.assertEqual(response.headers["Content-Language"], locale)
                prefix = "" if locale == "en" else f"/{locale}"
                self.assertIn(f"http://127.0.0.1:3000{prefix}/verify-email?key=", mail.outbox[-1].body)
                response = self.request("auth/email/verify", {"key": self.email_key("verify-email")}, client=client, language=locale)
                self.assertIn(response.status_code, (200, 401))
                self.assertTrue(EmailAddress.objects.get(email=email).verified)
                response = self.request("auth/password/request", {"email": email}, client=client, language=locale)
                self.assertEqual(response.status_code, 200)
                self.assertIn(f"http://127.0.0.1:3000{prefix}/reset-password?key=", mail.outbox[-1].body)

    def test_language_cookie_localizes_validation(self):
        self.client.cookies["django_language"] = "fr"
        response = self.request("auth/signup", {"email": "invalid", "password": PASSWORD})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.headers["Content-Language"], "fr")
        self.assertTrue(any("valide" in error["message"] for error in response.json()["errors"]))

    def test_unconfigured_providers_are_unavailable(self):
        with override_settings(SOCIALACCOUNT_PROVIDERS={"google": {}, "github": {}}):
            response = self.client.get("/api/auth/options")
            self.assertEqual(response.json()["providers"], {"google": False, "github": False})

    @override_settings(CPANEL_USERNAME="sc4agha6919", CPANEL_PASSWORD="test-password")
    def test_google_and_github_oauth_redirect_and_callback(self):
        for provider, adapter in (
            ("google", "allauth.socialaccount.providers.google.views.GoogleOAuth2Adapter.complete_login"),
            ("github", "allauth.socialaccount.providers.github.views.GitHubOAuth2Adapter.complete_login"),
        ):
            with self.subTest(provider=provider), override_settings(SOCIALACCOUNT_PROVIDERS={
                provider: {"APPS": [{"client_id": "test-client", "secret": "test-secret"}]},
            }):
                client = Client(enforce_csrf_checks=True)
                csrf = client.get("/api/auth/options").json()["csrfToken"]
                response = client.post(AUTH + "auth/provider/redirect", {
                    "provider": provider, "process": "login",
                    "callback_url": "http://127.0.0.1:3000/auth/callback", "csrfmiddlewaretoken": csrf,
                }, HTTP_X_FORWARDED_HOST="127.0.0.1:3000")
                self.assertEqual(response.status_code, 302, response.content)
                query = parse_qs(urlparse(response.url).query)
                self.assertEqual(query["redirect_uri"][0], f"http://127.0.0.1:3000/accounts/{provider}/login/callback/")
                email = f"{provider}@example.com"
                login = SocialLogin(
                    user=get_user_model()(email=email),
                    account=SocialAccount(provider=provider, uid="test-provider-user"),
                    email_addresses=[EmailAddress(email=email, verified=True, primary=True)],
                )
                def complete_login(request, app, token, **kwargs):
                    login.provider = get_adapter(request).get_provider(request, provider)
                    return login

                with (
                    patch("allauth.socialaccount.providers.oauth2.client.OAuth2Client.get_access_token", return_value={"access_token": "mock-token"}),
                    patch(adapter, side_effect=complete_login),
                    patch("hosting.signals.provision_workspace") as provision,
                    self.captureOnCommitCallbacks(execute=True),
                ):
                    callback = client.get(f"/accounts/{provider}/login/callback/", {"code": "mock-code", "state": query["state"][0]}, HTTP_X_FORWARDED_HOST="127.0.0.1:3000")
                provision.assert_called_once_with(get_user_model().objects.get(email=email).pk)
                self.assertEqual(callback.status_code, 302, callback.content)
                self.assertEqual(callback.url, "http://127.0.0.1:3000/auth/callback")
                self.assertTrue(client.get(AUTH + "auth/session").json()["meta"]["is_authenticated"])

    @override_settings(SOCIALACCOUNT_PROVIDERS={"google": {"APPS": [{"client_id": "test-client", "secret": "test-secret"}]}})
    def test_oauth_rejects_invalid_state_before_token_exchange(self):
        with patch("allauth.socialaccount.providers.oauth2.client.OAuth2Client.get_access_token") as exchange:
            response = self.client.get("/accounts/google/login/callback/", {"code": "fake", "state": "invalid"})
        self.assertEqual(response.status_code, 302)
        exchange.assert_not_called()
        self.assertFalse(SocialAccount.objects.exists())

    @override_settings(SOCIALACCOUNT_PROVIDERS={"google": {"APPS": [{"client_id": "test-client", "secret": "test-secret"}]}})
    def test_oauth_error_return_keeps_language(self):
        for locale in ("ar", "fr", "es"):
            with self.subTest(locale=locale):
                self.client.cookies["django_language"] = locale
                response = self.client.get("/accounts/google/login/callback/", {"code": "fake", "state": "invalid"})
                self.assertEqual(response.status_code, 302)
                self.assertEqual(urlparse(response.url).path, f"/{locale}/auth/callback")

    @override_settings(SOCIALACCOUNT_PROVIDERS={"google": {"APPS": [{"client_id": "test-client", "secret": "test-secret"}]}})
    def test_social_login_does_not_claim_an_existing_email(self):
        user = self.make_user()
        csrf = self.client.get("/api/auth/options").json()["csrfToken"]
        response = self.client.post(AUTH + "auth/provider/redirect", {
            "provider": "google", "process": "login", "callback_url": "http://127.0.0.1:3000/auth/callback", "csrfmiddlewaretoken": csrf,
        }, HTTP_X_FORWARDED_HOST="127.0.0.1:3000")
        state = parse_qs(urlparse(response.url).query)["state"][0]

        def complete_login(request, app, token, **kwargs):
            return SocialLogin(
                user=get_user_model()(email=user.email),
                account=SocialAccount(provider="google", uid="different-social-user"),
                provider=get_adapter(request).get_provider(request, "google"),
                email_addresses=[EmailAddress(email=user.email, verified=True, primary=True)],
            )

        with patch("allauth.socialaccount.providers.oauth2.client.OAuth2Client.get_access_token", return_value={"access_token": "mock-token"}), patch("allauth.socialaccount.providers.google.views.GoogleOAuth2Adapter.complete_login", side_effect=complete_login):
            response = self.client.get("/accounts/google/login/callback/", {"code": "mock-code", "state": state}, HTTP_X_FORWARDED_HOST="127.0.0.1:3000")
        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.client.get(AUTH + "auth/session").json()["meta"]["is_authenticated"])
        self.assertFalse(SocialAccount.objects.filter(user=user).exists())
