---
name: nz-school-employment-support
description: "Which organisations help disabled, neurodivergent or unwell New Zealanders into work, by region: the contracted providers of Employment Service in Schools, the pilot that helps secondary students with a disability or health condition move from school to a job, and Work and Income's wider list of Employment Service and Mainstream providers for after school, with websites and phone numbers. Also the published rules on who can take part and how to apply, and when the school pilot ends. Not for deciding who qualifies, making a referral, funding or ORS, disability support services or NASC, Youth Service, or job listings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "social-policy"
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
  thecolab.source_url: "https://www.workandincome.govt.nz/work/find-jobs/how-to-choose-the-right-job/employment-service-in-schools"
  thecolab.allowed_domains: "www.workandincome.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ school employment support

Work and Income's provider lists for disabled students leaving school, and for people with a disability or health condition
who want work.

## Commands

```bash
python3 skills/nz-school-employment-support/scripts/cli.py in-school --region Canterbury --json
python3 skills/nz-school-employment-support/scripts/cli.py in-school --json
python3 skills/nz-school-employment-support/scripts/cli.py employment-service --region Northland --json
python3 skills/nz-school-employment-support/scripts/cli.py employment-service --search autism --json
python3 skills/nz-school-employment-support/scripts/cli.py rules --json
```

- `in-school` gives the providers of Employment Service in Schools, for students still at secondary school.
- `employment-service` gives the wider list, for people who have left school or are not covered by the school pilot. With
  `--region`, providers listed as nationwide are added. `--search` looks in provider names and regions.
- `rules` gives the school service's own wording: who can take part, what they get, how to apply and other support.

`--region` is any part of a region name. The two lists use different regions, and a region that is not in the list exits `2`
and shows the ones that are. For `in-school` that means Work and Income lists no provider there: try `employment-service`.

## Reading the answer

- **Check the pilot dates first.** `meta.pilot_dates` has what each page says about when the pilot ends. On 2026-12-30 the
  student page said 30 June 2026 and the page for schools, updated later, said 30 June 2027. When `meta.notes` says they
  differ, tell the user and suggest asking the school or emailing `meta.programme_email`.
- `meta.coverage` is the page's own wording. In Auckland only parts of the region are covered.
- `meta.referral_form` links the form that the student, family, school and provider fill in.
- `areas_noted` is set where the page ties a provider's contact to an area, such as "South" or "West".
- The school page gives only named staff as contacts. This skill leaves them out. Students apply through their school, and
  the source page has the contacts.
- In `employment-service`, emails that name a person are left out and counted in `personal_emails_left_out`. Phone numbers are
  as published for the provider, and some are mobiles.
- `page_updated` is when Work and Income last updated the list. It does not say whether a provider has places.

Do not say that a student qualifies and do not fill in a referral. Read out the published conditions.

## Source and terms

Each answer has `meta.source_url` and the retrieval time in UTC and New Zealand time. MSD licenses the content under
[CC BY 4.0](https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html): credit the
Ministry of Social Development. `meta.partial` is true when something could not be read, and `meta.skipped` names it.
Exit codes: `4` blocked, `5` source unavailable, `6` source changed. See `references/source-notes.md`. Check with
`scripts/smoke_test.py`.
