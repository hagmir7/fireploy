"""Advanced DNS Zone Editor (UAPI DNS::parse_zone / DNS::mass_edit_zone)."""

from __future__ import annotations

import base64
import ipaddress
import json
import logging
import re
from collections import Counter
from dataclasses import dataclass

from ..exceptions import (
    CPanelConflict,
    CPanelError,
    CPanelValidationError,
    ResourceAlreadyExists,
    ResourceNotFound,
)
from .client import CPanelClient
from .domains import DOMAIN_RE

logger = logging.getLogger(__name__)

DEFAULT_TTL = 14400
SUPPORTED_TYPES = {"A", "AAAA", "CNAME", "MX", "TXT", "SRV", "CAA", "NS"}
LABEL_RE = re.compile(r"^(\*|[a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?)$")


# --------------------------------------------------------------------------
# Data classes
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class DnsRecord:
    zone: str
    line_index: int  # position in the zone file; changes after every edit
    name: str  # fully qualified, lowercase, trailing dot
    type: str
    ttl: int
    data: tuple[str, ...]

    @property
    def label(self) -> str:
        """Name relative to the zone ('@' for the apex)."""
        zone = self.zone.lower().rstrip(".") + "."
        if self.name == zone:
            return "@"
        return self.name.removesuffix("." + zone)

    @property
    def value(self) -> str:
        return "".join(self.data) if self.type == "TXT" else " ".join(self.data)

    def key(self) -> tuple:
        return (self.name, self.type, self.data)


@dataclass(frozen=True)
class RecordSpec:
    """A record to add. `data` may be a string ('10 mail.example.com') or a list."""

    name: str
    type: str
    data: str | list | tuple
    ttl: int = DEFAULT_TTL


@dataclass(frozen=True)
class RecordEdit:
    """Changes for an existing record. Fields left as None are kept."""

    record: DnsRecord
    ttl: int | None = None
    data: str | list | tuple | None = None
    name: str | None = None


# --------------------------------------------------------------------------
# Normalisation / validation helpers
# --------------------------------------------------------------------------
def fqdn(name: str, zone: str) -> str:
    """'www' -> 'www.example.com.', '@' -> 'example.com.'."""
    name, zone = name.strip().lower(), zone.strip().lower().rstrip(".")
    if name in ("", "@"):
        return zone + "."
    if name.endswith("."):
        return name
    if name == zone or name.endswith("." + zone):
        return name + "."
    return f"{name}.{zone}."


def _check_name(name: str, zone: str) -> str:
    full = fqdn(name, zone)
    for label in full.rstrip(".").split("."):
        if not LABEL_RE.match(label):
            raise CPanelValidationError(f"Invalid DNS name: {name!r}")
    if len(full) > 254:
        raise CPanelValidationError(f"DNS name too long: {name!r}")
    return full


def _check_ttl(ttl: int) -> int:
    if not isinstance(ttl, int) or not 1 <= ttl <= 2_147_483_647:
        raise CPanelValidationError("TTL must be an integer between 1 and 2147483647.")
    return ttl


def _int(value: str, label: str, low: int, high: int) -> str:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise CPanelValidationError(f"{label} must be an integer.") from None
    if not low <= number <= high:
        raise CPanelValidationError(f"{label} must be between {low} and {high}.")
    return str(number)


