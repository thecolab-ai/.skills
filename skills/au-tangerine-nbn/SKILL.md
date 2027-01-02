---
name: au-tangerine-nbn
description: "Look up Tangerine Australia home NBN speed tiers, typical busy download and upload speeds and advertised monthly prices including introductory offers. Partial pricing before address entry. No eligibility or availability checks."
license: MIT
compatibility: "Requires Python 3.10+, IANA time zone data for Australia/Sydney and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Tangerine Telecom"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.tangerine.com.au/nbn/nbn-broadband"
  thecolab.allowed_domains: "www.tangerine.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tangerine NBN plans

Read the public [home broadband comparison](https://www.tangerine.com.au/nbn/nbn-broadband)
and any service prices displayed before entering an address.

```bash
python3 skills/au-tangerine-nbn/scripts/cli.py --json
python3 skills/au-tangerine-nbn/scripts/cli.py --plan 'Speedy Max'
python3 skills/au-tangerine-nbn/scripts/cli.py --plan 'Speedy Plus' --json
python3 skills/au-tangerine-nbn/scripts/cli.py --plan 100/40
```

- Use an exact plan name, ignoring case and typography, or the full
  download/upload tier. Report source, UTC retrieval time, directory
  totals, skipped names and warnings. The page has no known update date.
  A null `card` means price unknown. Pricing coverage is partial.
- Separate tier from typical busy download/upload in Mbps (7–11pm,
  zone unspecified). Report both readings where comparison and card
  disagree. Include connection restrictions and card sample dates
  (DD/MM/YYYY, customer tests using eero devices). Actual speed is unknown.
- Quote AUD per month, distinguishing the headline introductory price,
  its duration and the regular price. Preserve new customer, account and
  signup conditions, any matching banner condition and terms links.
  Signup dates are DD/MM/YY, checked
  using Sydney dates (AEST/AEDT assumed). Outside the window, report
  the offer as historical or upcoming only.
- No address submission, availability, eligibility or checkout. Excludes
  bundles, equipment charges, other fees and rewards.

Credit Tangerine Telecom. See [policies](https://www.tangerine.com.au/policies)
and each card's linked Critical Information Summary, Key Facts Sheet and
applicable offer terms. No open licence identified. Check permission for
reuse, including commercial use.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for fixture and live checks.
`scripts/provenance.py` formats results.
