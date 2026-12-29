# Source notes

- Primary owner: Theatre Royal Hobart
- Primary source: https://www.theatreroyal.com.au/what-s-on
- Declared outbound hosts: www.theatreroyal.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one unfiltered HTML programme page. The site uses zero-based query offsets, with twelve shows on each non-final page. Validate the numbered navigation, show links, printed times against UTC time elements and the advertised performance counts. Skip individual unverified listings, including conflicting times, and name them in the warning. A missing venue label is possible. No cache or known update cadence.

Match locally within the programme view after checking all cards. The older layout with standalone articles also works with a verified programme pager or a bare single list. The parser checks single-show weekdays and the endpoints of recognised date ranges against local performance dates.

The production company field holds the credit printed above the title, if supplied. An empty match applies only to the printed fields on that page. If a listing was skipped and no verified show matched, the lookup fails verification.

A page without show cards fails verification. Invalid page numbers exit 2, missing timezone data 3, blocked or rate-limited requests 4, network failures 5 and unverifiable pages 6. Wholly past results carry a warning. Check `error.message` and any `retry_after` in JSON. A page beyond the programme may produce an upstream or verification failure.

[Theatre Royal terms](https://www.theatreroyal.com.au/terms-service) provide no open content licence. The show fixture uses synthetic data in trimmed markup. The past-end fixture retains the live pager returned for page seven when the programme ended at page six.

Theatre Royal robots.txt excludes /search/ from crawling, while this lookup reads the programme.
