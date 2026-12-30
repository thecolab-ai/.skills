# Watercare Services Limited

[Projects around Auckland](https://www.watercare.co.nz/home/projects-and-updates/projects-around-auckland)

Authentication: none
Last verified: 2026-12-27

Read the rendered HTML on one public directory page. Match desktop and mobile
cards in order, including title, summary and project path. For a selected slug,
fetch only that linked page. Check its first main heading against the card
and read the three labelled header values. Some pages have another h1 in
the body. Return distinct subsequent h1 to h3 headings in document order.
Report labelled PDF links from assets.watercare.co.nz/media/ in page order,
once per URL. Only www.watercare.co.nz is fetched. Only the header supplies
the status label. Publication date is unknown
(`latest_data` is null). No guarantee of freshness or full suburb coverage.

`listed` counts directory projects including skipped pairs, `total` counts
verified matches. Incomplete, ambiguous or disagreeing pairs are named in
`skipped`. A miss with skipped cards exits 6. Paging covers only
the directory, with no crawl of related pages or downloads. Exit 2 for input
or no match on a populated page, 4 blocked or limited, 5 fetch failure, 6 changed or incomplete
source. `scripts/test_contract.py` runs offline against trimmed page structures
with substitute values. The smoke test also reads the live directory.

A directory heading without project cards exits 6. Local works remain unknown.
