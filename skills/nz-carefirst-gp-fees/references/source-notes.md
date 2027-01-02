# Source notes

- Primary owner: Carefirst, a general practice group in New Plymouth
- Primary source: https://carefirst.co.nz/fees/
- Declared outbound host: carefirst.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

## Terms

No website terms and no ban on automated access were found. [robots.txt](https://carefirst.co.nz/robots.txt) disallows only
`/wp-admin/`. The [patient privacy page](https://carefirst.co.nz/patient-privacy/) covers patient records, which this skill
never touches. No reuse licence is given.

## Requests

All are public WordPress records under `https://carefirst.co.nz/wp-json/wp/v2/`.

| Record | Page | Used for |
|---|---|---|
| `pages/2904` | [Fees](https://carefirst.co.nz/fees/) | `acf.fees`: tables with `title`, `rows` and `notes` |
| `clinic` | clinic pages | name, address, phone, `acf.office_hours` |
| `pages/13` | [Enrolments](https://carefirst.co.nz/enrolments/) | the sentence about new patients |
| `pages/1508` | [After hours](https://carefirst.co.nz/after-hours-gp-care/) | after-hours advice |

`_fields` keeps staff details out of the replies. `modified_gmt` is UTC and is shown as a New Zealand date.

## Traps

- The first row of a fee table holds its headings. An unused fifth column is blank in some tables.
- The fee fields inside the clinic records are empty. Only page 2904 has the fees.
- `new_patients` is "welcome" only when a sentence welcomes new patients, names the clinic (or all clinics) and has no
  limiting word such as "not", "only" or "waitlist". Any other sentence is returned for people to read.
- On 2026-12-30 the Moturoa page listed Saturday twice and no Sunday, and the urgent care page listed weekdays only. The
  skill says so and does not fill the gap.
- The after-hours number is returned as printed: "0800 7722 7587".
