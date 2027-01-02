# Source notes

- Publisher: Immigration New Zealand, republished by Figure.NZ (the Figure.NZ Trust)
- Primary source: https://figure.nz/table/XkEVpFM8QOIbtEqe
- Original page: https://www.immigration.govt.nz/about-us/research-and-statistics/statistics
- Dataset checked: Refugee and Protection Statistics Pack June 2026
- Outbound host: figure.nz
- Authentication: none
- Last verified: 2026-12-30

## Addresses

| Table | Page checked last | Released |
|---|---|---|
| Refugee Quota Programme arrivals by location of settlement, year ended June 2016-2026 | https://figure.nz/table/XkEVpFM8QOIbtEqe | June 2026 |

`/download-source-dataset` after a table address gives the publisher's original file. That is what this skill reads. The
`/download` address gives Figure.NZ's tidied CSV, but it answered HTTP 503 to about three requests in four when checked.

Figure.NZ lists only the current edition of a table and gives each edition a new address. The skill therefore searches
`https://figure.nz/search/?query=…&types=t` for the table's exact title (the years may differ) and publisher, and uses the
edition with the latest year. If the search fails or the title has changed, it uses the address above and warns that it
could not confirm the edition.

## Terms

- Licence: Creative Commons Attribution 4.0 International, declared in each table page's dataset metadata. Credit
  Immigration New Zealand and Figure.NZ.
- Figure.NZ terms: https://figure.nz/get-involved/our-terms. Original providers must be cited, and the site is to be used
  only for "providing data about New Zealand in an accessible format". Nothing there bars automated access.
- https://figure.nz/robots.txt asks for five seconds between requests. The skill waits that long, also between commands.

## Requests, cache and errors

A first command makes two requests per table: the search and the file. Both are kept for 24 hours in
`$XDG_CACHE_HOME/thecolab-skills/figure-nz` (or `~/.cache/...`) with their original retrieval time, and only once the file has
been read without error. A passing 503 is tried three times.

| Exit | Meaning |
|---:|---|
| 2 | Unknown name, year or option. The message lists what fits. |
| 4 | figure.nz refused or challenged the request |
| 5 | figure.nz did not answer, or answered with a server error |
| 6 | The file is missing or its layout changed. Do not answer from memory. |

## The workbook

One sheet, `Sheet1`, stacks about a dozen tables, each under its own title. The skill finds them by title:

| Title | Used for |
|---|---|
| Refugee Quota Settlement by Region | `settlement` |
| Refugee Quota Arrivals by Nationality | `arrivals` |
| Refugee Family Support Category Arrivals by Nationality | `arrivals --route family` |
| Community Organisation Refugee Sponsorship, first table | `arrivals --route sponsored` |

Tables of asylum claims, approvals, invitations, visas and undecided applications are not used. "Current to 30 June 2026" at the top
gives the data's date. If that falls before the newest year ends, the answer says the year is not complete.

When checked, every table added up to its own total in every year. The settlement figures for 2026 and the yearly totals for 2016 to 2026
matched Figure.NZ's charts. The place table is not subject to the under-five rule: it shows 3 people for Christchurch in 2015-16.
Invercargill is blank in 2020-21, when the other places add up to the national total.

The data is flagged as stale 480 days after its own date, because it is published once a year here.
