# Bruny Island fares

- Primary source: https://www.islandconnections.com.au/bruny-island/ferry-information/bruny-island-ferry-fares/
- Authentication: none
- Last verified: 2026-12-23

Read all three HTML tables in one request. Validate the first column
and period headings, row counts, printed dollars and condition markers.
The operator prints a literal escaped line break on concession labels.
Replace it with a space. Preserve all length and width qualifiers.
Require the September 2026 to April 2027 fare periods. Recheck the
tables if their seasons change.

Trimmed table markup uses substitute prices and example vehicles.
Run scripts/test_contract.py offline and scripts/smoke_test.py for one
live visitor fare request with Python 3.

The operator’s robots.txt signals search=yes, ai-train=no and use=reference and excludes Applebot-Extended, Bytespider, CCBot, ClaudeBot, Google-Extended, GPTBot, anthropic-ai and Claude-Web.
