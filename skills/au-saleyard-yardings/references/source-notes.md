# Source notes

- Primary owner: Meat & Livestock Australia Limited
- Primary source: https://api-mlastatistics.mla.com.au/report/4
- Data licence: MLA Market Report and Information Terms of Use
- Declared outbound hosts: api-mlastatistics.mla.com.au, www.mla.com.au (terms only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

MLA Statistics API report 4 gives daily saleyard yardings by category.
The head counts in the separate indicator reports can span multiple
days and do not establish how many animals were yarded on a given day.
No login or cache. API robots.txt returned HTTP 403, so its rules could
not be verified.

Match yard codes and states to the single directory response, requiring
its declared count. Fetch a category and inclusive seven-day interval
with up to five 100-row pages. Require a consistent count and disclaimer.
Filter the verified rows locally. A repeated date, category, yard and
transaction type makes the records ambiguous. Unknown yard codes or
unreadable counts cause a partial result. An empty period
succeeds with no results. An empty directory is an error (exit 6).

Reproduced courtesy of Meat & Livestock Australia Limited – www.mla.com.au

The fixture includes a short sheep report and matching directory rows
with the directory count adjusted. See the [MLA data terms](https://www.mla.com.au/general/Terms-and-conditions/data-and-information/).
