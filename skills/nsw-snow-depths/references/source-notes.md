# Source notes

- Primary owner: Snowy Hydro Limited
- Primary source: https://www.snowyhydro.com.au/generation/live-data/snow-depths/
- Data licence: Copyright Snowy Hydro Limited, personal use only
- Declared outbound hosts: www.snowyhydro.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The chart's annual JSON endpoint is
https://www.snowyhydro.com.au/wp-content/themes/snowyhydro/inc/getData.php.
Set both yearA and yearB to the same calendar year for one response.
The public chart labels snow depths in cm and cautions that readings
are taken as operationally required. Its year list begins in 1954.

Use only the snow part of each day's level entry. It can hold one object,
an array, or be absent on days with only lake readings. No published total
is available to detect silently omitted dates. Require source dates and
timestamp dates to match. The observed quality code G sometimes has trailing
spaces. Leave its meaning uninterpreted and reject unfamiliar codes.

The fixture uses the trimmed single and multiple record structures with
synthetic dates and values to avoid bundling restricted observations.
See the personal-use restrictions in SKILL.md.
