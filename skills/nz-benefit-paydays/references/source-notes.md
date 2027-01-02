# Source notes

- Primary owner: Work and Income, Ministry of Social Development
- Primary source: https://www.workandincome.govt.nz/eligibility/seniors/superannuation/payment-dates
- Data licence: CC BY 4.0, credit the Ministry of Social Development (https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html)
- Declared outbound hosts: www.workandincome.govt.nz,map.workandincome.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

Public HTML pages, no key. The robots files of [Work and Income](https://www.workandincome.govt.nz/robots.txt) and
[MAP](https://map.workandincome.govt.nz/robots.txt) have no exclusions for general agents. Checked 2026-12-30.

| Page | Used for |
|---|---|
| [NZ Super payment dates](https://www.workandincome.govt.nz/eligibility/seniors/superannuation/payment-dates) and [Veteran's Pension payment dates](https://www.workandincome.govt.nz/eligibility/seniors/veterans-pension/payment-dates) | This year's dates for each payment, updated yearly |
| [Fortnightly paydays](https://map.workandincome.govt.nz/map/deskfile/calendars/fortnightly-paydays.html) in MSD's policy guide (MAP) | Fortnightly paydays, 1998 to 2027. They were on Wednesdays until 31 March 1999 |
| [News](https://www.workandincome.govt.nz/about-work-and-income/news) | Finds the holiday notices, by title or by "when you'll be paid" in the summary |

## Shape and traps

- The seniors pages mark only some moved dates. On 2026-12-30 they noted Easter ("paid early on 3 April") but showed 2 June
  and 29 December 2026 as normal, although the King's Birthday and Christmas notices moved both. The notices are the record of
  changes. For current and future dates, `next` and `calendar` try to read them and report any gaps.
- Notices state a move as a two-column table (Easter, Anzac Day, Christmas) or as a sentence (King's Birthday, Labour
  weekend). Waitangi Day and Matariki 2026 say there is no change.
- Notice dates often leave out the year. The year is worked out from the weekday and the day the notice was published: the
  Christmas 2026 notice's "Tuesday 5 January" is in 2027. A date whose weekday fits no year nearby is refused, not guessed.
- The Matariki 2026 notice says "10 July 2025" for its closure. That text is passed on as published.
- The seniors pages cover one year. For later years the dates come from MAP and `calendar_source` says so.
- For past years only the regular dates are given. Their holiday moves are not looked up.
- `next` reads notices published in the last 120 days. `calendar` reads those since November of
  the year before. The main listing holds this year's news, and older news is in a page for each year that it links to.
