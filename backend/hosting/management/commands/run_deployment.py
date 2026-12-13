from django.core.management.base import BaseCommand, CommandError

from ...deploy import run_deployment
from ...models import Deployment


class Command(BaseCommand):
    help = "Run one deployment immediately after it is started by the project API."

    def add_arguments(self, parser):
        parser.add_argument("deployment_id", type=int)

    def handle(self, *args, **options):
        deployment = Deployment.objects.select_related("project", "project__technology").filter(
            pk=options["deployment_id"], status=Deployment.Status.RUNNING,
        ).first()
        if deployment is None:
            raise CommandError("The deployment is no longer running.")
        run_deployment(deployment)
