# Source notes

- Primary owner: Ministry of Education via Figure.NZ
- Primary source: https://figure.nz/table/aA9sVAqNXF9YCW5j
- Data licence: CC BY 4.0, Ministry of Education via Figure.NZ
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Read the table metadata and the linked CSV export. The page also paginates
related charts, which do not form part of the unpaged CSV. Check row count,
latest term, continuous terms, consistent regions and all measure/unit pairs.
Match by identifiers because rows for other terms can be interleaved.
The fixture is a trimmed Regional Council extract from the November 2026
release with rows reordered. The underlying Ministry of Education
[series](https://www.educationcounts.govt.nz/statistics/attendance) relies
on participating schools providing electronic records. Releases are termly.
The latest term here refers only to the Figure.NZ series.

Totals count areas in the selected term. Null or unparseable observations
are reported as unknown. A damaged record or conflicting observations
leave the affected measure unknown. `skipped_count` covers the download
and `skipped` identifies records by CSV row (header is row 1) and reason.
The release count, term coverage and overall measure set must still agree.
Exit 2 for bad input or unavailable period,
4 blocked, 5 unavailable and 6 for unverifiable data. Honour the five-second
robots.txt delay between CLI calls as well as within each call.

A header alone exits 6 unless the release also declares zero data points.
In that case the release term returns an empty partial result with attendance unknown.
A region miss exits 2 on a complete release or 6 if rows were skipped.
If the declared count exceeds the term, area and measure combinations,
only verified duplicate observations can explain the excess.
