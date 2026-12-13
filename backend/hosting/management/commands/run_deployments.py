from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ...deploy import run_deployment
from ...models import Deployment


class Command(BaseCommand):
    help = "Process queued deployments on a worker for operator-approved project sources."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=10, help="Maximum number of jobs to process.")

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit < 1:
            raise CommandError("--limit must be at least one.")
        if not settings.DEPLOY_TRUSTED_SOURCES:
            raise CommandError("Configure DEPLOY_TRUSTED_SOURCES in the deployment worker environment.")
        jobs = Deployment.objects.filter(
            status__in=[Deployment.Status.PENDING, Deployment.Status.RUNNING],
        ).select_related("project", "project__technology").order_by("date", "pk")
        processed = 0
        for deployment in jobs.iterator():
            if run_deployment(deployment):
                processed += 1
                if processed == limit:
                    break
        self.stdout.write(f"Processed {processed} deployment(s).")
