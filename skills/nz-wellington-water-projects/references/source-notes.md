# Source notes

- Primary owner: Tiaki Wai (formerly Wellington Water)
- Primary source: https://www.tiakiwai.co.nz/water-networks/projects-2/projects
- Data licence: © Tiaki Wai. Personal, informational or non-commercial use, with source and copyright acknowledged
- Declared outbound hosts: www.tiakiwai.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

- The index page holds every project as JSON in `window.allProjects`, and the filter names in
  `window.filterProps`. It listed 66 projects when checked on 30 December 2026.
- Each project page holds `Start Date` and `End Date` in its overview panel and its full update list under
  "All Updates". Pages run from 0.1 MB to nearly 10 MB, because some carry pictures inside the page.

| Index field | Use |
|---|---|
| `date` | Page update date, such as `23 December 26`. Returned as `last_updated`. |
| `status`, `type`, `location` | Lists of names. Eleven projects had no suburb tag. |
| `intro`, `description` | Summary text. Both are searched by `--place`. |
| `latitude`, `longitude` | Not returned. More than a dozen projects share one default point in Wellington. |

## Behaviour

- A project with no title or stage, a link outside the project folder, or an unreadable or future update date is
  skipped, named and counted.
- A start or end date that is not a full date is returned as written, with a note. Many projects give neither.
- A project page that shows updates in a form the skill cannot find is an error, not "no updates".
- Staff names and phone numbers in the contact panel are not returned. Update text is returned as published.
- robots.txt allows general access. Its content signals say `search=yes, ai-train=no, use=reference` and it
  shuts out named training crawlers.
