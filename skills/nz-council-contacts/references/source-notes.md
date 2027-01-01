# Govt.nz organisation directory

- Authentication: none
- Last verified: 2026-12-23
- Source: https://www.govt.nz/organisations/

Read the single A-Z page and, for one unambiguous council, its linked
profile. Match council slugs and five separately named councils. Deduplicate
alias links, require 78 distinct council paths and validate the sector, name and
two copies of the profile contact card. Council websites are never fetched.
No pagination or cache. Network challenges and unexpected formats give errors.
Use the A-Z “see” references as exact aliases, including the leading
article form of names filed with a trailing “, Te”. Skip mismatched
name/link pairs and count only verified councils in `indexed`. A miss in
a partial index exits 6.

The index and each council page have independent last-updated dates.
Use the profile date as latest_data for an individual council, otherwise
the index date. No regular update interval is given. Treat accuracy today
as unknown even when the update is recent.

Trimmed index and Environment Canterbury fixtures adapted from
https://www.govt.nz/organisations/environment-canterbury/ and the A-Z.
© New Zealand Crown, Govt.nz, CC BY 4.0 with exceptions as linked in SKILL.md.
Run scripts/test_contract.py offline and scripts/smoke_test.py for a live profile.

Govt.nz returned HTTP 404 for robots.txt, so no crawler rules were available.
