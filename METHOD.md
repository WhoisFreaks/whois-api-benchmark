# Method

## Sample

- Sources are public only: the [Tranco](https://tranco-list.eu/) top-sites list (the list ID is recorded in `results/sample_meta.json`) and public Certificate Transparency logs via [crt.sh](https://crt.sh/) for country codes that Tranco does not cover.
- Domains are reduced to their registrable name with the Public Suffix List and grouped as legacy gTLD (com, net, org, info, biz), new gTLD, ccTLD (two-letter and IDN country codes) or second-level domain (for example `co.uk`, `com.au`).
- Quotas: 2,000 legacy gTLD, 2,500 new gTLD (at most 10 per TLD), 6,000 ccTLD (at most 30 per TLD), 1,500 second-level (at most 30 per suffix). Selection uses a fixed random seed.
- Rows that are hostnames rather than registered domains, such as `www.gt` ("www" directly under a public suffix), are not sampled. Four such rows in the first frozen list (`www.gt`, `www.mo`, `www.th`, `www.va`) were replaced on 9 December 2026 with `python -m wfbench replace-invalid`, which takes the next Tranco candidate in the sampler's seeded order from the same suffix. The swaps are recorded in `results/sample_meta.json`; no other row and no head-to-head row changed.
- The head-to-head list covers 500 TLDs with one domain each: every ccTLD in the coverage list (253), the 5 legacy gTLDs and 242 new gTLDs drawn with the fixed seed. Second-level suffixes such as co.uk are left out, so each row is a different TLD. Inside each TLD the domain is drawn from the coverage list with the fixed seed, preferring one the registry answered in the coverage test, so the row can be scored. The list is built with `python -m wfbench head-to-head-list`. Until 9 December 2026 the head-to-head list was a 500-domain stratified subset of the coverage list; those results are kept outside the repository and not published.
- This version does not sample recently registered domains as a separate group; freshness is measured on the sample as drawn.
- The SHA-256 of both lists is committed before any lookup. The tool refuses to run lookups if the lists changed or were not committed.

## Registry answer (ground truth)

- RDAP from the registry when IANA's bootstrap file lists one; otherwise the registry's port-43 WHOIS server named by IANA.
- For thin registries such as .com and .net, the head-to-head test also follows the registry's RDAP link to the registrar to read registrant country and organization, as ICANN Lookup does.
- Each registry server is queried at most once every 3 seconds.
- Where IANA lists neither an RDAP service nor a port-43 WHOIS server for the TLD, the domain goes into the "no free official source" row.
- With no registry answer there, accuracy cannot be scored. As a separate check, each answer's nameservers are compared with the domain's live delegation in DNS (Google DNS-over-HTTPS) and with the TLD's own nameservers; the time of the check is in the results file.
- Domains whose registry lookup failed are left out of the scores and counted in each test's `meta.json`.
- Some registries (registro.br for state domains under gov.br, and nic.in) answer an RDAP query for a name they do not hold with the record of its parent domain. An RDAP answer whose `ldhName` is a different domain does not count as the registry's record for the name asked about.
- Registry quirks handled when reading answers: .dk port 43 lists nameservers as "Hostname" lines under a "Nameservers" heading and uses "DNS" for the domain itself; .uz RDAP pads nameserver lists with a `not.defined` placeholder, which is dropped for every source. .uz RDAP gives reserved domains an expiry of 2100-01-01 and the status "inactive", where its port 43 WHOIS shows no expiry and "RESERVED"; both forms count as the same status for .uz. Any date in or after the year 2100 is treated as a placeholder and not counted, for every source. Stored answers were re-read with these fixes on 9 December 2026. Failed lookups were retried; WhoisFreaks lookups that errored were retried once on 9 December 2026.

## Scoring

- Values are normalized before comparing: IDN names in ASCII form (IDNA 2008), dates as UTC calendar days, registrar names without punctuation or company suffixes, nameservers as lowercase host sets, status codes as EPP codes (RDAP "active" counts as EPP "ok").
- Registrar names count as a match when they differ only in form: spacing, accents, legal suffixes (Inc, GmbH, s.r.o.), a trailing URL, generic words (domains, registrar, reg) or one name being the other plus extra words, such as "Tucows Domains" and "Tucows.com", or "REG-ZONER" and "ZONER a.s.". Different labels for one company, such as "Imena.ua" and "Internet Invest", still count as a mismatch. The rule is the same for every API (`registrar_match` in `wfbench/score.py`); it was added on 9 December 2026 after a review of every pair it matches.
- Registries often publish the registrar in more than one form: an RDAP handle, a name and an organization, or a port-43 block with a name line. The API's registrar matches if it matches any of those forms, or if the registry and the API give the same IANA registrar ID (the reserved IDs 9994 to 9999 do not count). Added on 9 December 2026; stored answers were re-read, with no new lookups.
- Dates match when they are within one calendar day, because registries publish dates in different time zones.
- Where an API returns both a registry-level and a registrar-level copy of the record, the registry-level copy is used, since the comparison is against the registry. For WhoisFreaks that is `registry_data`; until 9 December 2026 its reader used only the top-level copy, which leaves the registrar out for many .com and .net domains. Stored answers were re-read with the fixed reader, with no new API calls.
- **Completeness** counts a field only where the registry publishes it. A missing value lowers completeness.
- **Accuracy** counts a field only where both the registry and the API have a value. Status codes match when every registry status appears in the API's answer. Where the registry publishes both RDAP and port 43 WHOIS, status codes also match when every status in the registry's port 43 answer appears in the API's answer: some registries add RDAP-only flags such as `dsAutomationDisabled` and `nsAutomationDisabled` that their own WHOIS server does not list. For the head-to-head test the port 43 statuses were fetched on 10 December 2026 and added to the stored 9 December registry answers (`python -m wfbench port43-statuses --test head-to-head`), and every API was rescored with this rule.
- **Freshness** compares expiry date, last-updated date and status codes.
- A provider that runs out of free credits stops; the remaining domains are marked "not run" and left out, and each provider's sample size is shown. Domains run in a fixed shuffled order, so an early stop does not remove one whole group, and the "common domains" row compares every API on the same domains.
- A rejected API key stops that provider with a clear message instead of being scored as empty answers.
- Latency is reported over answered lookups.

## Settings and fairness

- Every API runs in the same 24 to 48 hour window, at its free plan's rate limit, with its default setting.
- Each API ran on its free plan at its default setting. Free quotas are per account, so where one account's quota did not cover 500 lookups plus retries, the run continued on another team member's free account, registered by that person for their own use. The results are one combined run, scored the same way. Settings, rates and each API's first and last lookup time are listed in `meta.json`.
- WhoisFreaks answers with HTTP 210 when it returns a cached record because the live source failed. Those answers are counted in the cached share, never as live.
- Results are published whether or not they favor WhoisFreaks.

## Privacy and vendor terms

Only aggregate numbers are published. Raw and parsed API responses stay outside the repository and are deleted after 30 days (`python -m wfbench purge`). No registrant contact data is stored in the repository.
