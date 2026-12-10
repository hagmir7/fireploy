"""Low-level cPanel client: login, security token, UAPI helper."""

from __future__ import annotations

import logging
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from django.conf import settings

from ..exceptions import CPanelAuthError, CPanelError, CPanelTimeout

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = (15, 60)  # (connect, read) seconds


class CPanelClient:
    """One authenticated cPanel session.

    Usage:
        with CPanelClient(username, password) as client:
            client.uapi("Mysql", "list_databases", method="GET")

    The password is only used for the login request and is never stored.
    """

    def __init__(
        self,
        username: str,
        password: str,
        *,
        base_url: str | None = None,
        verify_ssl: bool = True,
    ):
        self.username = username
        self._password = password
        self.base_url = (base_url or settings.CPANEL_BASE_URL).rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0"})
        self.session.verify = verify_ssl
        self.token = ""  # e.g. "/cpsess1234567890"

    # -- lifecycle ---------------------------------------------------------
    def __enter__(self) -> "CPanelClient":
        self.login()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self._password = ""
        self.session.close()

    # -- HTTP --------------------------------------------------------------
    def url(self, path: str) -> str:
        """Build an authenticated URL: base + security token + path."""
        return f"{self.base_url}{self.token}{path}"

    def request(
        self,
        method: str,
        path: str,
        *,
        timeout=DEFAULT_TIMEOUT,
        check: bool = True,
        **kwargs,
    ) -> requests.Response:
        url = path if path.startswith("http") else self.url(path)
        try:
            resp = self.session.request(method, url, timeout=timeout, **kwargs)
        except requests.exceptions.ReadTimeout as exc:
            raise CPanelTimeout(f"Timed out waiting for {url}") from exc
        except requests.exceptions.RequestException as exc:
            raise CPanelError(f"Network error: {exc}") from exc

        if check:
            if resp.status_code in (401, 403):
                raise CPanelAuthError("Session expired or access denied.")
            if resp.status_code >= 400:
                raise CPanelError(f"HTTP {resp.status_code} from {url}")
        return resp

    # -- authentication ----------------------------------------------------
    def login(self) -> None:
        login_page = self.base_url + "/"
        resp = self.request("GET", login_page, timeout=(15, 30))
        form = BeautifulSoup(resp.text, "html.parser").find("form", id="login_form")
        if form is None:
            raise CPanelError("Login form not found.")

        payload = {
            i["name"]: i.get("value", "")
            for i in form.find_all("input")
            if i.get("type") == "hidden" and i.get("name")
        }
        payload["user"] = self.username
        payload["pass"] = self._password

        resp = self.request(
            "POST",
            urljoin(login_page, form.get("action", "/login/")),
            params={"login_only": 1},
            data=payload,
            timeout=(15, 30),
            check=False,
        )
        try:
            result = resp.json()
        except ValueError as exc:
            raise CPanelError(
                f"Unexpected login response (HTTP {resp.status_code})."
            ) from exc

        if resp.status_code != 200 or "security_token" not in result:
            raise CPanelAuthError(
                f"Login failed: {result.get('message', 'invalid login')}"
            )

        self.token = result["security_token"]
        self._password = ""  # no longer needed
        logger.info("cPanel login OK for %s", self.username)

    # -- APIs --------------------------------------------------------------
    def uapi(
        self,
        module: str,
        func: str,
        *,
        method: str = "POST",
        timeout=(15, 120),
        **params,
    ):
        """Call a UAPI function and return its `data`."""
        path = f"/execute/{module}/{func}"
        kwargs = {"params": params} if method == "GET" else {"data": params}
        resp = self.request(method, path, timeout=timeout, **kwargs)
        try:
            body = resp.json()
        except ValueError as exc:
            raise CPanelError(f"{module}::{func}: response was not JSON.") from exc
        if not body.get("status"):
            errors = "; ".join(body.get("errors") or ["unknown error"])
            raise CPanelError(f"{module}::{func}: {errors}")
        return body.get("data")

    def api2(self, module: str, func: str, *, timeout=(15, 300), **params) -> dict:
        """Call a legacy API2 function and return the raw JSON body."""
        query = {
            "cpanel_jsonapi_apiversion": 2,
            "cpanel_jsonapi_module": module,
            "cpanel_jsonapi_func": func,
            **params,
        }
        resp = self.request("GET", "/json-api/cpanel", params=query, timeout=timeout)
        try:
            return resp.json()
        except ValueError as exc:
            raise CPanelError(f"{module}::{func}: response was not JSON.") from exc
