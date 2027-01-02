# Source notes

- Primary owner: GeoNet, run by Earth Sciences New Zealand
- Primary source: https://github.com/GeoNet/delta
- Data licence: [Apache License 2.0](https://github.com/GeoNet/delta/blob/main/LICENSE). Cite DOI 10.21420/0VY2-C144
- Declared outbound hosts: raw.githubusercontent.com (data), github.com (links only)
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

| File | Rows on 2026-12-30 | Used for |
|---|---|---|
| `network/marks.csv` | 266 rows for 260 marks | name, network, coordinates, datum |
| `network/monuments.csv` | 260 | monument, foundation, geology |
| `install/antennas.csv` | 466 | antenna, height and offsets |
| `install/receivers.csv` | 883 | receiver |

Fields are defined in the [network](https://github.com/GeoNet/delta/blob/main/network/README.md) and
[install](https://github.com/GeoNet/delta/blob/main/install/README.md) notes.

- Files are joined on the mark code. All rows were readable and no mark had overlapping antennas or receivers.
- Dates are UTC. Year 9999 marks an open period and is returned as null.
- Six marks have two rows, because their coordinates were replaced in 2026 (WGS84, then NZGD2000). `mark` returns both.
  `marks` returns the newest.
- Antenna height and offsets are metres from the mark. Azimuth is degrees clockwise from north.
- `ground_relationship` and `foundation_depth` have no stated unit. They are passed on as published.
- Network names come from GeoNet's `network/networks.csv` and are built in.
- `--near` and `--bbox` use the coordinates as published, without converting between WGS84 and NZGD2000. The difference
  is about a metre or two.
- Radomes, receiver firmware and session settings are in other DELTA files that this skill does not read.

GitHub's [acceptable use policies](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies)
forbid excessive automated bulk activity.
