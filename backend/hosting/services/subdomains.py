"""Subdomain management (API2 SubDomain module)."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from ..exceptions import (
    CPanelError,
    CPanelTimeout,
    CPanelValidationError,
    ResourceAlreadyExists,
    ResourceNotFound,
)
from .client import CPanelClient
from .domains import DOMAIN_RE, DomainService, normalize_docroot

logger = logging.getLogger(__name__)

LABEL_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


@dataclass(frozen=True)
class Subdomain:
    fqdn: str          # blog.example.com
    label: str         # blog
    rootdomain: str    # example.com
    docroot: str       # public_html/blog.example.com (relative to home)


class SubdomainService:
    def __init__(self, client: CPanelClient):
        self.client = client

    # -- reading -----------------------------------------------------------
    def main_domain(self) -> str:
        data = self.client.uapi("DomainInfo", "domains_data", method="GET")
        return data["main_domain"]["domain"]

    def list_subdomains(self, *, include_addon_system: bool = False) -> list[Subdomain]:
        """List subdomains.

        By default the system subdomains cPanel creates for addon domains
        (e.g. intercocinacom.nepi6015.odns.fr) are hidden.
        """
        data = self.client.api2("SubDomain", "listsubdomains", timeout=(15, 60))
        self._check(data)
        rows = (data.get("cpanelresult") or {}).get("data") or []

        hidden = set() if include_addon_system else DomainService(self.client).system_subdomains()

        result = []
        for r in rows:
            fqdn = (r.get("domain") or "").lower()
            if not fqdn or fqdn in hidden:
                continue
            label = r.get("subdomain") or fqdn.split(".")[0]
            root = r.get("rootdomain") or fqdn.removeprefix(label + ".")
            path = r.get("basedir") or r.get("reldir") or r.get("dir") or ""
            result.append(
                Subdomain(fqdn=fqdn, label=label, rootdomain=root, docroot=self._relative(path))
            )
        return result

    def get(self, fqdn: str) -> Subdomain:
        fqdn = fqdn.strip().lower()
        for sub in self.list_subdomains(include_addon_system=True):
            if sub.fqdn == fqdn:
                return sub
        raise ResourceNotFound(f"{fqdn} is not a configured subdomain.")

    # -- writing -----------------------------------------------------------
    def create_subdomain(self, label: str, *, rootdomain: str | None = None,
                         docroot: str | None = None) -> Subdomain:
        """Create label.rootdomain (rootdomain defaults to the main domain).

        Raises ResourceAlreadyExists if it is already there.
        """
        label = label.strip().lower()
        if not LABEL_RE.match(label):
            raise CPanelValidationError(
                "Invalid subdomain label: letters, digits and '-' only "
                "(pass the root domain separately via rootdomain=)."
            )
        rootdomain = (rootdomain or self.main_domain()).strip().lower()
        if not DOMAIN_RE.match(rootdomain):
            raise CPanelValidationError(f"Invalid root domain: {rootdomain!r}")

        fqdn = f"{label}.{rootdomain}"
        if len(fqdn) > 253:
            raise CPanelValidationError("Subdomain name exceeds 253 characters.")
        docroot = normalize_docroot(docroot or f"public_html/{fqdn}")

        existing = {s.fqdn for s in self.list_subdomains(include_addon_system=True)}
        if fqdn in existing:
            raise ResourceAlreadyExists(f"{fqdn} already exists.")

        try:
            data = self.client.api2(
                "SubDomain", "addsubdomain",
                domain=label, rootdomain=rootdomain, dir=docroot, canoff=0,
            )
            self._check(data)
        except CPanelTimeout:
            logger.warning("Creating %s timed out; verifying in the list.", fqdn)

        try:
            return self.get(fqdn)
        except ResourceNotFound as exc:
            raise CPanelError(f"{fqdn} does not appear in the list after creation.") from exc

    def change_docroot(self, fqdn: str, docroot: str) -> Subdomain:
        """Change the document root of an existing subdomain."""
        docroot = normalize_docroot(docroot)
        sub = self.get(fqdn)  # raises ResourceNotFound

        data = self.client.api2(
            "SubDomain", "changedocroot",
            subdomain=sub.label, rootdomain=sub.rootdomain, dir=docroot,
        )
        self._check(data)

        updated = self.get(fqdn)
        if updated.docroot.strip("/") != docroot:
            raise CPanelError(
                f"cPanel accepted the request but the list still shows {updated.docroot!r}."
            )
        return updated

    # -- helpers -----------------------------------------------------------
    @staticmethod
    def _check(data: dict) -> None:
        result = data.get("cpanelresult") or {}
        if result.get("error"):
            raise CPanelError(f"Refused by cPanel: {result['error']}")
        rows = result.get("data") or [{}]
        if rows[0].get("result") == 0:
            raise CPanelError(f"Refused by cPanel: {rows[0].get('reason', 'unknown reason')}")

    def _relative(self, path: str) -> str:
        """Turn /home/<user>/public_html/x into public_html/x."""
        match = re.match(rf"^/home\d*/{re.escape(self.client.username)}/(.*)$", path)
        return (match.group(1) if match else path).strip("/")