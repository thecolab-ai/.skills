# Source notes

- Authentication: none
- Last verified: 2026-12-23
The department's [finder](https://www.education.sa.gov.au/parents-and-families/enrol-school-or-preschool/find-a-school-zone-or-preschool-catchment-area)
uses the [2026 and 2027 configuration](https://www.education.sa.gov.au/nested-content/school-zone-finder/2026-v1/js/lsa-config.js)
and [FindASchool19](https://lsa.geohub.sa.gov.au/server/rest/services/Hosted/FindASchool19/FeatureServer).
Verified 23 December 2026. The information page can refuse cloud requests.
The CLI only calls the public ArcGIS service, without authentication.

Resolve a single polygon layer by its exact year and level name on every call.
Use the finder's point intersection in EPSG:4326, limiting output to
`is_visible_fas=1`. Secondary rows must also say `schoolzone=Y`.
The finder separately looks up operating sites and alternatives. Its full
results can differ. The skill returns the polygon labels alone.

Two requests check the same point, one for count and one for attributes.
Require matching counts and a false transfer-limit flag. Fail on truncation,
missing fields or a changed layer. Invalid rows and duplicate object IDs
are withheld with their positions. Exit 4 signals blocking, 5 unavailability
and 6 a schema or completeness failure. No cache or inferred update date.
The enrolment year in `latest_data` is the map period.

The fixture contains trimmed Year 7 records © Department for Education,
Government of South Australia. [Reuse conditions](https://www.education.sa.gov.au/copyright)
require attribution and permission for changes, subject to specific licences
and third-party restrictions.

SA Education robots.txt excludes /search and /uploads/, which this lookup avoids.
