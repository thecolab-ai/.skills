# Wellbeing map source

- Source: https://www.healthnz.govt.nz/health-topics/mental-health/where-to-get-help/wellbeing-support
- Authentication: none
- Last verified: 2026-12-23

One HTML GET supplies the lazy-load-map GeoJSON and service filter options.
Use the page's last update, distinct from clinical review or listing dates.
Convert string coordinates to numbers and cross-check both point fields.
Retain primary phone text only. The alternate field can lose leading zeros.
The fixture retains trimmed element and feature structure with example records.

Optional contact fields can be null. Check `meta.partial`, `meta.skipped` and `meta.warnings` for invalid fields and skipped markers. Counts and pages cover readable markers.

Health NZ robots.txt disallows automated access to this path. Check permission before use.
