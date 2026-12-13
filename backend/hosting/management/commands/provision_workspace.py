from allauth.account.models import EmailAddress
from django.core.management.base import BaseCommand, CommandError

from ...services.workspace import WorkspaceProvisioningError, provision_workspace


class Command(BaseCommand):
    help = "Create or repair the workspace for a user with a verified email."

    def add_arguments(self, parser):
        parser.add_argument("user_id", type=int)

    def handle(self, *args, user_id, **options):
        if not EmailAddress.objects.filter(user_id=user_id, verified=True).exists():
            raise CommandError("The user must have a verified email address.")
        try:
            locations = provision_workspace(user_id)
        except WorkspaceProvisioningError as exc:
            raise CommandError(str(exc)) from exc
        if not locations:
            raise CommandError("Configure cPanel credentials or LOCAL_WORKSPACE_ROOT.")
        for location in locations:
            self.stdout.write(self.style.SUCCESS(f"Workspace ready at {location}"))
