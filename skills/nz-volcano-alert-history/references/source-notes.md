# Source notes

- Primary owner: GeoNet, run by Earth Sciences New Zealand
- Primary source: https://github.com/GeoNet/data/tree/main/volcanic-alert-levels and
  https://github.com/GeoNet/data/tree/main/aviation-colour-codes
- Data licence: [CC BY 3.0 New Zealand](https://www.geonet.org.nz/policy). DOI 10.21420/we5s-1n52 (alert levels) and
  10.21420/6408-6g82 (aviation colour codes)
- Declared outbound hosts: raw.githubusercontent.com (data), github.com (links only)
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

Each volcano has one small file per series. A command reads one or two of them. All 24 files (112 alert periods, 88
aviation periods) were read without a skipped row, and the open periods matched GeoNet's live levels on 2026-12-30.

- File names are kept in `VOLCANOES` in `scripts/cli.py` because GeoNet spells some differently in the two folders,
  including `ACC_AucklandVolcanicFeild.csv`, `TaranakiMaunga` and `TuhuaMayorIsland`. A renamed file gives exit 6.
- Year 9999 is GeoNet's mark for an open period. It is returned as null.
- Periods meet to the second. The Whakaari aviation file repeats one 2013 period (returned once) and leaves out
  one hour on 16 December 2024 (reported in `notes`).
- Alert level system 1 ran from December 1994 to August 1995 and only for Ruapehu, system 2 to June 2014, and system 3
  since 1 July 2014. The [README](https://github.com/GeoNet/data/blob/main/volcanic-alert-levels/README.md) defines each level.
- GeoNet sets the time to midday, NZ time, when only the date of an old alert level change is known. Aviation times come
  from the notices sent to pilots and can be up to an hour out.
- `latest_data` is the start of the newest recorded change for that volcano. A quiet volcano can show 2014 and still be
  up to date. The files carry no edit date.

GitHub's [acceptable use policies](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies)
forbid excessive automated bulk activity.
