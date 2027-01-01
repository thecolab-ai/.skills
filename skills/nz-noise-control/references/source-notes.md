# General noise complaint lines

- Authentication: none
- Last verified: 2026-12-23
- dunedin https://www.dunedin.govt.nz/home-and-property/noise-control
- horowhenua https://www.horowhenua.govt.nz/Services/Home-Property/Noise-Control
- whangarei https://www.wdc.govt.nz/Community/Safer-communities/Noise-control
- palmerston-north https://www.pncc.govt.nz/Council/Regulations/Noise-control
- hamilton https://hamilton.govt.nz/do-it-online/report-it/make-a-noise-complaint/
- tauranga https://www.tauranga.govt.nz/services/noise-control

One public GET for the named council. No paging observed.

[Hamilton robots.txt](https://hamilton.govt.nz/robots.txt) sets a five-second
crawl delay. Wait at least five seconds between Hamilton requests. Search
and AI input are allowed, training and fine-tuning are prohibited
(`search=yes, ai-train=no, ai-input=yes`). Named bots and HTTP clients
including python-requests, Wget and Scrapy are disallowed sitewide.

Dunedin may block automated requests with a Cloudflare challenge or
HTTP 403, even on home connections. Treat the contact details as unknown.

See SKILL.md for each site's copyright terms.
The trimmed fixtures substitute dummy numbers, dates and sample wording.

Match the complaint paragraph and the relevant callback or investigation
wording. Check local telephone links against the visible number when linked.
Tauranga lists two plain-text numbers with different area codes. Dunedin has a
separate contact table for other problems. Exclude comments and avoid extracting
footer contacts. Only Hamilton and Dunedin displayed a page revision date.
Use the local calendar date. Service changes since publication are unknown.

Exit 2 indicates invalid arguments, 4 blocked or limited access, 5 another
network error, and 6 changed or incomplete content.
