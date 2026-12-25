# ACT building and pest public registers

- Primary source: https://www.data.act.gov.au/d/m74i-tmcb
- Inspector directory: https://www.data.act.gov.au/d/6a8v-5m2k
- Authentication: none
- Last verified: 2026-12-23

Access Canberra links both registers from [Choosing a tradesperson](https://www.accesscanberra.act.gov.au/consumer-rights/choosing-a-tradesperson). Each lookup reads one dataset. The inspection metadata indicates monthly updates. The directory has no stated interval. Both warn when the last portal update is over 45 days old, allowing for a monthly cycle and publication delay. This time is distinct from individual inspection dates.

Compare the inspection index grouped by raw suburb with view row counts before requesting the exact matching labels. Some labels have leading or trailing spaces. Other misspellings remain distinct. The portal also has blank rows. Return all matching records in one response, including repeated addresses and numbers with distinct portal row IDs. Fail on count disagreement, missing required values, more than 1,000 suburb groups or more than 5,000 source records for the selected suburb or directory. The fixture retains source fields and date formats with synthetic identifying details.

The ACT data portal’s robots.txt asks for one second between requests.
