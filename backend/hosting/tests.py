from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from .models import Item


class ApiTests(APITestCase):
    def test_health(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_item_crud(self):
        self.client.force_authenticate(get_user_model().objects.create_user(username="tester"))
        response = self.client.post(
            reverse("item-list"),
            {"title": "Test item", "description": "Created through the API"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        detail_url = reverse("item-detail", args=[response.json()["id"]])
        self.assertEqual(self.client.get(reverse("item-list")).json()[0]["title"], "Test item")
        self.assertEqual(self.client.get(detail_url).status_code, 200)
        response = self.client.patch(detail_url, {"title": "Updated"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["title"], "Updated")
        self.assertEqual(self.client.delete(detail_url).status_code, 204)
        self.assertFalse(Item.objects.exists())

    def test_blank_title_is_rejected(self):
        self.client.force_authenticate(get_user_model().objects.create_user(username="tester"))
        response = self.client.post(reverse("item-list"), {"title": ""}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_anonymous_users_cannot_modify_items(self):
        self.assertEqual(self.client.get(reverse("item-list")).status_code, 200)
        self.assertEqual(self.client.post(reverse("item-list"), {"title": "Not allowed"}, format="json").status_code, 403)

    @override_settings(CORS_ALLOWED_ORIGINS=["http://localhost:3000"])
    def test_cors(self):
        allowed = self.client.get(reverse("item-list"), HTTP_ORIGIN="http://localhost:3000")
        self.assertEqual(allowed["Access-Control-Allow-Origin"], "http://localhost:3000")
        denied = self.client.get(reverse("item-list"), HTTP_ORIGIN="http://localhost:9999")
        self.assertNotIn("Access-Control-Allow-Origin", denied)
        preflight = self.client.options(
            reverse("item-list"),
            HTTP_ORIGIN="http://localhost:3000",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type",
        )
        self.assertEqual(preflight.status_code, 200)
        self.assertIn("POST", preflight["Access-Control-Allow-Methods"])

    def test_seed_is_repeatable(self):
        call_command("seed_demo", verbosity=0)
        call_command("seed_demo", verbosity=0)
        self.assertEqual(Item.objects.filter(title="Hello from Django").count(), 1)
