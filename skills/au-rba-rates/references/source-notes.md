# RBA CSV layout

- Authentication: none
- Last verified: 2026-12-23

- [F1](https://www.rba.gov.au/statistics/tables/csv/f1-data.csv) carries
  FIRMMCRTD (target) and FIRMMCRID (overnight). FIRMMCCRT is a change in
  percentage points. FIRMMCTRI is an index and may be the only observation on
  the publication date. Rows can end early after the last populated column.
- [F11.1](https://www.rba.gov.au/statistics/tables/csv/f11.1-data.csv) is daily.
  Check the selected series ID against its title, currency unit, source and
  frequency before using a value. The separate F11 file is monthly. The daily
  table can change coverage as trade weights change. USD and SDR credit
  external sources and are excluded.
- Both files have metadata above the Series ID row. Publication dates belong to
  individual columns, including inactive series. Check only selected columns.
  Observation dates appear down the left in day, abbreviated month, year order.
  A partial file ending before the selected publication date fails validation.
