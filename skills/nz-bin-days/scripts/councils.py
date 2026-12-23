"""Council sources for nz-bin-days. Data only: every entry was checked live on 2026-12-22."""
from __future__ import annotations

from typing import Any

LINZ_LAYER = "https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/LINZ_NZ_Addresses/FeatureServer/0"
# Property boundaries with the council's own address text, published by Hastings for both councils.
HAWKES_BAY_PROPERTIES = "https://services1.arcgis.com/8L3DQUzjrkgEmDpQ/arcgis/rest/services/HDC_NCC_AddressesLegal/FeatureServer/1"

WEEK_NOTE = (
    "The council gives a week number but not which calendar weeks it covers, "
    "so this skill cannot say whether that bin goes out this week."
)
WAIRARAPA = "https://services.arcgis.com/A7cbKwgfOOpgi0u0/arcgis/rest/services/Shared_RubbishRecyclingCollection_Base/FeatureServer/0"
SOUTHLAND = "https://services3.arcgis.com/v5RzLI7nHYeFImL4/arcgis/rest/services/SouthlandRefuseCollectionDays/FeatureServer/0"
SOUTHLAND_LICENCE = "CC BY 4.0 (stated on the layer; attribute the three Southland councils)"

# kind: area (point in polygon), road (nearby road lines, matched by name) or an address service.
# details: council field -> plain label, returned as the council wrote it.
# week_group: the field holding a week number when the layer names neither the weeks nor the bins. No date can be worked out from one.
# notice: (page, start regex, end regex) for the council's own holiday text.
COUNCILS: dict[str, dict[str, Any]] = {
    "Hamilton City": {
        "kind": "hamilton",
        "url": "https://api2.hcc.govt.nz/FightTheLandFill/get_Collection_Dates",
        "page": "https://hamilton.govt.nz/fight-the-landfill/",
        "notice": ("https://hamilton.govt.nz/fight-the-landfill/", r"Rubbish and recycling collection changes over", r"What day do I put my bins out"),
        "notes": ["The council's service names only the red and yellow bins. It does not mention the food scraps bin or glass crate."],
    },
    "Waikato District": {
        "kind": "waikato",
        "url": "https://www.waikatodistrict.govt.nz/widgetApi/RubbishAndRecyclingCollections/search",
        "page": "https://www.waikatodistrict.govt.nz/services-facilities/rubbish-and-recycling",
        "notice": ("https://www.waikatodistrict.govt.nz/contact-us/holiday-hours-and-deadlines", r"There will be some changes to your weekly collection", r"Transfer stations"),
        "notes": ["This service gives ordinary weekly dates. On 22 December 2026 it still listed 25 December for Raglan, which the council's notice moved to 24 December."],
    },
    "Western Bay of Plenty District": {
        "kind": "wbop",
        "url": "https://kerbsidecollective.co.nz/wp-json/wbop/v1/addressInfo2",
        "search": "https://kerbsidecollective.co.nz/wp-json/wbop/v1/addressSearch2",
        "page": "https://kerbsidecollective.co.nz/",
        "notice": ("https://www.westernbay.govt.nz/council/summer-information", r"Kerbside Rubbish and Recycling Collections", r"Recycling and Greenwaste Centres"),
    },
    "Rotorua District": {
        "kind": "area",
        "url": "https://gis.rdc.govt.nz/server/rest/services/Core/RdcServices/MapServer/160",
        "day": "Day",
        "details": {"Name": "area", "Type": "collection type", "zone": "zone", "WEEKNO": "week"},
        "dated_text": ["RubbishCollection1", "RubbishCollection2", "RubbishCollection3", "RubbishCollection4"],
        "page": "https://www.rotorualakescouncil.nz/property-building-bins/rubbish-and-recycling/bins",
        "notice": ("https://www.rotorualakescouncil.nz/property-building-bins/rubbish-and-recycling/bins", r"Christmas collection info", r"Council services and facilities summer information"),
        "notes": ["On 22 December 2026 the council's map moved every New Year week collection a day later, but the council's own page said New Year collections do not change. Follow the council page."],
    },
    "Palmerston North City": {
        "kind": "area",
        "url": "https://services.arcgis.com/Fv0Tvc98QEDvQyjL/arcgis/rest/services/REFUSE_CollectionAreas/FeatureServer/0",
        "days": {"BAG_DAY": "Rubbish bag", "RECYCLE_DAY": "Recycling bin or glass crate"},
        "details": {"DESCRIPTION": "route"},
        "this_week": {"date": "CollectionDate", "text": "CollDescr"},
        "standing_text": "route",
        "page": "https://www.pncc.govt.nz/",
        "licence": "CC BY 4.0, subject to the council's terms (stated on the layer)",
    },
    "Thames-Coromandel District": {
        "kind": "area",
        "url": "https://services5.arcgis.com/MYtLmLEStmKgdmln/arcgis/rest/services/TCDC_Solidwaste/FeatureServer/2",
        "day": "COLLECTION_DAY",
        "details": {
            "AREA_NAME": "area", "COLLECTION_WEEK1_TYPE": "week 1", "COLLECTION_WEEK2_TYPE": "week 2",
            "SUMMER_COLLECTION": "extra summer collection (Y/N)", "SUMMER_COLLECTION_NAME": "summer area",
            "SUMMER_COLLECTION_DAY1": "summer day 1", "SUMMER_COLLECTION_DAY1_TYPE": "summer day 1 type",
            "SUMMER_COLLECTION_DAY2": "summer day 2", "SUMMER_COLLECTION_DAY2_TYPE": "summer day 2 type",
            "SUMMER_COLLECTION_DAY3": "summer day 3", "SUMMER_COLLECTION_DAY3_TYPE": "summer day 3 type",
        },
        "page": "https://www.tcdc.govt.nz/",
        "licence": "Council disclaimer only; no reuse licence stated",
        "notes": [WEEK_NOTE, "The layer does not give the dates when the summer collections start and finish."],
    },
    "Dunedin City": {
        "kind": "area",
        "url": "https://apps.dunedin.govt.nz/arcgis/rest/services/Public/Refuse_Collection_Property/MapServer/1",
        "day": "collectionDay",
        "council_address": "fmtaddress",
        "week_group": "pickWeek",
        "details": {"pickWeek": "collection week code", "CurrentWeek": "current week code"},
        "page": "https://www.dunedin.govt.nz/do-it-online/search/collection-days",
        "notes": ["The council does not explain its week codes in this layer, so they are returned as published. " + WEEK_NOTE],
    },
    "Selwyn District": {
        "kind": "area",
        "url": "https://gis.selwyn.govt.nz/arcgis/rest/services/SDC_Public/Refuse_address/MapServer/0",
        "day": "COLLECTION_DAY",
        "what": "ChargeType",
        "council_address": "Address_full",
        "details": {"COLLECTION_FREQUENCY": "frequency", "COLLECTION_SCHEDULE": "week"},
        "page": "https://www.selwyn.govt.nz/",
        "notes": ["Collection names are the council's rates charge types. " + WEEK_NOTE],
    },
    "Napier City": {
        "kind": "hawkes_bay",
        "code": "ncc",
        "url": "https://data.napier.govt.nz/regional/ncc/widgets/collectiondays/do_collectiondays.php",
        "page": "https://www.napier.govt.nz/services/rubbish-and-recycling",
        "notice": ("https://www.napier.govt.nz/services/rubbish-and-recycling", r"Holiday kerbside collection changes", r"Redclyffe Transfer Station holiday hours"),
    },
    "Hastings District": {
        "kind": "hawkes_bay",
        "code": "hdc",
        "url": "https://data.napier.govt.nz/regional/hdc/widgets/collectiondays/do_collectiondays.php",
        "page": "https://www.hastingsdc.govt.nz/services/rubbish-and-recycling/collection-days/",
        "notice": ("https://www.hastingsdc.govt.nz/services/rubbish-and-recycling/collection-days/", r"Holiday kerbside collection changes", r"When do I put my rubbish"),
    },
    "Masterton District": {
        "kind": "area", "url": WAIRARAPA, "days": {"Rubbish": "Rubbish"},
        "details": {"WheelieBin": "wheelie bin week", "GlassCrate": "glass crate week"},
        "page": "https://www.mstn.govt.nz/roads-water-and-rubbish/rubbish-recycling-and-waste",
        "notes": [WEEK_NOTE],
    },
    "Carterton District": {
        "kind": "area", "url": WAIRARAPA, "days": {"Rubbish": "Rubbish"},
        "details": {"WheelieBin": "wheelie bin week", "GlassCrate": "glass crate week"},
        "page": "https://cdc.govt.nz/recycling/",
        "notes": [WEEK_NOTE],
    },
    "South Wairarapa District": {
        "kind": "area", "url": WAIRARAPA, "days": {"Rubbish": "Rubbish"},
        "details": {"WheelieBin": "wheelie bin week", "GlassCrate": "glass crate week"},
        "page": "https://swdc.govt.nz/services/rubbish-and-recycling/",
        "notice": ("https://swdc.govt.nz/services/rubbish-and-recycling/", r"Holiday collections between", r"Rubbish and recycling collections"),
        "notes": [WEEK_NOTE],
    },
    "Invercargill City": {
        "kind": "area", "url": SOUTHLAND, "day": "Day", "week_group": "Week",
        "details": {"Council": "council", "Week": "week"},
        "page": "https://www.icc.govt.nz/services/rubbish-recycling/bin-collections",
        "notice": ("https://www.icc.govt.nz/contact-us/christmas-new-years-hours", r"Rubbish and Recycling There will be", r"Visit wastenet|Invercargill Transfer Station"),
        "licence": SOUTHLAND_LICENCE, "notes": [WEEK_NOTE],
    },
    "Southland District": {
        "kind": "area", "url": SOUTHLAND, "day": "Day", "week_group": "Week",
        "details": {"Council": "council", "Week": "week"},
        "page": "https://www.southlanddc.govt.nz/home-and-property/waste-and-recycling/wheelie-bin/",
        "licence": SOUTHLAND_LICENCE, "notes": [WEEK_NOTE],
    },
    "Gore District": {
        "kind": "area", "url": SOUTHLAND, "day": "Day", "week_group": "Week",
        "details": {"Council": "council", "Week": "week"},
        "page": "https://www.goredc.govt.nz/services/waste-minimisation-collection/rubbish-collection-transfer-station",
        "licence": SOUTHLAND_LICENCE, "notes": [WEEK_NOTE],
    },
    "Waimakariri District": {
        "kind": "area",
        "url": "https://gisservices.waimakariri.govt.nz/arcgis/rest/services/KerbsideCollection/KerbsideCollection/MapServer/2",
        "day": "CollectionDay",
        "week_group": "CollectionWeek",
        "details": {"LOCATION": "area", "AreaType": "area type", "CollectionWeek": "week"},
        "page": "https://www.waimakariri.govt.nz/services/rubbish,-recycling-and-organics/kerbside-collections",
        "notice": ("https://www.waimakariri.govt.nz/services/rubbish,-recycling-and-organics/kerbside-collections", r"Public Holidays Kerbside collections will move", r"Please make sure your bin is out"),
        "notes": [WEEK_NOTE],
    },
    "Manawatu District": {
        "kind": "road",
        "url": "https://services9.arcgis.com/CzWZ8m5FuciqBibe/arcgis/rest/services/Refuse_Recycling_Collection_Day/FeatureServer/0",
        "day": "Refuse_Day",
        "week_group": "Refuse_Day",
        "road": "Road_Label",
        "details": {"Locality": "area"},
        "page": "https://www.mdc.govt.nz/",
        "notes": ["Codes such as U-Wednesday-2 are the council's own; the number is its week group. " + WEEK_NOTE],
    },
    "Taupo District": {
        "kind": "area",
        "url": "https://services7.arcgis.com/S7DHOirgbYgdtrbR/arcgis/rest/services/Refuse_Collection/FeatureServer/0",
        "day": "Collection_Day",
        "details": {"Location": "area"},
        "page": "https://www.taupodc.govt.nz/property-and-rates/rubbish-and-recycling/kerbside-refuse-and-recycling-collection",
        "notice": ("https://www.taupodc.govt.nz/property-and-rates/rubbish-and-recycling/kerbside-refuse-and-recycling-collection", r"Changes to kerbside collections over the holiday", r"(?:Recycling|Rubbish)[^.]{0,60}over the festive season|Remember it.s a super busy time"),
        "licence": "CC BY 4.0 (stated on the layer)",
    },
    "Whangarei District": {
        "kind": "area",
        "url": "https://services1.arcgis.com/RfTgcgHraFPg7Fq4/arcgis/rest/services/RubbishCollectionAreasDay/FeatureServer/0",
        "day": "Day",
        "details": {},
        "page": "https://www.wdc.govt.nz/",
        "licence": "Council disclaimer only; no reuse licence stated",
    },
    "Kaipara District": {
        "kind": "area",
        "url": "https://services9.arcgis.com/DUYVFPAJ5YcaFDs0/arcgis/rest/services/Kaipara_District_Refuse_Collection_Areas_DRAFT/FeatureServer/0",
        "day": "Refuse_Day",
        "details": {},
        "page": "https://www.kaipara.govt.nz/services/rubbish-recycling",
        "licence": "Council disclaimer only; no reuse licence stated",
        "notes": ["The council's layer address contains the word DRAFT."],
    },
    "Lower Hutt City": {
        "kind": "area",
        "url": "https://services1.arcgis.com/DlsnLEhGfXazS5Er/arcgis/rest/services/Rubbish_and_recycling_collection_days/FeatureServer/0",
        "day": "Collection_Day",
        "week_group": "Day_Zone",
        "details": {"Day_Zone": "zone"},
        "page": "https://www.huttcity.govt.nz/",
        "notes": ["The zone sets the recycling week. " + WEEK_NOTE],
    },
    "Queenstown-Lakes District": {
        "kind": "area",
        "url": "https://services1.arcgis.com/9YyqaQtDdDR8tupG/arcgis/rest/services/Kerbside_Collection_days/FeatureServer/27",
        "day": "collection_day",
        "details": {"in_scheme": "in kerbside scheme"},
        "page": "https://www.qldc.govt.nz/services/rubbish-recycling",
        "licence": "Council copyright; reasonable use permitted (see the layer's terms)",
    },
    "Tararua District": {
        "kind": "area",
        "url": "https://services-ap1.arcgis.com/ry1jWJjaLhqVCFK6/arcgis/rest/services/TDC_Rubbish_Days/FeatureServer/0",
        "day": "Day",
        "details": {"Town": "area"},
        "page": "https://www.tararuadc.govt.nz/",
        "licence": "CC BY (stated on the layer)",
    },
    "Gisborne District": {
        "kind": "road",
        "url": "https://services7.arcgis.com/8G10QCd84QpdcTJ9/arcgis/rest/services/refuse_recycling/FeatureServer/1",
        "day": "TRASH_DAY",
        "road": "ROADNAME",
        "details": {"CollectionArea": "area"},
        "source_note": "Notes",
        "page": "https://www.gdc.govt.nz/",
        "licence": "CC BY 4.0 (stated on the layer)",
    },
    "Clutha District": {
        "kind": "area",
        "url": "https://gis.cluthadc.govt.nz/arcgis/rest/services/RefuseRecycling/MapServer/1",
        "day": "COLLECTION_DAY",
        "details": {"LOCATION": "area"},
        "page": "https://www.cluthadc.govt.nz/property-rates-and-building/rubbish-recycling-and-waste-minimisation",
        "notes": ["Only the council's urban collection areas are checked. Rural routes are not. The council's map server often refuses connections from outside New Zealand."],
    },
}

OTHER_SKILLS = {
    "Auckland": "auckland-bin-schedule",
    "Wellington City": "wellington-bin-schedule",
    "Christchurch City": "christchurch-bin-schedule",
}
