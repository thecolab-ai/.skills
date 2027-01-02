---
name: nz-msd-service-news
description: "The latest news and service announcements from Work and Income and StudyLink (Ministry of Social Development): what has changed or been proposed for benefits, student allowances and student loans, new MyMSD features, processing delays, rate changes from 1 April and holiday notices, with the publication date and full text of each notice. Use for \"what's new at Work and Income?\" or \"has StudyLink announced anything about student hardship?\". Not for current benefit or allowance rates, the next pay day, deciding who qualifies, a person's own application, or other ministries' news."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "social-policy"
  thecolab.source_owner: "Ministry of Social Development"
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
  thecolab.source_url: "https://www.workandincome.govt.nz/about-work-and-income/news"
  thecolab.allowed_domains: "www.workandincome.govt.nz,www.studylink.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ MSD service news

Notices that Work and Income and StudyLink publish on their own news pages. Both are run by the Ministry of Social
Development (MSD).

## Commands

```bash
python3 skills/nz-msd-service-news/scripts/cli.py news --json
python3 skills/nz-msd-service-news/scripts/cli.py news --site studylink --since 2026-01-01 --json
python3 skills/nz-msd-service-news/scripts/cli.py news --since 2025-01-01 --search "jobseeker" --json
python3 skills/nz-msd-service-news/scripts/cli.py notice https://www.studylink.govt.nz/about-studylink/news/2026/proposed-eligibility-changes-to-jobseeker-support-student-hardship.html --json
```

- `news` lists notices from both sites, newest first, from the last 180 days. `--since` goes further back, `--site` keeps
  `work-and-income` or `studylink`, and `--search` keeps notices with that text in the title or summary.
- `notice URL` gives the whole notice. Use a `url` from `news`.

## Reading the answer

- **Read the notice before saying what the rules are.** Titles stay as first published. "Proposed eligibility changes to
  Jobseeker Support Student Hardship" is from May 2026, and its text was updated in October to say the change is now law.
- `published` is when the notice came out, `page_updated` when it was last edited. Neither is the date a change takes effect:
  that is in the text. Say which one you are giving.
- Keep the source's words "proposed", "will" and "may". A proposal is not a rule.
- `summary` is `null` for StudyLink notices that are only in its yearly archive, so `--search` sees just their titles. An empty
  search is not proof that nothing was announced.
- Many holiday notices appear on both sites with different details, because student payments and benefits differ.
- When part of the period could not be read, matches come back with `meta.partial` set.
  If there are no matches in the readable pages, the command fails.
- `meta.oldest_read` shows how far back each site was read. On 2026-12-30 that was January 2025
  for StudyLink and July 2025 for Work and Income.
- `also_listed_at` is set where a site lists the same notice twice.

Do not work out a payment or say whether a person qualifies.

## Source and terms

Each answer has `meta.source_url` and the retrieval time in UTC and New Zealand time, and each notice has its own `url`. MSD
licenses the content of [Work and Income](https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html) and
[StudyLink](https://www.studylink.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html) under CC BY 4.0: credit the
Ministry of Social Development. `meta.partial` is true when a site, page or notice could not be read, and `meta.skipped`
names it. Exit codes: `4` blocked, `5` source unavailable, `6` source changed. See `references/source-notes.md`. Check with
`scripts/smoke_test.py`.
