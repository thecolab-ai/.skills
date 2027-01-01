# Source notes

- Primary owner: New Zealand Film Commission
- Primary source: https://www.nzfilm.co.nz/api/search/films
- Data licence: New Zealand Film Commission copyright. No open licence identified.
- Declared outbound hosts: www.nzfilm.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The filmography's public JSON search takes q and pg. Validate the returned
page, count, neighbouring page links and unique URLs. The ordinary page
parameter is ignored. A watch tag is only a flag in the JSON record.
Production years can be absent, including for upcoming titles. No search
refresh schedule is published.

Detail pages under /films/ supply the canonical URL, dateModified,
ordered production labels and optional credit groups. Read only the
published credit tags. The fixtures retain the API and page structure
with sample credits and no synopsis, images or identifying names.

Bad inputs, unknown film slugs (HTTP 404) and out-of-range pages exit 2. Verified empty searches exit 0, access refusals 4, network failures
5 and unverified responses 6. Site footer at https://www.nzfilm.co.nz/filmography.

The Commission’s robots.txt excludes GPTBot, Google-Extended and PerplexityBot.
