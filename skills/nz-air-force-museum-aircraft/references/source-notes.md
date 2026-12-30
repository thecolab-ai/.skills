# Source notes

- Primary owner: Air Force Museum of New Zealand
- Primary source: https://airforcemuseum.co.nz/aircraft/
- Data licence: Air Force Museum of New Zealand and third parties. Permission required to reproduce material unless otherwise stated.
- Declared outbound hosts: airforcemuseum.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Each command reads one HTML page. Verify the final URL and canonical link.
Some aircraft profiles omit the canonical link. Accept a matching `og:url`
in that case. Reject conflicting URLs. A profile request that returns HTTP
404 or redirects to the museum’s `/404-page/` exits 2.

Read only the heading and specification panel. No paging observed. A missing
panel or unexpected format exits 6. The article modification metadata
is specific to the page. No update schedule is given.

The [terms](https://airforcemuseum.co.nz/terms/) require permission for
reproduction unless otherwise stated. The fixtures retain trimmed
markup with invented models, dates and specification values.

The museum’s robots.txt permits reference searches, excludes AI training and blocks named crawlers including GPTBot, ClaudeBot and CCBot.
