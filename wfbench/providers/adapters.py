"""One adapter per WHOIS API. Field paths follow each vendor's documented example response."""
from __future__ import annotations

from .. import normalize as n
from ..schema import Record
from ..truth.rdap import iana_id
from .base import BaseProvider, _dict


def _first(x):
    """Some answers repeat a value as a list (WhoisJSON on .mk, .sn): use the first non-empty entry."""
    if isinstance(x, list):
        return next((v for v in x if v), None)
    return x


def _org_present(value) -> bool | None:
    if value is None:
        return None
    v = str(value).strip().casefold()
    return bool(v) and not any(m in v for m in ("redacted", "privacy", "not disclosed", "data protected"))


def _ok(rec: Record) -> Record:
    return rec if rec.has_data() else Record.empty(rec.domain, rec.source, cached=rec.cached)


class WhoisFreaks(BaseProvider):
    name, default_rpm, setting = "whoisfreaks", 35, "live (HTTP 210 = cached fallback)"

    def request(self, domain):
        return ("https://api.whoisfreaks.com/v2.0/whois/live",
                {"apiKey": self.key, "domainName": domain, "format": "json"}, {})

    def is_quota(self, status, body):
        return status in (402, 413) or (status >= 400 and b"credit" in body.lower())

    def unsupported(self, status, body):
        d = self.load(body)
        if status == 403 and isinstance(d, dict) and "not supported" in str(d.get("error", "")).lower():
            return str(d.get("error"))
        return None

    def parse(self, domain, status, body):
        d = self.load(body)
        cached = status == 210
        if not isinstance(d, dict) or str(d.get("domain_registered", "")).lower() == "no":
            return Record.empty(domain, self.name, cached=cached)
        reg = _dict(d.get("registrant_contact"))
        reg_data = _dict(d.get("registry_data"))

        def pick(key):  # registry copy first, as for WhoisXML; contacts stay with the registrar copy
            return reg_data.get(key) or d.get(key)

        return _ok(Record(
            domain=domain, source=self.name, status="ok", cached=cached,
            registrar=n.registrar(_dict(pick("domain_registrar")).get("registrar_name")),
            registrar_iana=iana_id(_dict(pick("domain_registrar")).get("iana_id")),
            created=n.parse_date(pick("create_date")), updated=n.parse_date(pick("update_date")),
            expires=n.parse_date(pick("expiry_date")),
            nameservers=n.nameservers(pick("name_servers")), statuses=n.statuses(pick("domain_status")),
            registrant_country=n.country(reg.get("country_code") or reg.get("country_name")),
            registrant_org_present=_org_present(reg.get("company")) if reg else None))


class WhoisXML(BaseProvider):
    name, default_rpm, setting = "whoisxml", 60, "default (cached up to 168 h, no _hardRefresh)"

    def request(self, domain):
        return ("https://www.whoisxmlapi.com/whoisserver/WhoisService",
                {"apiKey": self.key, "domainName": domain, "outputFormat": "JSON"}, {})

    def is_quota(self, status, body):
        return b"AUTHENTICATE_05" in body

    def parse(self, domain, status, body):
        d = self.load(body)
        w = (d or {}).get("WhoisRecord") if isinstance(d, dict) else None
        if not isinstance(w, dict):
            return Record.empty(domain, self.name)
        reg_data = _dict(w.get("registryData"))

        def pick(key):  # registry layer first: it is what the registry itself publishes
            return reg_data.get(key) or w.get(key)

        ns = _dict(pick("nameServers")).get("hostNames")
        st = pick("status")
        st = st.split() if isinstance(st, str) else st
        reg = _dict(w.get("registrant")) or _dict(reg_data.get("registrant"))
        return _ok(Record(
            domain=domain, source=self.name, status="ok",
            registrar=n.registrar(pick("registrarName")), registrar_iana=iana_id(pick("registrarIANAID")),
            created=n.parse_date(pick("createdDate")), updated=n.parse_date(pick("updatedDate")),
            expires=n.parse_date(pick("expiresDate")),
            nameservers=n.nameservers(ns), statuses=n.statuses(st),
            registrant_country=n.country(reg.get("countryCode") or reg.get("country")),
            registrant_org_present=_org_present(reg.get("organization")) if reg else None))


class WhoisJSON(BaseProvider):
    name, default_rpm, setting = "whoisjson", 20, "default (3 h cache, no _forceRefresh)"

    def request(self, domain):
        return ("https://whoisjson.com/api/v1/whois", {"domain": domain},
                {"Authorization": f"TOKEN={self.key}"})

    def parse(self, domain, status, body):
        d = self.load(body)
        if not isinstance(d, dict) or d.get("registered") is False:
            return Record.empty(domain, self.name)
        owner = _dict(d.get("contacts")).get("owner")
        owner = _dict(owner[0]) if isinstance(owner, list) and owner else _dict(owner)
        reg = _dict(d.get("registrar"))
        return _ok(Record(
            domain=domain, source=self.name, status="ok",
            registrar=n.registrar(_first(reg.get("name"))),
            registrar_iana=iana_id(_first(reg.get("id"))),
            created=n.parse_date(d.get("created")), updated=n.parse_date(d.get("changed")),
            expires=n.parse_date(d.get("expires")),
            nameservers=n.nameservers(d.get("nameserver")), statuses=n.statuses(d.get("status")),
            registrant_country=n.country(_first(owner.get("country"))),
            registrant_org_present=_org_present(_first(owner.get("organization"))) if owner else None))


