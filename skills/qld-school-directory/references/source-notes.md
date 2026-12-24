# Source notes

- Primary owner: Queensland Department of Education
- Primary source: https://schoolsdirectory.eq.edu.au/
- Data licence: Creative Commons Attribution 4.0 with exclusions
- Declared outbound hosts: schoolsdirectory.eq.edu.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the homepage's state and non-state totals and GET the requested
public map collections at [state](https://schoolsdirectory.eq.edu.au/api/search/state)
and [non-state](https://schoolsdirectory.eq.edu.au/api/search/nonstate).
They are unpaged. In the verified snapshot the state collection included
24 extra ENEC outdoor/environmental centres. Excluding them gave the
advertised 1,266 state schools. All 547 non-state schools were present.
Reject changed counts, duplicate codes, unexpected paging or missing
year levels. The homepage and feeds can change at different times.

The CLI selects school-level fields, separates locality and postcode
from the final address line and links each centre code to the directory
profile. Fixture files are reduced extracts of the public school data
© State of Queensland (Department of Education) 2026, CC BY 4.0 with
exclusions. The test homepage totals are scaled to the extracts. No
staff or contact fields are stored. No enrolment data is requested.

The redirected robots.txt request returned HTTP 403, so the rules could not be verified.
