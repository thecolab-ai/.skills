# Source notes

- Primary owner: State of Victoria (Department of Transport and Planning)
- Primary source: https://transport.vic.gov.au/tickets-and-payments/fares/metropolitan-train-tram-and-bus-fares
- Data licence: CC BY 4.0, exclusions apply.
- Declared outbound hosts: transport.vic.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Two public GETs with no paging. The metropolitan page embeds the accordion content in its Next.js page data. Read the myki Money and Pass HTML tables, expand the four-row Free Tram Zone cell and keep the text outside the tables. The heading and page update stamp come from the same route.
The separate [annual notice](https://transport.vic.gov.au/news-and-resources/news/annual-fare-change) supplies a dated change, concession and holiday exceptions. On verification the table showed AUD 5.70 full fare daily for Zone 1 + 2 while the 2 January 2027 announcement listed AUD 11.60. The difference is flagged in either direction. A change to that notice's layout or subject may require review.

Fixtures trim the public page data to title, timestamp, two accordion entries and the article text. © Copyright State of Victoria (Department of Transport and Planning), [CC BY 4.0 with exclusions](https://transport.vic.gov.au/website-terms/copyright).

Transport Victoria’s robots.txt excludes API and journey planner paths. This lookup reads public web pages outside those paths.
