from dataclasses import asdict
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .exceptions import (CPanelConflict, CPanelError, CPanelTimeout,
                         CPanelValidationError, ResourceAlreadyExists, ResourceNotFound)
from .services import DnsRecord, RecordSpec, ZoneEditorService


@override_settings(CPANEL_USERNAME="account", CPANEL_PASSWORD="test-only")
class ZoneEndpointTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="dns-admin", is_staff=True)
        self.client = APIClient()
        self.client.force_login(self.user)
        self.record = DnsRecord("example.com", 3, "blog.example.com.", "A", 300, ("192.0.2.1",))
        self.snapshot = {**asdict(self.record), "data": list(self.record.data)}
        self.base = "/api/zones/example.com/"
        factory = patch("hosting.zone_views._client")
        self.factory = factory.start()
        self.addCleanup(factory.stop)
        service = patch("hosting.zone_views.ZoneEditorService")
        self.dns = service.start().return_value
        self.addCleanup(service.stop)
        self.dns.list_zones.return_value = ["example.com"]
        self.dns.list_records.return_value = [self.record]
        for method in ("add_record", "update_record", "upsert_record", "set_spf", "set_dmarc"):
            getattr(self.dns, method).return_value = self.record
        self.dns.bulk_edit.return_value = [self.record]
        self.dns.export_zone.return_value = "; zone example.com\n"

    def test_reads_and_export(self):
        self.assertEqual(self.client.get("/api/zones/").json(), {"count": 1, "results": ["example.com"]})
        result = self.client.get(self.base + "records/?type=a&name=blog")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["results"][0]["label"], "blog")
        self.dns.list_records.assert_called_with("example.com", type="A", name="blog")
        result = self.client.get(self.base + "export/")
        self.assertEqual(result.content, b"; zone example.com\n")
        self.assertIn("example.com.zone", result["Content-Disposition"])
        self.assertTrue(result["Content-Type"].startswith("text/plain"))
        self.assertEqual(self.client.get("/api/zones").status_code, 200)

    def test_add_all_supported_types(self):
        values = {"A": "192.0.2.1", "AAAA": "2001:db8::1", "CNAME": "target.example.com.",
                  "MX": "10 mail.example.com.", "TXT": "verification=abc", "SRV": "10 5 5060 sip.example.com.",
                  "CAA": "0 issue letsencrypt.org", "NS": "ns.example.com."}
        for kind, value in values.items():
            with self.subTest(kind=kind):
                result = self.client.post(self.base + "records/", {"name": "blog", "type": kind, "data": value}, format="json")
                self.assertEqual(result.status_code, 201, result.data)
                self.dns.add_record.assert_called_with("example.com", name="blog", type=kind, data=value, ttl=14400)

    def test_edit_delete_use_client_snapshot(self):
        result = self.client.patch(self.base + "records/3/", {"record": self.snapshot, "ttl": 600}, format="json")
        self.assertEqual(result.status_code, 200)
        self.dns.update_record.assert_called_with(self.record, ttl=600)
        result = self.client.delete(self.base + "records/3/", {"record": self.snapshot, "force": True}, format="json")
        self.assertEqual(result.status_code, 204)
        self.dns.delete_record.assert_called_with(self.record, force=True)

    def test_upsert_and_email_policies(self):
        self.assertEqual(self.client.put(self.base + "upsert/", {"name": "api", "type": "A", "data": "192.0.2.2"}, format="json").status_code, 200)
        for policy, value in (("spf", "v=spf1 -all"), ("dmarc", "v=DMARC1; p=quarantine")):
            self.assertEqual(self.client.put(self.base + policy + "/", {"value": value, "ttl": 300}, format="json").status_code, 200)
            getattr(self.dns, "set_" + policy).assert_called_with("example.com", value=value, ttl=300)

    def test_bulk_is_one_service_call(self):
        result = self.client.post(self.base + "bulk/", {"add": [{"name": "api", "type": "A", "data": "192.0.2.2"}], "edit": [{"record": self.snapshot, "ttl": 600}]}, format="json")
        self.assertEqual(result.status_code, 200, result.data)
        args, kwargs = self.dns.bulk_edit.call_args
        self.assertEqual(args, ("example.com",))
        self.assertEqual(kwargs["add"][0], RecordSpec("api", "A", "192.0.2.2"))
        self.assertEqual(kwargs["edit"][0].record, self.record)
        self.assertEqual(kwargs["edit"][0].ttl, 600)
        self.dns.bulk_edit.assert_called_once()
        self.dns.add_record.assert_not_called()

    def test_bad_inputs_before_provider_contact(self):
        for payload in ([], {}, {"name": "x", "type": "SOA", "data": "bad"},
                        {"name": "x", "type": "A", "data": "bad"},
                        {"name": "x", "type": "MX", "data": "65536 mail"},
                        {"name": "x", "type": "SRV", "data": "1 2 65536 sip"},
                        {"name": "x", "type": "TXT", "data": [None]},
                        {"name": "x", "type": "A", "data": "192.0.2.1", "ttl": 0}):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post(self.base + "records/", payload, format="json").status_code, 400)
        self.assertEqual(self.client.post(self.base + "bulk/", {}, format="json").status_code, 400)
        self.assertEqual(self.client.post(self.base + "bulk/", {"remove": [self.snapshot, self.snapshot]}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(self.base + "records/4/", {"record": self.snapshot, "ttl": 600}, format="json").status_code, 400)
        foreign = {**self.snapshot, "zone": "other.com"}
        self.assertEqual(self.client.delete(self.base + "records/3/", {"record": foreign}, format="json").status_code, 400)
        self.assertEqual(self.client.put(self.base + "dmarc/", {"value": "invalid"}, format="json").status_code, 400)
        self.assertEqual(self.client.get("/api/zones/invalid/records/").status_code, 400)
        self.factory.assert_not_called()

    def test_anonymous_and_nonstaff(self):
        ordinary = get_user_model().objects.create_user(username="ordinary-dns")
        for user in (None, ordinary):
            self.client.logout()
            if user:
                self.client.force_login(user)
            for path in ("/api/zones/", self.base + "records/", self.base + "export/"):
                self.assertEqual(self.client.get(path).status_code, 403)
            self.assertEqual(self.client.post(self.base + "bulk/", {}, format="json").status_code, 403)
        self.factory.assert_not_called()

    def test_csrf_on_all_write_methods(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(self.base + "records/", {}).status_code, 403)
        self.assertEqual(client.put(self.base + "spf/", {}).status_code, 403)
        self.assertEqual(client.patch(self.base + "records/3/", {}).status_code, 403)
        self.assertEqual(client.delete(self.base + "records/3/", {}).status_code, 403)
        token = client.get("/api/auth/options").json()["csrfToken"]
        result = client.post(self.base + "records/", {"name": "blog", "type": "A", "data": "192.0.2.1"}, format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(result.status_code, 201)

    def test_errors_and_missing_credentials(self):
        for error, code in ((CPanelConflict, 409), (ResourceAlreadyExists, 409), (ResourceNotFound, 404), (CPanelValidationError, 400), (CPanelTimeout, 504), (CPanelError, 502)):
            self.dns.list_records.side_effect = error("Failure")
            self.assertEqual(self.client.get(self.base + "records/").status_code, code)
        with override_settings(CPANEL_PASSWORD=""):
            self.assertEqual(self.client.get("/api/zones/").status_code, 503)


class ZoneServiceSafeguardTests(TestCase):
    def setUp(self):
        self.client = MagicMock()
        self.dns = ZoneEditorService(self.client)
        self.soa = DnsRecord("example.com", 0, "example.com.", "SOA", 300, ("ns", "admin", "123"))
        self.a = DnsRecord("example.com", 1, "blog.example.com.", "A", 300, ("192.0.2.1",))
        self.ns = DnsRecord("example.com", 2, "example.com.", "NS", 300, ("ns.example.com.",))

    def test_stale_snapshot_including_ttl(self):
        for stale in (DnsRecord(**{**asdict(self.a), "ttl": 600}), DnsRecord(**{**asdict(self.a), "zone": "other.com"})):
            with self.assertRaises(CPanelConflict):
                self.dns._current({1: self.a}, stale)

    def test_protected_records_duplicates_cname(self):
        with patch.object(self.dns, "_parse", return_value=([self.soa, self.a, self.ns], "123")):
            for record in (self.soa, self.ns):
                with self.assertRaises(CPanelValidationError):
                    self.dns.delete_record(record)
            with self.assertRaises(ResourceAlreadyExists):
                self.dns.add_record("example.com", "blog", "A", "192.0.2.1")
            with self.assertRaises(CPanelValidationError):
                self.dns.add_record("example.com", "blog", "CNAME", "target.example.com.")
        self.client.uapi.assert_not_called()

    def test_bulk_serial_one_call_and_verification(self):
        extra = DnsRecord("example.com", 3, "api.example.com.", "A", 300, ("192.0.2.2",))
        with patch.object(self.dns, "_parse", side_effect=[([self.soa], "123"), ([self.soa, self.a, extra], "124")]):
            result = self.dns.bulk_edit("example.com", add=[RecordSpec("blog", "A", "192.0.2.1", 300), RecordSpec("api", "A", "192.0.2.2", 300)])
        self.assertEqual(len(result), 3)
        self.client.uapi.assert_called_once()
        kwargs = self.client.uapi.call_args.kwargs
        self.assertEqual(kwargs["serial"], "123")
        self.assertIn("add-1", kwargs)
        with patch.object(self.dns, "_parse", side_effect=[([self.soa], "123"), ([self.soa], "124")]):
            with self.assertRaises(CPanelError):
                self.dns.add_record("example.com", "blog", "A", "192.0.2.1")

    def test_ignored_ttl_change_fails_verification(self):
        with patch.object(self.dns, "_parse", side_effect=[([self.soa, self.a], "123"), ([self.soa, self.a], "124")]):
            with self.assertRaises(CPanelError):
                self.dns.update_record(self.a, ttl=600)

    def test_serial_race_returns_conflict(self):
        self.client.uapi.side_effect = CPanelError("serial mismatch")
        with patch.object(self.dns, "_parse", return_value=([self.soa], "123")):
            with self.assertRaises(CPanelConflict):
                self.dns.add_record("example.com", "blog", "A", "192.0.2.1")

    def test_long_txt_and_forced_apex_ns_removal(self):
        from .services.zone_editor import normalize_data
        self.assertEqual([len(x) for x in normalize_data("TXT", "x" * 600, "example.com")], [255, 255, 90])
        with patch.object(self.dns, "_parse", side_effect=[([self.soa, self.ns], "123"), ([self.soa], "124")]):
            self.dns.delete_record(self.ns, force=True)
        self.client.uapi.assert_called_once()

    def test_provider_soa_serial_advances_after_verified_edit(self):
        soa_after = DnsRecord(**{**asdict(self.soa), "data": ("ns", "admin", "124")})
        changed = DnsRecord(**{**asdict(self.a), "ttl": 600})
        with patch.object(self.dns, "_parse", side_effect=[([self.soa, self.a], "123"), ([soa_after, changed], "124")]):
            result = self.dns.update_record(self.a, ttl=600)
        self.assertEqual(result.ttl, 600)
