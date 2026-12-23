# Watercare source notes

[Watercare Services Limited — Auckland dam levels](https://www.watercare.co.nz/home/about-us/what-we-do/water-collection-treatment-and-monitoring/water-levels-of-the-dams)
supplies all ten dams in one response. Last verified: 2026-12-23

Authentication: none

No account, browser or paging is needed. See SKILL.md for copyright conditions.

The CLI decodes the page's JSON script chunks without running JavaScript.
The TotalStorage component's initialData contains the following fields.

- `currentDamLevels[].volumePercentage` gives each dam's fullness.
- `actualTotalStoragePercentage.volume` must match the tooltip's
  `volumePercentage`. The same tooltip gives `lastWeekVolumePercentage`.
- `averageDamLevels` is the published reference percentage.
- `damLevelsUpdateDate` dates the snapshot. No separate timestamp for the
  prior week comparison is implied. The age thresholds are local checks,
  independent of Watercare's publishing schedule.

The fixture uses the trimmed chart structure with substitute percentages.
Exit 2 means invalid input, 4 blocked or rate limited, 5 unavailable and 6
missing, inconsistent, stale or future data. The CLI checks all ten readings
even when filtering by name.
