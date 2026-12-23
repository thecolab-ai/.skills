# Source notes

- Primary owner: Department of Conservation (NZ)
- Primary source: https://www.doc.govt.nz/nature/native-animals/birds/bird-songs-and-calls/
- Data licence: Crown copyright, CC BY 4.0
- Declared outbound hosts: www.doc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The static page has Dawn chorus and Bird species sections, ending at
More bird songs and calls. Parse all paragraphs before filtering. Require
distinct DOC MP3 paths, intact sections and one duration and note per
recording. The page has no stated update cadence or recording dates.
The skill omits latest_data and cannot check age or verify playback.

The HTML fixture contains selected paragraphs from the source above,
trimmed and reformatted. Credit Department of Conservation (NZ) under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Run scripts/test_contract.py offline and scripts/smoke_test.py for a live
check. JSON errors use error_envelope. Exit 2 indicates invalid input or
no matching title, 4 blocked or rate limited, 5 unavailable, 6 changed data.
