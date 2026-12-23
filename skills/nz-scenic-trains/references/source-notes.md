# Great Journeys New Zealand

- Primary source: https://www.greatjourneysnz.com/scenic-trains/train-timetables/
- Authentication: none
- Last verified: 2026-12-23
KiwiRail serves each timetable directly in the public route page HTML.
The CLI reads the `v-bind` JSON on the single `app-timetable` element.
Each leg gives the departure from its origin and arrival at its destination.
The next leg may leave that stop later. Never substitute one time for the other.

The two same-day services currently visit the same stations in reverse order.
A change to this assumption requires checking both directions against the page.
Operating notes come from the content blocks between the route's “Catching”
heading and its timetable, including a separate seasonal block for Coastal
Pacific. Dates in those notes qualify the schedule and do not date its publication.

The site publishes no update cadence on these pages. Fetch once per request
without caching. See [website conditions](https://www.greatjourneysnz.com/terms-and-conditions/)
for personal use restrictions.
