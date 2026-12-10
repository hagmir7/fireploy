from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .exceptions import (CPanelError, CPanelTimeout, CPanelValidationError,
                         ResourceAlreadyExists, ResourceNotFound)
from .services.subdomains import Subdomain, SubdomainService


@override_settings(CPANEL_USERNAME="test-account", CPANEL_PASSWORD="test-password")
class SubdomainEndpointTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(username="admin", is_staff=True)
        self.client = APIClient()
        self.client.force_login(self.staff)
        self.sub = Subdomain("blog.example.com", "blog", "example.com", "public_html/blog")
        client_patch = patch("hosting.views._client")
        self.client_factory = client_patch.start()
        self.addCleanup(client_patch.stop)
        service_patch = patch("hosting.views.SubdomainService")
        self.service = service_patch.start().return_value
        self.addCleanup(service_patch.stop)
        self.service.list_subdomains.return_value = [self.sub]
        self.service.create_subdomain.return_value = self.sub
        self.service.change_docroot.return_value = self.sub

    def test_list_and_include_system_option(self):
        response = self.client.get("/api/subdomains/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["fqdn"], self.sub.fqdn)
        self.assertEqual(response.json()["count"], 1)
        self.service.list_subdomains.assert_called_once_with(include_addon_system=False)
        self.assertEqual(self.client.get("/api/subdomains?include_addon_system=true").status_code, 200)
        self.service.list_subdomains.assert_called_with(include_addon_system=True)
        self.assertEqual(self.client.get("/api/subdomains/?include_addon_system=garbage").status_code, 400)

    def test_create_and_defaults(self):
        response = self.client.post("/api/subdomains/", {"label": " BLOG ", "rootdomain": "Example.COM", "docroot": "/public_html/blog/"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.service.create_subdomain.assert_called_once_with(label="blog", rootdomain="example.com", docroot="public_html/blog")
        self.assertEqual(self.client.post("/api/subdomains", {"label": "shop"}, format="json").status_code, 201)
        self.service.create_subdomain.assert_called_with(label="shop")

    def test_edit_docroot(self):
        for url in ("/api/subdomains/BLOG.example.com/docroot/", "/api/subdomains/blog.example.com/docroot"):
            self.assertEqual(self.client.patch(url, {"docroot": "public_html/blog"}, format="json").status_code, 200)
        self.service.change_docroot.assert_called_with("blog.example.com", docroot="public_html/blog")

    def test_invalid_inputs_do_not_contact_cpanel(self):
        for payload in ({}, {"label": "bad.label"}, {"label": "-bad"}, {"label": "b", "rootdomain": "invalid"}, {"label": "b", "docroot": "../outside"}, {"label": "b", "docroot": []}, []):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post("/api/subdomains/", payload, format="json").status_code, 400)
        for payload in ({}, {"docroot": "public_html/../outside"}, {"docroot": ""}):
            self.assertEqual(self.client.patch("/api/subdomains/blog.example.com/docroot/", payload, format="json").status_code, 400)
        self.assertEqual(self.client.patch("/api/subdomains/invalid/docroot/", {"docroot": "public_html"}, format="json").status_code, 400)
        self.client_factory.assert_not_called()

    def test_anonymous_and_nonstaff_are_denied(self):
        user = get_user_model().objects.create_user(username="ordinary")
        for account in (None, user):
            self.client.logout()
            if account:
                self.client.force_login(account)
            self.assertEqual(self.client.get("/api/subdomains/").status_code, 403)
            self.assertEqual(self.client.post("/api/subdomains/", {"label": "blog"}).status_code, 403)
            self.assertEqual(self.client.patch("/api/subdomains/blog.example.com/docroot/", {"docroot": "public_html/blog"}).status_code, 403)
        self.client_factory.assert_not_called()

    def test_session_mutations_require_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.staff)
        self.assertEqual(client.post("/api/subdomains/", {"label": "blog"}).status_code, 403)
        self.assertEqual(client.patch("/api/subdomains/blog.example.com/docroot/", {"docroot": "public_html/blog"}).status_code, 403)
        token = client.get("/api/auth/options").json()["csrfToken"]
        self.assertEqual(client.post("/api/subdomains/", {"label": "blog"}, HTTP_X_CSRFTOKEN=token).status_code, 201)
        self.assertEqual(client.patch("/api/subdomains/blog.example.com/docroot/", {"docroot": "public_html/blog"}, format="json", HTTP_X_CSRFTOKEN=token).status_code, 200)

    def test_service_errors(self):
        for error, expected in ((CPanelValidationError, 400), (ResourceAlreadyExists, 409), (ResourceNotFound, 404), (CPanelTimeout, 504), (CPanelError, 502)):
            with self.subTest(error=error):
                self.service.create_subdomain.side_effect = error("Failed")
                self.assertEqual(self.client.post("/api/subdomains/", {"label": "blog"}).status_code, expected)
                self.service.change_docroot.side_effect = error("Failed")
                self.assertEqual(self.client.patch("/api/subdomains/blog.example.com/docroot/", {"docroot": "public_html/blog"}, format="json").status_code, expected)
        self.service.list_subdomains.side_effect = CPanelTimeout("Timeout")
        self.assertEqual(self.client.get("/api/subdomains/").status_code, 504)

    @override_settings(CPANEL_PASSWORD="")
    def test_missing_configuration(self):
        self.assertEqual(self.client.get("/api/subdomains/").status_code, 503)
        self.assertEqual(self.client.post("/api/subdomains/", {"label": "blog"}).status_code, 503)
        self.client_factory.assert_not_called()


class SubdomainServiceTests(TestCase):
    def test_listing_reports_provider_failure(self):
        client = MagicMock()
        client.api2.return_value = {"cpanelresult": {"error": "Access denied"}}
        with self.assertRaises(CPanelError):
            SubdomainService(client).list_subdomains()
        client.request.assert_not_called()

    def test_overlong_fqdn_is_rejected(self):
        client = MagicMock()
        root = ".".join(["a" * 63] * 3 + ["com"])
        with self.assertRaises(CPanelValidationError):
            SubdomainService(client).create_subdomain("b" * 63, rootdomain=root)
        client.api2.assert_not_called()
