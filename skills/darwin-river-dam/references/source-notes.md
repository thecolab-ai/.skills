# Source notes

- Primary owner: Power and Water Corporation
- Primary source: https://www.powerwater.com.au/about/what-we-do/water-supply/darwin-water-supply/darwin-river-dam
- Data licence: Private use only. See https://www.powerwater.com.au/disclaimer
- Declared outbound hosts: www.powerwater.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public HTML supplies PWCDamLevels as JSON. The page renders the first
Levels value as a percentage and plots both Levels and previousLevels by
date. Check for the percentage label and the three recent entries, then read
the full history by date regardless of row order. The widget's year comparison uses
fixed row offsets. Gaps and duplicate dates can shift those offsets, so
always look up a date directly. Neither an uninterrupted daily series nor
a publication schedule is guaranteed. The two-day freshness warning
is a skill safeguard based on the observed daily entries.

Identify malformed readings by series, position and date when available.
Retain equal duplicates and distinguish conflicting ones. The chart has
values above 100. It supplies no precise observation time. No inference is
made from averages or maintenance notices. Because the publisher restricts
reuse, the offline page uses representative markup with invented readings.

Power and Water’s robots.txt excludes administration, design and development paths and permits the dam page.
