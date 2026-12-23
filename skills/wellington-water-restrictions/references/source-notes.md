# Tiaki Wai residential restrictions

- Authentication: none
- Last verified: 2026-12-23
- Source: [public water restrictions page](https://www.tiakiwai.co.nz/water-networks/topic/drinking-water/water-conservation/water-restrictions).
One read of the current widget supplies all councils. There is no paging.
The level key and general explanations include inactive levels. The parser
reads the graphic on each council card, checks the detail link and joins
the matching panel by number. It preserves paragraph order. Level zero
requires an explicit graphic. No level is inferred from the season.

`scripts/provenance.py` supplies JSON metadata. The provider does not date
the cards so `source_date` is null. The CLI does not cache them. Unknown city
names exit 2, access blocks and rate limits 4, connection failures 5 and
missing or conflicting cards or incomplete rule panels 6.

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for one live read. The fixture trims the public markup and substitutes
synthetic levels and text.
