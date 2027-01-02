---
name: nz-stop-smoking-services
description: "Find a stop smoking (quit smoking) service in New Zealand by region or town: phone, email, website, branches and what the listing says it offers, such as home visits, workplace visits, face-to-face, group, phone, text or video support and nicotine patches, gum or lozenges (NRT). Covers the local services and Quitline listed by Smokefree Aotearoa, Health New Zealand. Not for appointments or referrals, medical or vaping advice, smoking statistics, or tobacco and vape retailers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.smokefree.org.nz/api/services/list"
  thecolab.allowed_domains: "www.smokefree.org.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ stop smoking services

Local quit services from the Smokefree Aotearoa
[directory](https://www.smokefree.org.nz/quit/help-and-support/find-a-stop-smoking-service), run by Health New Zealand.

## Commands

```bash
python3 skills/nz-stop-smoking-services/scripts/cli.py services --region Whanganui --json
python3 skills/nz-stop-smoking-services/scripts/cli.py services --region Whanganui --mentions home-visits --json
python3 skills/nz-stop-smoking-services/scripts/cli.py services --search Blenheim --json
python3 skills/nz-stop-smoking-services/scripts/cli.py regions --json
```

- `services` lists services. `--region` takes a name from `regions`, or one part of it ("Whanganui", "Taupo").
  `--search` finds words in the name, description and branch names. `--mentions` is `home-visits`, `workplace`, `mobile`,
  `face-to-face`, `group`, `phone`, `text`, `video` or `nrt` (nicotine replacement).
- `regions` lists the 16 regions with their number of services.

An unknown region exits `2` and lists the regions. No match for `--search` is a normal empty answer.

## Reading the answer

- Read `description` for the area covered: one region can hold services for different parts of it. In
  Manawatū-Whanganui one covers Whanganui and another covers MidCentral.
- `--mentions` matches the listing's own words. `meta.not_mentioned` names the other services in the same search: their
  listing does not say, which is not the same as "not offered".
- Say a service is free only where its description says so.
- `branches` are names only. The source gives no branch address.
- The source lists Quitline (phone, online and text support) only under Wellington and Wairarapa. Find it anywhere with
  `--search Quitline`.
- Some `website` links open a referral form. Pass on the link and do not fill in the form.
- The source gives no dates for its listings, so say that details should be confirmed with the service.

Do not give treatment advice or choose a service for the person.

## Source and terms

Each answer has `meta.source_url` and the retrieval time in UTC and New Zealand time. The site states no reuse licence, so
credit Smokefree Aotearoa (Health New Zealand) and quote only what is needed.
`meta.partial` is true when a listing could not be read, and `meta.skipped` names it. Exit codes: `4` blocked, `5` source
unavailable, `6` source changed. See `references/source-notes.md`. Check with `scripts/smoke_test.py`.
