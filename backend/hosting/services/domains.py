"""Addon-domain management (form scraping + API2 fallback)."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from ..exceptions import (
    CPanelError,
    CPanelTimeout,
    CPanelValidationError,
    ResourceAlreadyExists,
    ResourceNotFound,
)
from .client import CPanelClient

logger = logging.getLogger(__name__)

DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$"
)
MESSAGE_SELECTOR = ".alert-success, .alert-danger, .alert-warning, .error_notice, .cjt_validation_error"


def normalize_docroot(docroot: str) -> str:
    """Return a safe path relative to the home directory (no leading '/')."""
    docroot = docroot.strip().strip("/")
    if (
        not docroot
        or ".." in docroot.split("/")
        or not re.fullmatch(r"[\w.\-/]+", docroot)
    ):
        raise CPanelValidationError(
            "Invalid document root: use letters, digits, '.', '-', '_' and '/'."
        )
    return docroot


@dataclass(frozen=True)
class Domain:
    domain: str
    docroot: str
    redirect: str


@dataclass
class AddDomainResult:
    domain: str
    created: bool  # True once the domain shows up in the list
    messages: list[str] = field(default_factory=list)


class DomainService:
    ADDON_PATH = "/frontend/o2switch/addon/index.html"

    def __init__(
        self, client: CPanelClient, *, poll_checks: int = 8, poll_delay: int = 15
    ):
        self.client = client
        self.poll_checks = poll_checks
        self.poll_delay = poll_delay

    # -- reading -----------------------------------------------------------
    def list_domains(self) -> list[Domain]:
        resp = self.client.request(
            "GET", self.ADDON_PATH, params={"itemsperpage": 500}, timeout=(15, 30)
        )
        table = BeautifulSoup(resp.text, "html.parser").find("table", id="subdomaintbl")
        if table is None:
            return []

        domains = []
        for row in table.find_all("tr"):  # don't rely on <tbody>
            cells = row.find_all("td")
            if len(cells) < 3:
                continue
            link = cells[1].find("a", id=lambda x: x and x.endswith("_lnk"))
            domains.append(
                Domain(
                    domain=cells[0].get_text(strip=True),
                    docroot=link.get_text(strip=True) if link else "",
                    redirect=cells[2].get_text(strip=True),
                )
            )
        return domains

    def exists(self, domain: str) -> bool:
        return domain.lower() in {d.domain.lower() for d in self.list_domains()}

    # -- writing -----------------------------------------------------------
    def add_domain(
        self,
        domain: str,
        *,
        docroot: str | None = None,
        subdomain: str | None = None,
        ftp_user: str | None = None,
        ftp_password: str | None = None,
        method: str = "form",
        wait: bool = True,
    ) -> AddDomainResult:
        """Add an addon domain.

        method: "form" (scrapes the cPanel form) or "api" (API2, explicit errors).
        wait:   poll the list until the domain appears (slow; use a background task).
        Raises ResourceAlreadyExists if the domain is already configured.
        """
        domain = domain.strip().lower()
        if not DOMAIN_RE.match(domain):
            raise CPanelValidationError(f"Invalid domain name: {domain!r}")
        docroot = (docroot or f"public_html/{domain}").strip().lstrip("/")
        if ".." in docroot.split("/"):
            raise CPanelValidationError("Document root must not contain '..'.")
        subdomain = subdomain or domain.replace(".", "")
        if bool(ftp_user) != bool(ftp_password):
            raise CPanelValidationError(
                "Provide both ftp_user and ftp_password, or neither."
            )

        if self.exists(domain):
            raise ResourceAlreadyExists(f"{domain} is already configured.")

        if method == "api":
            messages = self._submit_api(domain, docroot, subdomain)
        elif method == "form":
            messages = self._submit_form(
                domain, docroot, subdomain, ftp_user, ftp_password
            )
        else:
            raise CPanelValidationError("method must be 'form' or 'api'.")

        created = self._wait_until_listed(domain) if wait else self.exists(domain)
        return AddDomainResult(domain=domain, created=created, messages=messages)

    def delete_domain(self, domain: str, *, method: str = "api") -> bool:
        """Remove an addon domain from the account.

        method: "api" (API2 deladdondomain, explicit errors) or
                "form" (replays the cPanel confirmation form).
        Files in the document root are NOT deleted by cPanel.
        Raises ResourceNotFound if the domain is not configured.
        Returns True once the domain is gone from the list.
        """
        domain = domain.strip().lower()
        if not DOMAIN_RE.match(domain):
            raise CPanelValidationError(f"Invalid domain name: {domain!r}")

        params = self._delete_params(domain)  # also proves the domain exists
        if method == "api":
            self._delete_api(params)
        elif method == "form":
            self._delete_form(params)
        else:
            raise CPanelValidationError("method must be 'form' or 'api'.")

        return not self.exists(domain)

    def _delete_params(self, domain: str) -> dict[str, str]:
        """Read the delete link of `domain` from the list page.

        It looks like confirmdodeldomain.html?domain=..&subdomain=..&user=..
        and contains the exact values cPanel expects.
        """
        resp = self.client.request(
            "GET", self.ADDON_PATH, params={"itemsperpage": 500}, timeout=(15, 30)
        )
        link = BeautifulSoup(resp.text, "html.parser").find(
            "a", id=f"lnkRemove_{domain}"
        )
        if link is None or not link.get("href"):
            raise ResourceNotFound(f"{domain} is not a configured addon domain.")

        query = parse_qs(urlparse(link["href"]).query)
        params = {k: v[0] for k, v in query.items()}
        if "domain" not in params or "subdomain" not in params:
            raise CPanelError(f"Unexpected delete link for {domain}: {link['href']}")
        return params

    def _delete_api(self, params: dict[str, str]) -> None:
        data = self.client.api2(
            "AddonDomain",
            "deladdondomain",
            domain=params["domain"],
            subdomain=params["subdomain"],
        )
        result = data.get("cpanelresult") or {}
        if result.get("error"):
            raise CPanelError(f"Refused by cPanel: {result['error']}")
        rows = result.get("data") or [{}]
        if rows[0].get("result") == 0:
            raise CPanelError(
                f"Refused by cPanel: {rows[0].get('reason', 'unknown reason')}"
            )

    def _delete_form(self, params: dict[str, str]) -> None:
        confirm_path = "/frontend/o2switch/addon/confirmdodeldomain.html"
        resp = self.client.request("GET", confirm_path, params=params, timeout=(15, 30))
        soup = BeautifulSoup(resp.text, "html.parser")

        form = next(
            (
                f
                for f in soup.find_all("form")
                if "dodeldomain" in (f.get("action") or "")
            ),
            None,
        )
        if form is None:
            raise CPanelError("Delete confirmation form not found; try method='api'.")

        payload = {
            i["name"]: i.get("value", "")
            for i in form.find_all("input")
            if i.get("type") == "hidden" and i.get("name")
        }
        button = form.find(attrs={"type": "submit"})
        if button is not None and button.get("name"):
            payload[button["name"]] = button.get("value", "")

        confirm_url = self.client.url(confirm_path)
        self.client.request(
            "POST",
            urljoin(confirm_url, form["action"]),
            data=payload,
            headers={"Referer": confirm_url},
            timeout=(15, 120),
        )

    def change_docroot(self, domain: str, docroot: str) -> Domain:
        """Change the document root of an addon domain.

        `docroot` is relative to the home directory (e.g. "public_html/site-v2").
        Raises ResourceNotFound if the domain is not configured and
        CPanelError if cPanel refuses or the new value is not reflected.
        """
        domain = domain.strip().lower()
        if not DOMAIN_RE.match(domain):
            raise CPanelValidationError(f"Invalid domain name: {domain!r}")
        docroot = normalize_docroot(docroot)

        sub, root = self._docroot_params(domain)
        data = self.client.api2(
            "SubDomain",
            "changedocroot",
            subdomain=sub,
            rootdomain=root,
            dir=docroot,
        )
        result = data.get("cpanelresult") or {}
        if result.get("error"):
            raise CPanelError(f"Refused by cPanel: {result['error']}")
        rows = result.get("data") or [{}]
        if rows[0].get("result") == 0:
            raise CPanelError(
                f"Refused by cPanel: {rows[0].get('reason', 'unknown reason')}"
            )

        updated = next(
            (d for d in self.list_domains() if d.domain.lower() == domain), None
        )
        if updated is None or updated.docroot.strip("/") != docroot:
            raise CPanelError(
                f"cPanel accepted the request but the list still shows "
                f"{updated.docroot if updated else 'no domain'}."
            )
        return updated

    def _docroot_params(self, domain: str) -> tuple[str, str]:
        """Return (subdomain, rootdomain) from the pencil icon of `domain`.

        The list page renders: start_change_docroot('dom','sub','root','docroot')
        """
        resp = self.client.request(
            "GET", self.ADDON_PATH, params={"itemsperpage": 500}, timeout=(15, 30)
        )
        link = BeautifulSoup(resp.text, "html.parser").find(
            "a", id=f"edit_domain_{domain}"
        )
        if link is None:
            raise ResourceNotFound(f"{domain} is not a configured addon domain.")

        match = re.search(
            r"start_change_docroot\('([^']*)','([^']*)','([^']*)'",
            link.get("onclick", ""),
        )
        if not match:
            raise CPanelError(f"Could not read edit parameters for {domain}.")
        return match.group(2), match.group(3)

    def system_subdomains(self) -> set[str]:
        """Full names of the system subdomains cPanel made for addon domains."""
        resp = self.client.request(
            "GET", self.ADDON_PATH, params={"itemsperpage": 500}, timeout=(15, 30)
        )
        names = set()
        soup = BeautifulSoup(resp.text, "html.parser")
        for a in soup.find_all("a", id=lambda x: x and x.startswith("lnkRemove_")):
            query = parse_qs(urlparse(a.get("href", "")).query)
            if query.get("fullsubdomain"):
                names.add(query["fullsubdomain"][0].lower())
        return names

    # -- internals ---------------------------------------------------------
    def _submit_form(
        self, domain, docroot, subdomain, ftp_user, ftp_password
    ) -> list[str]:
        page_url = self.client.url(self.ADDON_PATH)
        resp = self.client.request("GET", self.ADDON_PATH, timeout=(15, 30))
        form = BeautifulSoup(resp.text, "html.parser").find("form", id="mainform")
        if form is None:
            raise CPanelError("Add-domain form not found.")

        payload = {
            i["name"]: i.get("value", "")
            for i in form.find_all("input")
            if i.get("type") == "hidden" and i.get("name")
        }
        payload.update(
            {
                "domain": domain,
                "subdomain": subdomain,
                "dir": docroot,
                "go": "Ajouter un domaine",
            }
        )
        if ftp_user and ftp_password:
            payload.update(
                {
                    "create_ftp_account": "on",
                    "ftpuser": ftp_user,
                    "pass": ftp_password,
                    "pass2": ftp_password,
                }
            )

        try:
            resp = self.client.request(
                "POST",
                urljoin(page_url, form.get("action", "doadddomain.html")),
                data=payload,
                headers={"Referer": page_url},
                timeout=(15, 300),
            )
        except CPanelTimeout:
            logger.warning("Add domain %s timed out; it may still be running.", domain)
            return ["Server did not answer in time; it may still be working."]

        soup = BeautifulSoup(resp.text, "html.parser")
        return [
            t
            for m in soup.select(MESSAGE_SELECTOR)
            if (t := m.get_text(" ", strip=True))
        ]

    def _submit_api(self, domain, docroot, subdomain) -> list[str]:
        try:
            data = self.client.api2(
                "AddonDomain",
                "addaddondomain",
                newdomain=domain,
                dir=docroot,
                subdomain=subdomain,
            )
        except CPanelTimeout:
            return ["API call timed out; it may still be working."]

        rows = (data.get("cpanelresult") or {}).get("data") or [{}]
        row = rows[0]
        if row.get("result") == 0:
            raise CPanelError(
                f"Refused by cPanel: {row.get('reason', 'unknown reason')}"
            )
        return [row.get("reason", "")] if row.get("reason") else []

    def _wait_until_listed(self, domain: str) -> bool:
        """Poll the list. Never resubmits the form."""
        for attempt in range(1, self.poll_checks + 1):
            if self.exists(domain):
                return True
            logger.info("%s not listed yet (%s/%s)", domain, attempt, self.poll_checks)
            time.sleep(self.poll_delay)
        return False
