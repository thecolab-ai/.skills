# Source notes

- Primary owner: Christchurch Art Gallery Te Puna o Waiwhetū
- Primary source: https://christchurchartgallery.org.nz/exhibitions/?section=events
- Data licence: No event text licence identified. See SKILL.md for image restrictions.
- Declared outbound hosts: christchurchartgallery.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One read per invocation. Follow the Load more page sequence using `p`.
Pages with a continuation contain 12 event cards including featured events.
The parser treats a full page without a continuation as uncertain.
`calendar_date` comes from the calendar widget. `retrieved_at` is UTC.
One JSON-LD period can omit additional sessions. Preserve the visible event
header and session option labels instead. No form is submitted.
