# Source notes

- Primary owner: Taituarā – Local Government Professionals Aotearoa
- Primary source: https://lgjobs.careercentre.net.nz/Job/Rss
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: lgjobs.careercentre.net.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use one RSS download and one board page. The board paginates but the RSS channel includes all pages. Require its item count to match the board total, unique job IDs, and agreement with the first page links. A concurrent change can cause the lookup to fail. The skill does not fetch applications or follow redirects to recruiter sites.

Some RSS links use the recruitment provider's host. Use the same lower-case path on LGJobs as seen on board pages one and four. The fixture trims the feed to three listings and removes descriptions. The CLI uses `scripts/provenance.py` for UTC retrieval time and source metadata. A listing's closing date is not a publication date.
