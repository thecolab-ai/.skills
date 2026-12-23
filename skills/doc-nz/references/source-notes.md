# Source notes

- Primary owner: Department of Conservation
- Primary source: https://www.doc.govt.nz/
- Declared outbound hosts: bookings.doc.govt.nz,doc.govt.nz,prod-nz-rdr.recreation-management.tylerapp.com,services1.arcgis.com,www.doc.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-22

The skill is read-only unless its SKILL.md metadata explicitly declares mutations. Live results must retain source and retrieval-time context. A blocked, unavailable, or changed source is an explicit failure state, never an empty successful dataset.

## Map layers

- Root: `https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/` (DOC's own ArcGIS account, `DOC_admin`)
- `DOC_Huts_Open_Data`, `DOC_Campsites_Open_Data`, `DOC_Tracks_Open_Data`: refreshed weekly, says DOC
- `Pesticides_HaveBeenLaid_HFV`, `Pesticides_WillBeLaid_HFV`, `Pesticides_ProposedApplication_HFV`: refreshed daily, says DOC
- `DOC_Recreational_Hunting_Areas`
- Licence stated on each layer's item page: CC BY 4.0, attribute the Department of Conservation in writing. Do not use DOC's emblem.
- Attributes come as `CharNameN`/`CharValueN` pairs whose meaning differs by layer. The code pairs them by name.
- `CautionPeriod` has no stated unit. DOC's notes give periods in months, so output says "months" and explains that.
- `LeadAgency` is free text and has named a private person. The CLI shows it only when it looks like an organisation.
- Distances are straight-line and use outlines simplified to about 10 m.
