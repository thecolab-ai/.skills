# Source notes

- Primary owner: NDIS Quality and Safeguards Commission
- Primary source: https://www.ndiscommission.gov.au/compliance-and-enforcement-actions
- Data licence: © Commonwealth of Australia. CC BY 4.0 AU with exclusions.
- Declared outbound hosts: www.ndiscommission.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public search form uses GET with prov and a zero-based page. One request
reads ten or fewer actions. Match the echoed query, range, total and next link.
Keep the name, optional ABN and entire action heading together by article.
A repeated heading may represent a separate entry. With `--details`, read the
published location and plain text of the description inside that same article.
Attachments are excluded. Headings remain verbatim apart from whitespace.
The CLI standardises typographic dashes and preserves straight and right curly
apostrophes in the query. The Commission distinguishes these characters.
The CLI verifies the exact echo before comparing names without accents or
punctuation variants.
The fixture retains search
structure with substitute names, numbers and dates.

Use the Commission's data update date. No fixed refresh interval was verified.
Reject future dates and flag dates older than 14 days against the Sydney calendar as
a local freshness safeguard. A missing result or unavailable page leaves the
answer unknown. Access limits return a separate error. Preserve attribution
under the [source terms](https://www.ndiscommission.gov.au/copyright-and-disclaimer).

The empty fixture preserves the echoed `zzqxvzzq` query, a comment from the
search form and the complete no-match message seen on 2026-12-26.
A verified empty first page exits 0. Use retrieval time when the empty page omits the update date.
