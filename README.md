# WHOIS/RDAP Benchmark

An open, rerunnable test of WHOIS and RDAP lookup APIs against the registries' own data, across generic, country-code and second-level domains.

**Who runs it:** WhoisFreaks, which is also one of the APIs tested. The code, the domain list and the method are public so anyone can check the setup, rerun it with their own keys, and compare.

## What it measures

For every domain, each API's answer is compared with the registry's answer, fetched in the same time window:

- **Answer rate:** the API returned a usable record (registrar, dates or nameservers).
- **Completeness:** how often each field is filled in, counted only where the registry publishes that field.
- **Accuracy:** registrar, creation date and nameservers match the registry. These fields rarely change within a few days, so cached and live APIs can be compared on them.
- **Freshness:** expiry date, last-updated date and status codes match the registry today.
- **Cached share, latency (p50, p95 over answered lookups).**

The summary shows completeness next to accuracy, so an API that returns few fields cannot look accurate by leaving them out. A "common domains" row scores every API on only the domains all of them ran.

Results are split by group (legacy gTLDs, new gTLDs, ccTLDs, second-level domains like `co.uk`) and by TLD: in the coverage test where a TLD has 10 or more domains, in the head-to-head for every TLD (one domain each). Domains with no free official source (IANA lists neither an RDAP service nor a port-43 WHOIS server) get their own row: there, only answer rate and completeness can be measured.

## Two tests

| Test | Domains | What runs |
|---|---|---|
| Coverage | 12,000 | WhoisFreaks against the registries |
| Head-to-head | 500 TLDs, one domain each: every ccTLD, the 5 legacy gTLDs and 242 new gTLDs | Every tested API on its free plan, at its default setting |

The head-to-head test is limited to 500 TLDs because it uses free plans only. Where one free account's quota did not cover the run, it continued on another team member's free account.

## APIs tested

| API | Setting used | Notes |
|---|---|---|
| WhoisFreaks | live; HTTP 210 (cached fallback) reported separately | free plan, at the free rate, in the head-to-head test |
| WhoisXML API | default (may serve cached data up to 168 hours) | one-time free credits shared across products |
| WhoisJSON | default (3-hour cache) | about 100 requests in a new account's first 48 hours |
| IP2WHOIS | default | free plan of [IP2Location.io](https://www.ip2location.io), 500 lookups a month |

## Not tested

- **DomainTools:** no self-serve API; access is sold through sales contracts.
- **who.is** and **APILayer:** their terms restrict publishing results or using the service in a comparison.
- **SecurityTrails:** no free plan; API plans start at $500 a month.
- **Whoxy:** no free live WHOIS credits; a new account showed a live WHOIS balance of 0 on 8 December 2026.
- **ViewDNS.info:** its WHOIS API answers "restricted to paid API keys only"; the 250 trial queries do not cover WHOIS.
- **Web-only tools** (ICANN Lookup, Whois.com, GoDaddy, MxToolbox): no API for a run of this size. ICANN Lookup, RDAP and port 43 are the registry data every API is scored against.

## What is published

Everything is in one folder, `results/`:

- `summary.md`: both tests' aggregate tables.
- `domains.csv` (coverage) and `head-to-head-domains.csv`: the domain lists (domain names only), with `domains.sha256` committed before any lookup ran.
- `coverage-by-type.csv`, `coverage-by-tld.csv`, `head-to-head-by-type.csv`, `head-to-head-by-tld.csv`: scores by domain type and by TLD. `freshness` is the share of answers whose expiry date, last-updated date and status all matched the registry; `fresh_expires`, `fresh_updated` and `fresh_statuses` give each of the three on its own. Rows with level `tld_no_official` are TLDs with no free official source, where only answer rate and completeness are scored.
- `head-to-head-no-official-ns-check.csv`: for the TLDs with no free official source, each API's answers checked against live DNS (run with `python -m wfbench ns-check --test head-to-head`). `match_live_dns` counts answers that share a nameserver with the domain's live delegation; `tld_servers` counts answers that list the TLD's own nameservers instead, which describe the TLD rather than the domain; `checkable` leaves out answers with no nameservers and domains with no live delegation.
- `coverage-meta.json`, `head-to-head-meta.json`: dates, settings and sample sizes; `sample_meta.json`: how the lists were drawn.

Per-domain API responses are **not** published: vendor terms do not allow redistributing their data, and WHOIS records can contain personal data. Raw responses are kept outside this repository and deleted after 30 days.

## Rerun it

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
cp .env.example .env   # add your own API keys
.venv/bin/python -m wfbench sample --tranco-id <TRANCO_LIST_ID>
git add results && git commit -m "freeze domain list"
.venv/bin/python -m wfbench truth --test head-to-head
.venv/bin/python -m wfbench run --test head-to-head
.venv/bin/python -m wfbench report --test head-to-head   # or --test coverage
.venv/bin/python -m wfbench purge   # delete raw responses older than 30 days
```

See [METHOD.md](METHOD.md) for the full method.

## License

Code: MIT ([LICENSE](LICENSE)). Results and domain lists: CC BY 4.0 ([results/LICENSE](results/LICENSE)).
