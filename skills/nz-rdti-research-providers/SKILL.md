---
name: nz-rdti-research-providers
description: "Find organisations Inland Revenue has approved for New Zealand's R&D Tax Incentive (RDTI): approved research providers by research area or name, and R&D certifiers with approved or ceased status. Use for 'which approved research providers do AI or software?', 'is Callaghan an approved research provider?' or 'is KPMG an approved R&D certifier?'. Not for who received credits, whether R&D is eligible, laboratory accreditation or contact details."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.ird.govt.nz/research-and-development/tax-incentive/contractors-certifiers-approved-research-providers-and-rdti-credit-recipients/approved-research-providers/list"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Approved RDTI research providers and certifiers

`scripts/cli.py` reads two Inland Revenue lists for the R&D Tax Incentive:
[approved research providers](https://www.ird.govt.nz/research-and-development/tax-incentive/contractors-certifiers-approved-research-providers-and-rdti-credit-recipients/approved-research-providers/list)
and [approved certifiers](https://www.ird.govt.nz/research-and-development/tax-incentive/contractors-certifiers-approved-research-providers-and-rdti-credit-recipients/certifiers/approved-certifiers-list).

```bash
python3 skills/nz-rdti-research-providers/scripts/cli.py providers --area AI
python3 skills/nz-rdti-research-providers/scripts/cli.py providers --area "clinical" --area "medical trials" --json
python3 skills/nz-rdti-research-providers/scripts/cli.py providers --name callaghan
python3 skills/nz-rdti-research-providers/scripts/cli.py providers --limit 100 --offset 100 --json
python3 skills/nz-rdti-research-providers/scripts/cli.py certifiers --name kpmg
python3 skills/nz-rdti-research-providers/scripts/cli.py certifiers --status ceased --json
```

- **Research areas are free text, about one line each.** "Clinical trials", "Medical
  trials" and "Contract clinical research" are separate wordings. Repeat `--area` with
  other words for the same field. All words in one `--area` must appear. AI and
  "artificial intelligence" are searched together, as `meta.area_terms` shows.
- Universities and some others only say "Broad research capability", so an area search
  cannot place them. `meta.broad_providers_not_matched` names them. Mention them.
- Two different approvals: research providers carry out R&D, and certifiers (usually
  accounting firms) issue the R&D certificate that "significant performers" need. Check
  which list the person means.
- For certifiers, always give `certifier_status` with its dates. Ceased ones stay listed.
- `--name` tries the listed name, then its words in any order ("Auckland University"), then
  the web address (IRD lists EY as Ernst & Young and misspells Grant Thornton), and says when it did. With no match, `meta.similar_names`
  holds near spellings. A miss means "not on the list as of `meta.latest_data`".
- Pass on `meta.warnings`. The certifier page was last updated on 6 January 2025, so later
  changes may be missing. `meta.partial` is true if entries could not be read.
- `providers` shows 50 at a time. Follow `meta.next_offset`.

A listing says IRD approved the organisation. It does not say it is available, suitable
or still trading. Email addresses are left out: link to IRD's list instead. See
[source notes](references/source-notes.md) for page quirks and errors.

Inland Revenue material is © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its
[conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
ask for accurate reproduction, acknowledgement and no misleading use.
