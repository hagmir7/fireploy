from django.core.management.base import BaseCommand

from hosting.models import Item


class Command(BaseCommand):
    help = "Create a demo item if it does not already exist."

    def handle(self, *args, **options):
        item, created = Item.objects.get_or_create(
            title="Hello from Django",
            defaults={"description": "This item travelled from SQLite through DRF to Next.js."},
        )
        action = "Created" if created else "Found"
        self.stdout.write(self.style.SUCCESS(f"{action} item {item.pk}: {item.title}"))