def normalize_data(rtype: str, data, zone: str) -> tuple[str, ...]:
    """Validate record data and return it in cPanel's list format."""
    if rtype == "TXT":
        text = data if isinstance(data, str) else "".join(data)
        if not text:
            raise CPanelValidationError("TXT value must not be empty.")
        return tuple(text[i : i + 255] for i in range(0, len(text), 255))

    parts = data.split() if isinstance(data, str) else [str(x) for x in data]

    def need(n: int, exact: bool = True):
        if len(parts) < n or (exact and len(parts) != n):
            raise CPanelValidationError(
                f"{rtype} record needs {n} value(s), got {parts!r}."
            )

    if rtype == "A":
        need(1)
        try:
            ipaddress.IPv4Address(parts[0])
        except ValueError:
            raise CPanelValidationError(f"Invalid IPv4 address: {parts[0]!r}") from None
        return (parts[0],)
    if rtype == "AAAA":
        need(1)
        try:
            return (str(ipaddress.IPv6Address(parts[0])),)
        except ValueError:
            raise CPanelValidationError(f"Invalid IPv6 address: {parts[0]!r}") from None
    if rtype in ("CNAME", "NS"):
        need(1)
        return (_check_name(parts[0], zone),)
    if rtype == "MX":
        need(2)
        return (_int(parts[0], "MX priority", 0, 65535), _check_name(parts[1], zone))
    if rtype == "SRV":
        need(4)
        target = "." if parts[3] == "." else _check_name(parts[3], zone)
        return (
            _int(parts[0], "SRV priority", 0, 65535),
            _int(parts[1], "SRV weight", 0, 65535),
            _int(parts[2], "SRV port", 0, 65535),
            target,
        )
    if rtype == "CAA":
        need(3, exact=False)
        tag = parts[1].lower()
        if not re.fullmatch(r"[a-z0-9]+", tag):
            raise CPanelValidationError("Invalid CAA tag.")
        return (_int(parts[0], "CAA flag", 0, 255), tag, " ".join(parts[2:]).strip('"'))
    raise CPanelValidationError(f"Unsupported record type: {rtype}")


def _b64(value: str | None) -> str:
    return base64.b64decode(value or "").decode("utf-8", "replace")


