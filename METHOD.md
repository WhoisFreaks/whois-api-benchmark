# Method

## Sample

- Sources are public only: the [Tranco](https://tranco-list.eu/) top-sites list (the list ID is recorded in `results/sample_meta.json`) and public Certificate Transparency logs via [crt.sh](https://crt.sh/) for country codes that Tranco does not cover.
- Domains are reduced to their registrable name with the Public Suffix List and grouped as legacy gTLD (com, net, org, info, biz), new gTLD, ccTLD (two-letter and IDN country codes) or second-level domain (for example `co.uk`, `com.au`).
- Quotas: 2,000 legacy gTLD, 2,500 new gTLD (at most 10 per TLD), 6,000 ccTLD (at most 30 per TLD), 1,500 second-level (at most 30 per suffix). Selection uses a fixed random seed.
- Part B is a 500-domain subset: one domain per suffix first, round-robin across groups, then filled in proportion to group size.
- The SHA-256 of both lists is committed before any lookup. The tool refuses to run lookups if the lists changed or were not committed.

## Registry answer (ground truth)

- RDAP from the registry when IANA's bootstrap file lists one; otherwise the registry's port-43 WHOIS server named by IANA.
- For thin registries such as .com and .net, Part B also follows the registry's RDAP link to the registrar to read registrant country and organization, as ICANN Lookup does.
- Each registry server is queried at most once every 3 seconds.
- Where neither RDAP nor port 43 exists, the domain goes into the "no free official source" row.
- Domains whose registry lookup failed are left out of the scores and counted in `meta.json`.

## Scoring

- Values are normalized before comparing: IDN names in ASCII form, dates by calendar day, registrar names without punctuation or company suffixes, nameservers as lowercase host sets, status codes as EPP codes.
- **Completeness** counts a field only where the registry publishes it. A missing value lowers completeness.
- **Accuracy** counts a field only where both the registry and the API have a value. Status codes match when every registry status appears in the API's answer.
- **Freshness** compares expiry date, last-updated date and status codes.
- A provider that runs out of free credits stops; the remaining domains are marked "not run" and left out, and each provider's sample size is shown.

## Settings and fairness

- Every API runs in the same 24 to 48 hour window, at its free plan's rate limit, with its default setting. Settings are listed in `meta.json`.
- WhoisFreaks answers with HTTP 210 when it returns a cached record because the live source failed. Those answers are counted in the cached share, never as live.
- Results are published whether or not they favor WhoisFreaks.

## Privacy and vendor terms

Only aggregate numbers are published. Raw and parsed API responses stay outside the repository and are deleted after 30 days (`python -m wfbench purge`). No registrant contact data is stored in the repository.
