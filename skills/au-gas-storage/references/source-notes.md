# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/GBB/GasBBActualFlowStorageLast31.CSV
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the single CSV from NEMWeb Current / GBB with no paging. Filter
locally to STOR. Check facility IDs, names and states against the six
published storage sites verified on 23 December 2026. A roster change
requires review. Reject malformed rows, repeated site-days, future updates
and missing requested stocks. Return a partial flag for missing sites
or values on the selected day. Total counts sites with rows for that day
before filtering, returned counts matches, latest_data is the newest STOR
gas day anywhere in the file. The rolling file can have fewer than 31 days.

The [report guide, section 4.1](https://www.aemo.com.au/-/media/files/stakeholder_consultation/consultations/gas_consultations/2024/amendments-to-gbb-procedures-for-renewable-gas/decision/guide-to-gas-bulletin-board-reports-v23.pdf)
describes updates within 30 minutes of new submissions. LastUpdated is the
participant submission time. The
[submission guide, section 4.3](https://www.aemo.com.au/-/media/files/gas/natural_gas_services_bulletin_board/site-content/gbb-documents/guides-and-procedures/bb-data-submission-guide.pdf)
specifies next-day reporting and excludes cushion gas from held quantities.
The CLI allows a two-day lag before 14:00 AEST, then requires yesterday.
Check back for revisions when coverage is partial. Blocked requests and
unavailable feeds return error envelopes via scripts/provenance.py.
