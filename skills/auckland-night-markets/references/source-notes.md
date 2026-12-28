# Auckland Night Markets

- Authentication: none
- Last verified: 2026-12-27
- Locations: https://www.aucklandnightmarkets.co.nz/locations
- Pricing: https://www.aucklandnightmarkets.co.nz/pricing

Each undated page is one public GET without pagination. The footer year and
sitemap dates do not establish when the timetable or fees took effect.
The detailed pages agreed on eight Auckland entries, including two on
Wednesday. About Us said seven. The homepage called the Kelston supermarket
Woolworths while Locations used Countdown. Keep the Locations wording.
Other cities are outside scope. In particular the homepage listed a Hamilton
Friday missing from both detailed pages. The Chartwell price row belongs to
Hamilton.

Match weekday and normalised venue prefix exactly once across both pages.
Report skipped venues and unmatched fees separately. Omit an ambiguous
pair from the results. Changed columns, fee units, pagination or no
verifiable rows on a partial lookup exit 6. A complete list with no match
or invalid input exits 2, access refusals and rate
limits exit 4, and other fetch failures exit 5. The fixtures trim public
markup and replace venue names and prices with examples.

An empty weekday list with no corresponding Auckland fees returns a warning
when the rest of the week is verifiable. A blank week, missing weekday list
or a fee for an explicitly empty day exits 6. Confirm the schedule with the operator.
