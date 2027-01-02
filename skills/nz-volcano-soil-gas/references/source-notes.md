# Source notes

- Primary owner: GeoNet, run by Earth Sciences New Zealand
- Primary source: https://github.com/GeoNet/data/tree/main/soil-gas
- Data licence: [CC BY 3.0 New Zealand](https://www.geonet.org.nz/policy). GeoNet's README asks for
  DOI 10.21420/PSP7-KW60. The soil gas dataset also has its own, 10.21420/yesa-wb42
- Declared outbound hosts: raw.githubusercontent.com (data), github.com (links only)
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## The survey list

`surveys` reads [surveys.json](surveys.json), a copy of the folder's 55 file names taken from the repository on
2026-12-30. It makes no request. The folder has no index file on the raw host, so new surveys do not show up until
someone adds their names to `surveys.json`. `survey NAME` always reads the live file and also accepts a newer name.

## Reading a survey

- The [README](https://github.com/GeoNet/data/blob/main/soil-gas/README.md) defines the fields. File names hold the
  place and the local date, or first and last dates.
- CO2, CH4 and H2S are fluxes in g/m2/day. Ground temperature is in degrees C at about 10 cm depth.
- Coordinates are NZTM2000 metres (EPSG:2193) and are not converted. Raoul Island lies outside the usual NZTM area.
- An empty cell means not measured and is returned as null. A zero means a measurement found no gas. A column that is
  missing from the file is missing from the records.
- Small negative CO2 values are real. They come from surveys on lakes, where water can take up the gas.
- Two temperatures are words ("too hard", "NA"). They become null with a remark. Three surveys have temperatures over
  150 degrees C, one of them 2,839. They are passed on with a remark that they look wrong.
- All 55 files were read without a skipped row.
- Whakaari/White Island surveys used fixed points, so GeoNet keeps them in its Tilde service instead.
