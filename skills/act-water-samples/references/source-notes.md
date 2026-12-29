# Source notes

- Primary owner: ACT Government
- Primary source: https://www.data.act.gov.au/d/h2te-g7yz
- Data licence: ACT Government. No dataset-specific licence stated.
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The [public resource](https://www.data.act.gov.au/resource/h2te-g7yz.json) includes
pre-filled dates with no results. A count query checks total and populated rows
and latest row update against a single ordered read, capped at 2,000 rows plus
one overflow sentinel. Cached column statistics lagged the live count. The
parser expects 17 entries per populated date. It withholds duplicate date-site
identifiers, names unreadable rows and lists dates with incomplete coverage.
Published rows are the portal's Micro Result count before filtering or skips.
The source's Location 1 field supplies the longitude and latitude of each site.

The [monitoring page](https://www.act.gov.au/environment/water/water-quality/how-water-quality-is-monitored)
describes weekly seasonal microbial sampling. The ten-day warning threshold allows
three additional days for publication. The season-specific resource can still
serve explicit historical dates. The latest result date is distinct from the
portal update and from the last empty future row.

Compared the 1,020 records and 442 populated Micro Result fields with the
resource CSV, including Ngadyung Beach, Tharwa Bridge and Cotter Campground.
The fixture is a trimmed ACT Government extract with two sites on one reporting
date and one future placeholder. See the [copyright statement](https://www.act.gov.au/copyright).

The ACT data portal’s robots.txt asks for one second between requests.

The empty fixture pairs the two zero counts with the empty array returned using `$where=1%3D0`. The scheduled fixture uses 28 April 2027, when all 17 rows omitted both Micro fields.
