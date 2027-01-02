# Source notes

- Primary owner: Ministry of Education (Education Workforce)
- Primary source: https://workforce.education.govt.nz/becoming-teacher-new-zealand/become-teacher-scholarships/teachnz-scholarships
- Declared outbound hosts: workforce.education.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

- Student teachers: `/becoming-teacher-new-zealand/become-teacher-scholarships/teachnz-scholarships`
- Teachers: `/current-teachers/sabbaticals-study-awards-and-study-grants`
- Principals: `/principals-and-schools/professional-development-and-support-principals/sabbaticals-and-study-awards-principals`

Programme pages are found from these three directories on every run. On 2026-12-30 they listed 5, 13 and 7.

## Parsing

- Directory cards are `.paragraph--type--callout-block` with a link, or `a.featured-article`. Cards under "Looking for something else?" are related pages and are not programmes.
- Key facts are Drupal `.paragraph--type--custom-table` divs, not HTML tables. A page can hold two rounds, such as a study award and a support grant.
- Videos, personal stories, contact sections and contact people in tables are left out.
- `scripts/webpage.py` is a small HTML tree. It refuses a page that ends early.

## Terms and robots

The [copyright page](https://workforce.education.govt.nz/copyright) licenses the material under Creative Commons Attribution 3.0 New Zealand unless otherwise indicated. The site's robots.txt disallows `/search/`, which this skill does not use.

Rounds are yearly. Notices change during a round. Requests are made one at a time.
