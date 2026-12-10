"""MySQL database + user management through UAPI."""

from __future__ import annotations

import logging
import re
import secrets
import string
from dataclasses import dataclass, field

from ..exceptions import CPanelError, CPanelValidationError, ResourceAlreadyExists
from .client import CPanelClient

logger = logging.getLogger(__name__)

NAME_RE = re.compile(r"[A-Za-z0-9_]+")


@dataclass(frozen=True)
class DatabaseInfo:
    name: str
    size_bytes: int
    users: tuple[str, ...]

    @property
    def size_mb(self) -> float:
        return self.size_bytes / 1024 / 1024


@dataclass(frozen=True)
class CreatedDatabase:
    database: str
    user: str
    password: str = field(repr=False)  # keep out of logs
    password_generated: bool = False
    host: str = "localhost"
    port: int = 3306

    def env_vars(self) -> dict[str, str]:
        return {
            "DB_CONNECTION": "mysql",
            "DB_HOST": self.host,
            "DB_PORT": str(self.port),
            "DB_DATABASE": self.database,
            "DB_USERNAME": self.user,
            "DB_PASSWORD": self.password,
        }


class MySQLService:
    def __init__(self, client: CPanelClient):
        self.client = client

    # -- reading -----------------------------------------------------------
    def restrictions(self) -> dict:
        return self.client.uapi("Mysql", "get_restrictions", method="GET")

    def list_databases(self) -> list[DatabaseInfo]:
        rows = self.client.uapi(
            "Mysql", "list_databases", method="GET", timeout=(15, 60)
        )
        return [
            DatabaseInfo(
                name=r["database"],
                size_bytes=int(r.get("disk_usage") or 0),
                users=tuple(r.get("users") or ()),
            )
            for r in rows
        ]

    def list_users(self) -> list[str]:
        rows = self.client.uapi("Mysql", "list_users", method="GET")
        return [r["user"] for r in rows]

    # -- writing -----------------------------------------------------------
    def create_database_with_user(
        self, name: str, *, user: str | None = None, password: str | None = None
    ) -> CreatedDatabase:
        """Create a database, a user, and grant ALL PRIVILEGES.

        `name` and `user` may be given with or without the account prefix.
        If a step fails, objects created by this call are removed again.
        """
        limits = self.restrictions()
        prefix = limits.get("prefix") or ""
        database = self._full_name(
            prefix, name, limits["max_database_name_length"], "database name"
        )
        db_user = self._full_name(
            prefix, user or name, limits["max_username_length"], "user name"
        )

        generated = not password
        password = password or self.generate_password()

        # Check both first so nothing existing is modified
        if database in {d.name for d in self.list_databases()}:
            raise ResourceAlreadyExists(f"Database {database} already exists.")
        if db_user in set(self.list_users()):
            raise ResourceAlreadyExists(f"User {db_user} already exists.")

        created_db = created_user = False
        try:
            self.client.uapi("Mysql", "create_database", name=database)
            created_db = True
            self.client.uapi("Mysql", "create_user", name=db_user, password=password)
            created_user = True
            self.client.uapi(
                "Mysql",
                "set_privileges_on_database",
                user=db_user,
                database=database,
                privileges="ALL PRIVILEGES",
            )
        except CPanelError:
            self._rollback(
                database if created_db else None, db_user if created_user else None
            )
            raise

        return CreatedDatabase(
            database=database,
            user=db_user,
            password=password,
            password_generated=generated,
        )

    # -- helpers -----------------------------------------------------------
    @staticmethod
    def generate_password(length: int = 20) -> str:
        groups = [
            string.ascii_lowercase,
            string.ascii_uppercase,
            string.digits,
            "_-!@%+=",
        ]
        chars = [secrets.choice(g) for g in groups]
        chars += [secrets.choice("".join(groups)) for _ in range(length - len(chars))]
        secrets.SystemRandom().shuffle(chars)
        return "".join(chars)

    @staticmethod
    def _full_name(prefix: str, name: str, max_length: int, label: str) -> str:
        name = name.strip().removeprefix(prefix)
        if not NAME_RE.fullmatch(name):
            raise CPanelValidationError(
                f"Invalid {label}: use letters, digits and underscores."
            )
        result = prefix + name
        if len(result) > max_length:
            raise CPanelValidationError(
                f"{label.capitalize()} is too long (max {max_length} characters with the prefix)."
            )
        return result

    def _rollback(self, database: str | None, user: str | None) -> None:
        for func, key, value in (
            ("delete_user", "name", user),
            ("delete_database", "name", database),
        ):
            if not value:
                continue
            try:
                self.client.uapi("Mysql", func, **{key: value})
                logger.info("Rolled back %s %s", func, value)
            except CPanelError:
                logger.exception("Rollback failed: %s %s", func, value)