class Whoxy(BaseProvider):
    name, default_rpm, setting = "whoxy", 60, "default (vendor says live)"

    def request(self, domain):
        return ("https://api.whoxy.com/", {"key": self.key, "whois": domain}, {})

    def is_quota(self, status, body):
        d = self.load(body)
        if isinstance(d, dict) and d.get("status") == 0:
            reason = str(d.get("status_reason", "")).lower()
            return "credit" in reason or "balance" in reason
        return False

    def parse(self, domain, status, body):
        d = self.load(body)
        if not isinstance(d, dict) or d.get("status") != 1 or str(d.get("domain_registered", "")).lower() == "no":
            err = (d or {}).get("status_reason") if isinstance(d, dict) else None
            return Record.empty(domain, self.name, status="error" if err else "no_answer",
                                error=str(err)[:80] if err else None)
        reg = _dict(d.get("registrant_contact"))
        return _ok(Record(
            domain=domain, source=self.name, status="ok",
            registrar=n.registrar(_dict(d.get("domain_registrar")).get("registrar_name")),
            registrar_iana=iana_id(_dict(d.get("domain_registrar")).get("iana_id")),
            created=n.parse_date(d.get("create_date")), updated=n.parse_date(d.get("update_date")),
            expires=n.parse_date(d.get("expiry_date")),
            nameservers=n.nameservers(d.get("name_servers")), statuses=n.statuses(d.get("domain_status")),
            registrant_country=n.country(reg.get("country_code") or reg.get("country_name")),
            registrant_org_present=_org_present(reg.get("company_name")) if reg else None))


class IP2Whois(BaseProvider):
    name, default_rpm, setting = "ip2whois", 60, "default"

    def request(self, domain):
        return ("https://api.ip2whois.com/v2", {"key": self.key, "domain": domain, "format": "json"}, {})

    def is_quota(self, status, body):
        d = self.load(body)
        return isinstance(d, dict) and _dict(d.get("error")).get("error_code") == 10004

    def parse(self, domain, status, body):
        d = self.load(body)
        if not isinstance(d, dict) or "error" in d:
            return Record.empty(domain, self.name)
        st = d.get("status")
        st = [st] if isinstance(st, str) else st
        reg = _dict(d.get("registrant"))
        return _ok(Record(
            domain=domain, source=self.name, status="ok",
            registrar=n.registrar(_dict(d.get("registrar")).get("name")),
            registrar_iana=iana_id(_dict(d.get("registrar")).get("iana_id")),
            created=n.parse_date(d.get("create_date")), updated=n.parse_date(d.get("update_date")),
            expires=n.parse_date(d.get("expire_date")),
            nameservers=n.nameservers(d.get("nameservers")), statuses=n.statuses(st),
            registrant_country=n.country(reg.get("country")),
            registrant_org_present=_org_present(reg.get("organization")) if reg else None))


class ViewDNS(BaseProvider):
    """ViewDNS.info WHOIS API v2. The free Sandbox plan has 250 trial queries, so it runs a
    250-domain stratified slice of the head-to-head list. Its error bodies are undocumented beyond the bad-key case."""
    name, default_rpm, setting = "viewdns", 30, "default (trial plan)"
    max_domains = 250
    _QUOTA_WORDS = ("credit", "quota", "limit", "exceeded", "remaining")

    def request(self, domain):
        return ("https://api.viewdns.info/whois/v2/",
                {"apikey": self.key, "domain": domain, "output": "json"}, {})

    def _error(self, body) -> str | None:
        d = self.load(body)
        if isinstance(d, dict) and d.get("success") is False:
            return str(_dict(d.get("error")).get("message") or "error")
        return None

    def is_quota(self, status, body):
        if status == 402:
            return True
        msg = (self._error(body) or "").lower()
        return any(w in msg for w in self._QUOTA_WORDS) and "invalid api key" not in msg

    def parse(self, domain, status, body):
        err = self._error(body)
        if err:
            return Record.empty(domain, self.name, status="error", error=err[:80])
        d = self.load(body)
        resp = _dict(_dict(d).get("response"))
        rd = _dict(resp.get("registryData"))
        if not resp or not rd:
            return Record.empty(domain, self.name)
        hosts = _dict(rd.get("nameServers")).get("hostNames") or []
        ns = [h.get("Address") if isinstance(h, dict) else h for h in hosts]
        st = rd.get("status")
        st = st.splitlines() if isinstance(st, str) else st
        reg = _dict(rd.get("registrant"))
        return _ok(Record(
            domain=domain, source=self.name, status="ok",
            registrar=n.registrar(resp.get("registrarName")),
            created=n.parse_date(rd.get("standardCreatedDate") or rd.get("createdDate")),
            updated=n.parse_date(rd.get("standardUpdatedDate") or rd.get("updatedDate")),
            expires=n.parse_date(rd.get("standardExpiresDate") or rd.get("expiresDate")),
            nameservers=n.nameservers([x for x in ns if x]), statuses=n.statuses(st),
            registrant_country=n.country(reg.get("country")),
            registrant_org_present=_org_present(reg.get("organization")) if reg else None))
