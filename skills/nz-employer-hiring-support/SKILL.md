---
name: nz-employer-hiring-support
description: "Government help for New Zealand employers to hire, train or keep staff, from Work and Income (MSD): Flexi-wage, Apprenticeship Boost, Mana in Mahi, Skills for Industry, Mainstream programmes, in-work support and workplace modifications for a disabled worker. Gives the published wage subsidy, monthly payment or grant amount with its GST basis and duration, who can get it, who applies and how. Not for deciding whether a business or person qualifies, subsidy calculations, applications, minimum wage or employment law, or benefits for job seekers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "employment"
  thecolab.source_owner: "Work and Income, Ministry of Social Development"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.workandincome.govt.nz/employers/subsidies-training-and-other-help"
  thecolab.allowed_domains: "www.workandincome.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ employer hiring support

Work and Income's programmes for employers, read from its
[employer support pages](https://www.workandincome.govt.nz/employers/subsidies-training-and-other-help).

## Commands

```bash
python3 skills/nz-employer-hiring-support/scripts/cli.py programmes --json
python3 skills/nz-employer-hiring-support/scripts/cli.py amounts --programme apprenticeship --json
python3 skills/nz-employer-hiring-support/scripts/cli.py amounts --json
python3 skills/nz-employer-hiring-support/scripts/cli.py programme flexi-wage --json
```

- `programmes` lists the programmes with their links. Costs one request.
- `amounts` gives, word for word, the part of each programme page that says what is paid. Without `--programme` it reads
  every page, one after another, and takes about 20 seconds.
- `programme NAME` gives the whole page by section: who can get it, who can't, what you get, how to apply.

NAME is any part of a programme's name or link that fits only one. An unknown name exits `2` and lists the programmes.

## Reading the answer

- Quote the amount with the words around it: "up to" or fixed, a total or a month, "GST Inclusive" or "not including GST",
  and for how long. The pages differ. Flexi-wage is a GST inclusive total, Apprenticeship Boost a monthly sum before GST.
- Check who applies. Workplace modifications are applied for by the employee, not the employer.
- Pass on timing rules. Flexi-wage says to contact Work and Income before the person starts work. Apprenticeship Boost says
  to apply within 20 days of the apprentice starting, and it is not paid for time already past.
- Each record has `page_updated`, the date Work and Income last updated that page, and its own `source_url`.
- `meta.skipped` names a programme page that could not be read. Do not treat that programme as having no help.
- Apprenticeship Boost covers only listed qualifications. That list is on the Tertiary Education Commission's website, which
  this skill does not read: pass on the link.

Do not say that a business or person qualifies, and do not work out a total. Work and Income decides.

## Source and terms

Each answer has `meta.source_url` and the retrieval time in UTC and New Zealand time. MSD licenses the content under
[CC BY 4.0](https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html): credit the
Ministry of Social Development. Exit codes: `4` blocked, `5` source unavailable, `6` source changed. See
`references/source-notes.md`. Check with `scripts/smoke_test.py`.
