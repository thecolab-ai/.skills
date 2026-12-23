---
name: nzqa-ncea-stats
description: "Look up official NCEA, University Entrance and Scholarship results for New Zealand secondary schools as a whole: literacy and numeracy, attainment rates by level, region, gender, ethnicity or school equity group, how many students take a subject, how hard a Scholarship subject is to get, and results for one achievement or unit standard, over the last ten years. Use for questions such as what is the NCEA Level 2 pass rate in Northland, or are fewer students taking physics. National and regional figures only: NZQA publishes no results for individual schools here, and this does not rank schools."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "education"
  thecolab.source_owner: "New Zealand Qualifications Authority"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www2.nzqa.govt.nz/ncea/understanding-secondary-quals/secondary-school-stats/"
  thecolab.allowed_domains: "www2.nzqa.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NCEA, University Entrance and Scholarship statistics

NZQA publishes yearly files that each cover the last ten years. The newest covers 2016 to 2025 and is dated 2 March 2026. The CLI finds the newest files itself.

## CLI

```bash
python3 skills/nzqa-ncea-stats/scripts/cli.py attainment --level 2 --region northland --json
python3 skills/nzqa-ncea-stats/scripts/cli.py attainment --level ue --ethnicity all --year 2025 --json
python3 skills/nzqa-ncea-stats/scripts/cli.py attainment --level literacy-numeracy --year 2025 --json
python3 skills/nzqa-ncea-stats/scripts/cli.py subject physics --level 2 --json
python3 skills/nzqa-ncea-stats/scripts/cli.py scholarship physics --json
python3 skills/nzqa-ncea-stats/scripts/cli.py standard 91164 --json
python3 skills/nzqa-ncea-stats/scripts/cli.py files --json
```

- `attainment --level 1|2|3|ue [--year-level 11|12|13]` - share of students gaining each qualification. Defaults to the usual school year for it.
- `attainment --level literacy|numeracy|literacy-numeracy` - one Level 1 requirement or both together. Defaults to Year 11. Use `--year-level 12` or `--year-level 13` for later school years.
- `subject NAME [--level 1|2|3]` - how many students take a subject, and its results.
- `scholarship NAME` - share of results awarded Scholarship or Outstanding Scholarship. `all` lists every subject.
- `standard NUMBER` - national results for one achievement or unit standard. Downloads an 11 MB file.
- `files [--year YEAR]` - links to all NZQA files, including endorsements and standards by region or group, which have no command here.

`attainment`, `subject` and `scholarship` take one of `--region`, `--gender`, `--ethnicity` or `--equity` with a name or `all`. All but `files` take `--year`, `--from`/`--to` and `--limit`. All take `--json`. Unknown names are errors that list the choices.

## Reading the results

- **No school-level results.** These files stop at region. Do not build school rankings or imply a school's result from its region.
- **Say which rate you quote.** `current_year_rate_percent` is students who gained it that year. `cumulative_rate_percent` is students who had it by the end of that year.
- Check `meta.complete` before quoting a trend. Attainment warnings name years and groups with conflicting or invalid figures and count the rows excluded. Identical repeats count once.
- **The full Level 1 qualification is counted differently.** It covers only students entered for 80 or more credits. Levels 2, 3 and UE cover everyone enrolled. Do not compare them.
- **Literacy and numeracy** count domestic students enrolled in the selected school year, including those who have yet to gain NCEA. These are attainment rates across all pathways. Do not describe them as pass rates for a particular test.
- **`null` is not zero.** NZQA withholds figures for fewer than 5 students. `small_cohort` marks groups under 30, which swing widely.
- **Subject numbers:** use `students_assessed_14_or_more_credits` for students taking the course. Subjects have been renamed and merged; `warnings` lists similar names with their years.
- **Ethnic groups overlap**, so do not add them up. `--equity` groups schools by the barriers their students face (`Fewer`, `Moderate`, `More`) and says nothing about school quality.
- What a standard or qualification is, and who teaches it: use `nzqa-qualifications`.

## Terms

[CC BY 4.0](https://www2.nzqa.govt.nz/about-this-site/copyright/). Attribute NZQA.

## Resources

- CLI: `scripts/cli.py`; output helper: `scripts/provenance.py`
- File names, columns and definitions: `references/source-notes.md`
