# Source notes

- Primary owner: NSW Government
- Primary source: https://www.nsw.gov.au/have-your-say
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: www.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [NSW robots.txt](https://www.nsw.gov.au/robots.txt) disallows query strings (`/*?*`). This lookup posts a fixed read-only search without URL parameters. It applies your filters locally.

The skill sends a read-only JSON POST to `/api/v1/elasticsearch/prod_content/_search`
for type consultation, end time at or after now. Fetch up to 200 published
records in one request. The HTML can retain older entries. Require an exact
matching total, successful shards, valid dates and distinct public paths.
Reject paged and oversized responses. Discard redirected responses. If only
a trailing slash was added, repeat the same POST once directly at that URL.
Require the response to include a filter aggregation for the requested
consultation scope with a count equal to the exact hit total, even for empty
results. Skip expired entries with a warning. No keyword is sent to the server.

Use Unix seconds in the finder response to derive Sydney calendar dates.
On verification the Local Area Pedestrian Planning entry had an earlier
index cutoff than its linked project on the same day. No precise closing
time is returned. The fixture retains three records with fields trimmed
and the total adjusted. Attribution and terms in SKILL.md apply.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

Warnings identify unknown agencies and skipped projects. Check `meta.partial` and `meta.skipped` before reporting coverage.

A verified empty listing exits 0. No consultations listed. Other opportunities remain unknown.

The empty fixture is the public search response with an additional exact `title.keyword` filter for `ZZZNOTAREALITEM999`, retaining the scope aggregation and omitting the elapsed time. All five shards succeeded and the exact hit count was zero.
