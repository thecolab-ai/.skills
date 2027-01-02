# Source notes

- Primary owner: Electrical Workers Registration Board (EWRB), supported by MBIE
- Primary source: https://www.ewrb.govt.nz/about-us/our-board/rules-of-the-board/secondary-legislation/
- Data licence: Crown copyright, free reuse with acknowledgement (https://www.ewrb.govt.nz/about-us/copyright/)
- Declared outbound hosts: www.ewrb.govt.nz
- Access mode: html-readonly
- Authentication: none
- robots.txt excludes only admin, security, error and generated PDF paths. None is requested
- Last verified: 2026-12-30

## Pages

| Page | Used for |
|---|---|
| the index above | finds the newest "Prescribed Classes of Registration" notice by the year in its title |
| that notice | clauses (`h4` headings), Schedule 1 (work) and Schedule 2 (standards), joined on item number |
| /registration/changes-to-electrical-worker-registration/registration-class-changes/ | one plain summary for each class |
| /about-us/news-and-notices/?category=78 and 79 | "Legislation, standards and policy" and "Registration and licensing" |

`class` makes three requests, `news` one for each page of each feed (four at last check).

## Things to know

- Commencement is a general date in clause 2 with a table of exceptions. The 2023 notice first printed the wrong item
  numbers there, so an exception whose class name disagrees with Schedule 1 gives `commences: null` and a skipped entry.
  A missing exception table or a notice title that disagrees with the index causes exit 6.
- The 2019 and 2023 notices have other layouts and are linked, not read. The 2023 notice is revoked. The 2019 limits
  still matter to people who have not renewed since 1 September 2026.
- Two classes no longer in the notice (Distribution Line Mechanic (Endorsed), and Electrical Appliance Serviceperson
  (Endorsed to Disconnect and Connect), "EASQ") are answered from the summary page with `in_current_notice: false`.
- If the summary page fails or a class lacks a summary, `class` still answers from the notice and is marked partial.
- News pages are cumulative: `start=10` repeats the first ten. Entries are kept by address and read until the page has
  no "Show more news" link. The category shown as selected must be the one asked for. "No news found." is the source's
  own empty answer.
- `latest_data` is the page's `article:modified_time`, read as New Zealand time, for the notice, and the publication
  date for news.
- Old announcements stay online, and a few name people in prosecutions. Links inside them can be dead.

Fixtures are the Board's pages cut down to a few classes and announcements, without the registrar's name.
