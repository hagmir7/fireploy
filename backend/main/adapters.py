from urllib.parse import urlsplit, urlunsplit

from allauth.headless.adapter import DefaultHeadlessAdapter
from django.utils.translation import get_language


class LocalizedHeadlessAdapter(DefaultHeadlessAdapter):
    """Keep verification/reset links and provider errors in the active language."""

    def get_frontend_url(self, urlname, **kwargs):
        url = super().get_frontend_url(urlname, **kwargs)
        locale = (get_language() or "en").split("-")[0]
        if url and locale in {"ar", "fr", "es"}:
            parsed = urlsplit(url)
            url = urlunsplit(parsed._replace(path=f"/{locale}{parsed.path}"))
        return url
