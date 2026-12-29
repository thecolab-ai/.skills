# Source notes

- Primary owner: Australian Broadcasting Corporation
- Primary source: https://www.abc.net.au/news/justin
- Data licence: ABC terms of use, personal non-commercial use only.
- Declared outbound hosts: www.abc.net.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the Just In module under channelpage in the page's embedded
__NEXT_DATA__ JSON. Verify zero offset and initial collection size against
the publisher's pagination fields. Count only those cards. The separate
Load more stories action is outside scope. ABC's card time corresponds
to lastUpdated and can differ from firstPublished. No update interval is
assumed. Warn on pages with no verified publication in the last 24 hours.
That threshold is a local freshness check.

The fixture keeps a trimmed collection structure with example headlines,
links and IDs. No copyrighted news stories are bundled. Run
scripts/test_contract.py offline and scripts/smoke_test.py for live checks.
scripts/provenance.py supplies standard response envelopes.

ABC robots.txt disallows named agents including ChatGPT-User, GPTBot and ClaudeBot on this path.

A zero total with a matching empty initial collection exits 0. Coverage remains unknown. Conflicting page data exits 6.