# --------------------------------------------------------------------------
# Service
# --------------------------------------------------------------------------
class ZoneEditorService:
    def __init__(self, client: CPanelClient):
        self.client = client

    # -- zones & reading -----------------------------------------------------
    def list_zones(self) -> list[str]:
        """Domains that have their own DNS zone (main, addon and parked)."""
        data = self.client.uapi("DomainInfo", "domains_data", method="GET")
        zones = [data["main_domain"]["domain"]]
        for key in ("addon_domains", "parked_domains"):
            for item in data.get(key) or []:
                zones.append(item["domain"] if isinstance(item, dict) else item)
        return sorted({z.lower() for z in zones})

    def list_records(
        self, zone: str, *, type: str | None = None, name: str | None = None
    ) -> list[DnsRecord]:
        zone = self._zone(zone)
        records, _ = self._parse(zone)
        if type:
            records = [r for r in records if r.type == type.upper()]
        if name is not None:
            wanted = fqdn(name, zone)
            records = [r for r in records if r.name == wanted]
        return records

    def find(self, zone: str, name: str, type: str, data=None) -> list[DnsRecord]:
        """Records matching name + type (and optionally exact data)."""
        zone = self._zone(zone)
        found = self.list_records(zone, type=type, name=name)
        if data is not None:
            wanted = normalize_data(type.upper(), data, zone)
            found = [r for r in found if r.data == wanted]
        return found

    def export_zone(self, zone: str) -> str:
        """Plain-text zone dump, handy as a backup before bigger changes."""
        zone = self._zone(zone)
        records, _ = self._parse(zone)
        lines = [f"; zone {zone} exported from cPanel"]
        for r in records:
            value = (
                " ".join(f'"{d}"' for d in r.data)
                if r.type == "TXT"
                else " ".join(r.data)
            )
            lines.append(f"{r.name}\t{r.ttl}\tIN\t{r.type}\t{value}")
        return "\n".join(lines) + "\n"

    # -- single-record convenience --------------------------------------------
    def add_record(
        self, zone: str, name: str, type: str, data, ttl: int = DEFAULT_TTL
    ) -> DnsRecord:
        spec = RecordSpec(name, type, data, ttl)
        records = self.bulk_edit(zone, add=[spec])
        return self._match(records, self._zone(zone), spec)

    def add_a(self, zone, name, ip, ttl=DEFAULT_TTL):
        return self.add_record(zone, name, "A", ip, ttl)

    def add_aaaa(self, zone, name, ip, ttl=DEFAULT_TTL):
        return self.add_record(zone, name, "AAAA", ip, ttl)

    def add_cname(self, zone, name, target, ttl=DEFAULT_TTL):
        return self.add_record(zone, name, "CNAME", target, ttl)

    def add_txt(self, zone, name, text, ttl=DEFAULT_TTL):
        return self.add_record(zone, name, "TXT", text, ttl)

    def add_mx(self, zone, name, priority, host, ttl=DEFAULT_TTL):
        return self.add_record(zone, name, "MX", f"{priority} {host}", ttl)

    def add_srv(self, zone, name, priority, weight, port, target, ttl=DEFAULT_TTL):
        return self.add_record(
            zone, name, "SRV", f"{priority} {weight} {port} {target}", ttl
        )

    def add_caa(self, zone, name, tag, value, flag=0, ttl=DEFAULT_TTL):
        return self.add_record(zone, name, "CAA", f"{flag} {tag} {value}", ttl)

    def update_record(
        self,
        record: DnsRecord,
        *,
        ttl: int | None = None,
        data=None,
        name: str | None = None,
    ) -> DnsRecord:
        """Edit one record (use a fresh record from list_records/find)."""
        records = self.bulk_edit(
            record.zone, edit=[RecordEdit(record, ttl, data, name)]
        )
        zone = self._zone(record.zone)
        spec = RecordSpec(
            name or record.name,
            record.type,
            data if data is not None else record.data,
            ttl or record.ttl,
        )
        return self._match(records, zone, spec)

    def delete_record(self, record: DnsRecord, *, force: bool = False) -> None:
        self.bulk_edit(record.zone, remove=[record], force=force)

    def upsert_record(
        self, zone: str, name: str, type: str, data, ttl: int = DEFAULT_TTL
    ) -> DnsRecord:
        """Idempotent set: replace the single record of name+type, or create it.

        Intended for A, AAAA and CNAME. Refuses if several records already exist
        (use bulk_edit for round-robin sets).
        """
        type = type.upper()
        existing = self.find(zone, name, type)
        if len(existing) > 1:
            raise CPanelConflict(
                f"{len(existing)} {type} records exist for {name!r}; edit them explicitly."
            )
        if not existing:
            return self.add_record(zone, name, type, data, ttl)
        return self.update_record(existing[0], ttl=ttl, data=data)

    # -- email-auth helpers ----------------------------------------------------
    def set_spf(self, zone: str, value: str, ttl: int = DEFAULT_TTL) -> DnsRecord:
        """Replace the apex 'v=spf1 ...' TXT record (other TXT records are kept)."""
        if not value.startswith("v=spf1"):
            raise CPanelValidationError("SPF value must start with 'v=spf1'.")
        return self._set_txt(zone, "@", value, "v=spf1", ttl)

    def set_dmarc(self, zone: str, value: str, ttl: int = DEFAULT_TTL) -> DnsRecord:
        """Replace the _dmarc TXT record, e.g. 'v=DMARC1; p=quarantine; rua=mailto:x@y.z'."""
        if not value.startswith("v=DMARC1"):
            raise CPanelValidationError("DMARC value must start with 'v=DMARC1'.")
        return self._set_txt(zone, "_dmarc", value, "v=DMARC1", ttl)

    def _set_txt(self, zone, name, value, prefix, ttl) -> DnsRecord:
        same = [r for r in self.find(zone, name, "TXT") if r.value.startswith(prefix)]
        if len(same) > 1:
            raise CPanelConflict(f"Several {prefix} records exist; fix them manually.")
        if same:
            return self.update_record(same[0], ttl=ttl, data=value)
        return self.add_record(zone, name, "TXT", value, ttl)

    # -- atomic bulk edit ---------------------------------------------------------
    def bulk_edit(
        self,
        zone: str,
        *,
        add: list[RecordSpec] = (),
        edit: list[RecordEdit] = (),
        remove: list[DnsRecord] = (),
        force: bool = False,
    ) -> list[DnsRecord]:
        """Apply adds, edits and removals in ONE cPanel call (all or nothing).

        The call is pinned to the zone's SOA serial, so a concurrent change makes
        it fail with CPanelConflict instead of overwriting. The result is verified
        by re-reading the zone. Returns the zone's records afterwards.
        """
        zone = self._zone(zone)
        if not (add or edit or remove):
            raise CPanelValidationError("Nothing to do.")

        before, serial = self._parse(zone)
        by_line = {r.line_index: r for r in before}
        existing_keys = {r.key() for r in before}

        # -- build + validate
        add_payload, add_keys = [], []
        for spec in add:
            rtype = spec.type.upper()
            if rtype not in SUPPORTED_TYPES:
                raise CPanelValidationError(f"Unsupported record type: {spec.type}")
            name = _check_name(spec.name, zone)
            data = normalize_data(rtype, spec.data, zone)
            key = (name, rtype, data)
            if key in existing_keys or key in add_keys:
                raise ResourceAlreadyExists(
                    f"{rtype} {name} {' '.join(data)} already exists."
                )
            add_keys.append(key)
            add_payload.append(self._json(name, rtype, _check_ttl(spec.ttl), data))

        removed_lines = {r.line_index for r in remove}
        edit_payload, edit_keys = [], []
        for e in edit:
            cur = self._current(by_line, e.record)
            if cur.type == "SOA":
                raise CPanelValidationError("The SOA record cannot be edited here.")
            name = _check_name(e.name, zone) if e.name else cur.name
            data = (
                normalize_data(cur.type, e.data, zone)
                if e.data is not None
                else cur.data
            )
            ttl = _check_ttl(e.ttl) if e.ttl is not None else cur.ttl
            if cur.line_index in removed_lines:
                raise CPanelValidationError(
                    "A record cannot be edited and removed in the same call."
                )
            edit_keys.append((name, cur.type, data))
            edit_payload.append(self._json(name, cur.type, ttl, data, cur.line_index))

        remove_lines = []
        for r in remove:
            cur = self._current(by_line, r)
            if cur.type == "SOA":
                raise CPanelValidationError("The SOA record cannot be removed.")
            if cur.type == "NS" and cur.name == fqdn("@", zone) and not force:
                raise CPanelValidationError(
                    "Refusing to remove an apex NS record (pass force=True to override)."
                )
            remove_lines.append(str(cur.line_index))

        self._check_cname_rules(before, remove_lines, add_keys + edit_keys, edit)

        # -- send
        params = {"zone": zone, "serial": serial}
        for key, values in (
            ("add", add_payload),
            ("edit", edit_payload),
            ("remove", remove_lines),
        ):
            params.update(self._multi(key, values))
        try:
            response = self.client.uapi(
                "DNS", "mass_edit_zone", timeout=(15, 120), **params
            )
            logger.debug("mass_edit_zone %s -> %r", zone, response)
        except CPanelError as exc:
            if "serial" in str(exc).lower():
                raise CPanelConflict(
                    f"Zone {zone} changed while editing; reload and retry."
                ) from exc
            raise

        # -- verify
        after, _ = self._parse(zone)
        changed_lines = {e.record.line_index for e in edit} | {r.line_index for r in remove}
        # cPanel advances the SOA serial itself. Compare user-managed records,
        # including TTL, and preserve the number of SOA records.
        expected_records = Counter(
            (r.name, r.type, r.ttl, r.data)
            for r in before if r.line_index not in changed_lines and r.type != "SOA"
        )
        for payload in add_payload + edit_payload:
            value = json.loads(payload)
            expected_records[(value["dname"], value["record_type"], value["ttl"], tuple(value["data"]))] += 1
        actual_records = Counter((r.name, r.type, r.ttl, r.data) for r in after if r.type != "SOA")
        if actual_records != expected_records or sum(r.type == "SOA" for r in before) != sum(r.type == "SOA" for r in after):
            raise CPanelError(
                f"Zone {zone} does not match the requested change; reload before retrying."
            )
        return after

    # -- internals -----------------------------------------------------------------
    def _zone(self, zone: str) -> str:
        zone = zone.strip().lower().rstrip(".")
        if not DOMAIN_RE.match(zone):
            raise CPanelValidationError(f"Invalid zone name: {zone!r}")
        return zone

    def _parse(self, zone: str) -> tuple[list[DnsRecord], str]:
        rows = self.client.uapi("DNS", "parse_zone", method="GET", zone=zone)
        records, serial = [], None
        for row in rows or []:
            if row.get("type") != "record":
                continue
            raw = tuple(_b64(x) for x in row.get("data_b64") or [])
            rtype = row.get("record_type", "")
            try:  # compare like with like: same canonical form we send
                data = (
                    normalize_data(rtype, raw, zone)
                    if rtype in SUPPORTED_TYPES
                    else raw
                )
            except CPanelValidationError:
                data = raw
            rec = DnsRecord(
                zone=zone,
                line_index=int(row["line_index"]),
                name=fqdn(_b64(row.get("dname_b64")), zone),
                type=rtype,
                ttl=int(row.get("ttl") or 0),
                data=data,
            )
            if rec.type == "SOA" and len(raw) >= 3:
                serial = raw[2]
            records.append(rec)
        if serial is None:
            raise ResourceNotFound(
                f"No DNS zone found for {zone} (or it has no SOA record)."
            )
        return records, serial

    @staticmethod
    def _current(by_line: dict[int, DnsRecord], record: DnsRecord) -> DnsRecord:
        cur = by_line.get(record.line_index)
        if cur is None or cur.zone != record.zone or cur.key() != record.key() or cur.ttl != record.ttl:
            raise CPanelConflict(
                f"Record {record.type} {record.name} is no longer where it was; reload the zone."
            )
        return cur

    @staticmethod
    def _json(name, rtype, ttl, data, line_index=None) -> str:
        body = {"dname": name, "ttl": ttl, "record_type": rtype, "data": list(data)}
        if line_index is not None:
            body["line_index"] = line_index
        return json.dumps(body)

    @staticmethod
    def _multi(name: str, values: list) -> dict:
        """UAPI repeated parameters: name, name-1, name-2, ..."""
        return {(name if i == 0 else f"{name}-{i}"): v for i, v in enumerate(values)}

    @staticmethod
    def _check_cname_rules(before, remove_lines, new_keys, edits) -> None:
        removed = set(remove_lines) | {str(e.record.line_index) for e in edits}
        kept = [r for r in before if str(r.line_index) not in removed]
        by_name: dict[str, set[str]] = {}
        for r in kept:
            by_name.setdefault(r.name, set()).add(r.type)
        for name, rtype, _ in new_keys:
            types = by_name.setdefault(name, set())
            if (rtype == "CNAME" and types) or ("CNAME" in types and rtype != "CNAME"):
                raise CPanelValidationError(
                    f"{name} cannot have a CNAME together with other record types."
                )
            types.add(rtype)

    @staticmethod
    def _match(records: list[DnsRecord], zone: str, spec: RecordSpec) -> DnsRecord:
        rtype = spec.type.upper()
        key = (fqdn(spec.name, zone), rtype, normalize_data(rtype, spec.data, zone))
        for r in records:
            if r.key() == key:
                return r
        raise CPanelError(
            "Change applied, but the record could not be found afterwards."
        )
