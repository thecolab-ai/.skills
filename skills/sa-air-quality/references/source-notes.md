# Source notes

Last verified: 2026-12-23
Authentication: none

The [Data SA listing](https://data.sa.gov.au/data/dataset/recent-air-quality) links to the same EPA feed.

- [EPA RSS](https://www.epa.sa.gov.au/air_quality/rss) supplied 25 hourly tables newest first. Only the latest is returned. Its title, caption and linked table date must agree. The roster check covers ten stations. Pollutant columns can move between reports. Match unique headings by name and omit CO 1 Hour wherever it occurs.
- Compared Adelaide CBD, North Haven and Oliver St with the [dated EPA table](https://www.epa.sa.gov.au/environmental_info/air_quality/new-air-quality-monitoring?view=table&date=2026-12-23+21%3A00%3A00) at 9 pm. The web table also has wind columns. The feed includes CO, for which the catalogue documents only the 8-hour field.
- The [catalogue](https://researchdata.edu.au/recent-air-quality/1952636) describes units, averaging periods and possible instrument failures. The feed gives no explicit UTC offset. The three-hour freshness warning is local policy.
- The fixture trims the feed to that hour and omits channel artwork and ancillary metadata. Recent Air Quality © Environment Protection Authority South Australia, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
