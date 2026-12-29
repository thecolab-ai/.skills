# Source notes

- Primary owner: SafeWork NSW
- Primary source: https://www.safework.nsw.gov.au/compliance-and-prosecutions/prosecutions
- Data licence: CC BY 4.0 with exclusions. © State of New South Wales (SafeWork NSW). For current information go to safework.nsw.gov.au.
- Declared outbound hosts: www.safework.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET reads all year and month sections. Both component and content_container
IDs occur. Ignore empty spacers. Bind the h2 heading, h3 date and paragraphs
within the same container. Preserve any differences between a heading date and
the wording of the outcome. The page has a separate notice about changes to
the 2017 Regulation. The skill does not interpret it or recalculate penalties.

The publisher describes quarterly updates. Reject a future modification date.
Warn on a page older than 125 days (quarter plus about a month), or a newest heading
older than 185 days (about two quarters). A changed or incomplete page fails.
An unreadable case is identified by its source anchor and makes the list
partial. No match in a partial list is inconclusive.

The fixture trims two corporate entries, omitting incident details. Attribution
and links to the licence and access terms are in SKILL.md.

A summaries section without readable cases exits 6. A filter miss exits 2, or 6 if skipped entries could match.
