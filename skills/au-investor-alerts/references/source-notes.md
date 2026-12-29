# Source notes

- Primary owner: ASIC Moneysmart
- Primary source: https://static.moneysmart.gov.au/_data/investor-alert-list.json
- Data licence: Commonwealth of Australia, Investor Alert List open licence (conditions in SKILL.md)
- Declared outbound hosts: static.moneysmart.gov.au,moneysmart.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Source: Moneysmart website, moneysmart.gov.au, 23/12/2026. The Investor Alert
List is not exhaustive and is based on the information available to ASIC at
the time of publication.

The public page links the full file. No upstream paging or independent total.
Validate each row before filtering. The fixture retains selected corporate
rows and fields. Compared legacy display, name and alias hits, category and
second-page ordering to the page rules and JSON. Do not treat a legacy
migration timestamp as a known date of first publication.

Bad inputs, offsets and local misses exit 2, missing Sydney zone data 3,
access limits 4, transport errors 5, and invalid JSON, an empty array or
unexpected structure 6.

The page displays registered business names from realCompany only for
Imposter alerts. Use only realCompanyName from those objects. The official
detail fragment uses the listed name slug followed by the numeric ID.
The default sort uses dateUpdated before the Pre 2023 display substitution.
Skip invalid records by zero-based file index, ID and listed name when
available. A later valid copy can still supply an otherwise unusable ID.
