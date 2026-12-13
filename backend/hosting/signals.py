import logging

from allauth.account.models import EmailAddress
from allauth.account.signals import email_confirmed, user_signed_up
from django.db import transaction
from django.dispatch import receiver

from .services.workspace import WorkspaceProvisioningError, provision_workspace


logger = logging.getLogger(__name__)


def provision_after_commit(user_id, using):
    def provision():
        try:
            provision_workspace(user_id)
        except WorkspaceProvisioningError as exc:
            logger.error(
                "Workspace provisioning failed for user %s. %s Retry with provision_workspace %s.",
                user_id, exc, user_id,
            )

    transaction.on_commit(provision, using=using)


@receiver(email_confirmed)
def provision_confirmed_email(sender, email_address, **kwargs):
    provision_after_commit(email_address.user_id, email_address._state.db)


@receiver(user_signed_up)
def provision_verified_signup(sender, user, **kwargs):
    # OAuth signup can save an already verified address without email_confirmed.
    using = user._state.db
    if EmailAddress.objects.using(using).filter(user=user, verified=True).exists():
        provision_after_commit(user.pk, using)
