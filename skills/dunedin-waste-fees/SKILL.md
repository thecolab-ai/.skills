---
name: dunedin-waste-fees
description: "Look up Dunedin City Council waste fees in New Zealand for Green Island, Middlemarch, Waikouaiti, transfer stations without weighbridges, kerbside bins and after hours. Includes units and minimums. No quotes, waste acceptance checks or fines."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Dunedin City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.dunedin.govt.nz/services/fees-and-charges/waste-and-environmental-solutions"
  thecolab.allowed_domains: "www.dunedin.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin waste charges

Read the [Dunedin City Council rubbish and recycling fee schedule](https://www.dunedin.govt.nz/services/fees-and-charges/waste-and-environmental-solutions).
Run from this directory. The site can refuse cloud connections. Try a home
connection if blocked.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --search "tyres"
python3 scripts/cli.py --search "50kg" --json
```

Search first matches a phrase in a section or fee label, ignoring case.
If that fails, it tries all whole words across both, in any order.
Try `--search "Green Island oil"` or `--search "50 kg"`. Clean fill
and cleanfill match both spellings.
A location search can miss shared charges. Read the whole schedule for
charges without a named location.

- Keep each section with its fee. Preserve exact load, vehicle, minimum,
  weight or volume conditions including any rounding to part units.
  Quote GST-inclusive NZD. Keep ETS inclusions and exclusions as printed.
  If unlisted, ETS treatment is unknown.
- The e-waste line quotes recovery costs with no fixed amount. Never
  convert this to a zero. Rates alone do not confirm site access, hours,
  acceptance, safety requirements or a total charge. Excludes fines.
- Cite the council URL, fee period, local page update (`latest_data`) and
  UTC retrieval time. The fee year runs July through June in Pacific/Auckland.
  One page. Report `returned` of `total` rows and name any `skipped` rows
  when `partial`. Invalid input or no match exits 2, access limits 4,
  network errors 5 and unverifiable or future schedules 6. Preserve warnings on old fee years.

[Dunedin City Council terms](https://www.dunedin.govt.nz/about-this-site)
say information may be used free upon request with acknowledgement.
Identify links as council pages. No framing. Third-party rights remain
with providers. No accuracy warranty. See [source notes](references/source-notes.md).
