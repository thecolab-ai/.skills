---
name: nz-venue-capacities
description: "Which New Zealand venues can hold a given number of people: the cocktail (standing), dining (seated), theatre and meeting capacities and number of spaces listed for about 320 venues on NZ Venues (nzvenues.co.nz). Use to find or compare wedding, conference, function or party venues by region and group size, or to look up one venue's capacity. Not availability, hire prices, contacts, room-by-room figures, legal occupancy limits or council halls, and only venues advertised on that site."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "events"
  thecolab.source_owner: "NZ Venues (Fable NZ Ltd)"
  thecolab.source_type: "commercial"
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
  thecolab.source_url: "https://nzvenues.co.nz/capacities"
  thecolab.allowed_domains: "nzvenues.co.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# NZ Venues capacities

Reads the [capacity table](https://nzvenues.co.nz/capacities) on NZ Venues live. Run from the skill folder.

```sh
python3 scripts/cli.py search --location "Central Otago" --json
python3 scripts/cli.py search --location Wellington --min-dining 200 --sort dining
python3 scripts/cli.py search --min-theatre 500 --min-meeting 100
python3 scripts/cli.py search awapuni                     # words in the venue's name
python3 scripts/cli.py locations --json                   # the site's location labels
```

Every `--min-…` given must be met. `--sort` with a layout puts the largest first.

## Reading the answer

- Figures are numbers of people as the site shows them: `cocktail` standing, `dining` seated at tables,
  `theatre` in rows, `meeting` for meetings. The site does not say whether a figure is for one space or for
  several together. Tell people to confirm with the venue.
- **The table can disagree with the room list on the venue's own page.** Akarana Event Centre is 120 for meetings in
  the table and has a room for 180 on its page. Embassy Theatre is 300 and its largest rooms are 50. So a
  `--min-…` search can miss a venue or include a wrong one. Give the `url` and say to check the rooms there.
- **null means the site shows 0**, which may only mean that no figure was given. Do not say that the venue
  cannot host that layout. `printed_as_zero` names those layouts. `meta.no_figure_left_out` counts venues left
  out of a `--min-…` search only for that reason, and a note names the first ten.
- `location` is one of the site's own labels, matched whole. Neighbouring labels are separate: also try
  Canterbury with Christchurch, Waiheke Island with Auckland, Bay of Plenty with Tauranga, Mount Maunganui and
  Rotorua, and Waikato with Hamilton.
- `page_changed_at` (UTC) is when the site map says the venue's page last changed. It does not show that the
  capacities were checked then. The table itself has no date. `meta.latest_data` is the newest of these.
- `meta.truncated` says whether more venues match than are shown. An empty list means none matched.
- If `meta.partial` is true, report what `meta.skipped` lists. It can be an unreadable row, venues missing from
  the table, or a site map that could not be read, which leaves `page_changed_at` null.

Exit codes: 2 bad request, 4 blocked, 5 site unreachable, 6 page changed.
The site's bot protection refuses some requests at random. On exit 4, wait and try later. Do not work round it.

## Terms

NZ Venues' [terms](https://nzvenues.co.nz/terms-and-conditions) do not permit people under 18 to use the service,
and provide it "as is" with no warranty. They state no reuse licence. Link to the venue's page.
See [source notes](references/source-notes.md).
Checks: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (one live search).
