# Source notes

- Primary owner: Australian Securities and Investments Commission
- Primary source: https://data.gov.au/data/dataset/asic-afs-licensee
- Data licence: Creative Commons Attribution 3.0 Australia
- Declared outbound hosts: data.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

ASIC schedules weekly updates on Thursdays. The package CSV description
supplies `latest_data`, the as-at minute with no specified zone. Reject an
extract older than ten calendar days or over one day ahead of UTC. Retrieval
is UTC. Verify the advertised byte count before parsing the whole UTF-8 CSV,
including records outside the selection. The download limit is 16 MB.

Use the CSV because the DataStore types the organisation identifier as
numeric. A source zero or blank identifier becomes null. Preserve digit
strings. The [data dictionary](https://data.gov.au/data/dataset/ab7eddce-84df-4098-bc8f-500d0d9776d1/resource/2e831e8d-f9d7-4de2-9482-0597f4f6abf9/download/australian-financial-services-licensee-help-file.pdf)
describes two condition formats. Return the complete text from either format
without interpreting its delimiters. The fixture contains two ASIC corporate
rows illustrating both formats.
