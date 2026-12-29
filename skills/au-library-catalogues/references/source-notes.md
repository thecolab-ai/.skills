# Source notes

- Primary owner: Monash Public Library Service and Campbelltown Library
- Primary source: https://monlib.spydus.com/cgi-bin/spydus.exe/MSGTRNGEN/OPAC/HOME
- Data licence: © 2024 Civica Pty Ltd. All rights reserved.
- Declared outbound hosts: monlib.spydus.com, campbelltown.spydus.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Use the public full catalogue keyword GET search on the selected Spydus
host. Keep only the list view. The page also renders a grid with duplicate
titles. Check the echoed search, library, displayed range, match count
and each position. Keep the optional Reserved count separate from
Available and Copies. The stable link is the original search URL. Results
can change between calls. No cookies or saved search identifiers are used.

The fixture uses synthetic titles and counts in a reduced listing structure.
Confirmed catalogue misses exit 0. Invalid input exits 2. A block yields exit 4, network
failure 5 and unexpected or incomplete markup 6.

Monash robots.txt bars named crawlers including GPTBot and ClaudeBot and signals search=yes, ai-train=no and use=reference.
