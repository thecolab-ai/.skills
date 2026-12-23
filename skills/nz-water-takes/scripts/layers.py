#!/usr/bin/env python3
"""Council map layers, the only fields read from them, and the only words passed on.

Holder names sit in ordinary-looking fields such as "Purpose", "Location" and
"AuthorisationName". So this works from what is allowed, in three steps:
1. Only the fields listed here are requested.
2. Numbers and dates are converted, so text in them is lost.
3. Text is passed on only if it is on a reviewed list below. Anything else is
   left out and counted. Names of zones and aquifers come from planning layers
   that hold no consents.
"""
from __future__ import annotations

import re

WAIKATO = "https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services"
BOP = "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services"
NORTHLAND = "https://services2.arcgis.com/J8errK5dyxu7Xjf7/arcgis/rest/services"
CANTERBURY = "https://gis.ecan.govt.nz/arcgis/rest/services/Public"

# Stats NZ's regional council boundaries, used only to say which council a place belongs to.
REGIONS = "https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/Regional_Council_2025/FeatureServer/0"
REGION_CODES = {"northland": "01", "waikato": "03", "bay-of-plenty": "04", "canterbury": "13"}

COUNCILS = {
    "waikato": {
        "publisher": "Waikato Regional Council", "box": (-39.4, 174.4, -36.2, 176.8),
        "licence": "CC BY 4.0",
        "takes": "surface water and groundwater takes", "allocation": "groundwater, for the aquifers in the regional plan table; no river allocation",
    },
    "bay-of-plenty": {
        "publisher": "Bay of Plenty Regional Council", "box": (-39.1, 175.7, -37.0, 178.3),
        "licence": "CC BY-ND 4.0: do not distribute changed or derived versions",
        "takes": "takes counted against surface water only; most groundwater takes are not in this layer", "allocation": "groundwater units; no river allocation",
    },
    "canterbury": {
        "publisher": "Environment Canterbury", "box": (-45.1, 169.4, -41.8, 174.3),
        "licence": "CC BY 3.0 NZ on the council's open-data listing; the council's website terms allow non-commercial use only",
        "takes": "surface water and groundwater takes", "allocation": "zone names only; limits are in the regional plan, not in the map layer",
    },
    "northland": {
        "publisher": "Northland Regional Council", "box": (-36.6, 172.5, -34.3, 175.1),
        "licence": "No reuse licence is stated on the map layers",
        "takes": "surface water, groundwater, dam and geothermal takes, without expiry dates", "allocation": "indicative river and groundwater figures from the council's 2026 run",
    },
}

WATER_USES = {
    "Agriculture", "Aquaculture (fresh and saline)", "Domestic & Municipal Water Supply", "Ecological", "Flood control",
    "Horticulture/market gardening", "Industry (Construction/roading)", "Industry (Electricity generation)", "Industry (Food processing)",
    "Industry (Others)", "Industry (Quarry/mining)", "Industry (Timber/paper)", "Recreation", "Rehabilitation",
    "Bottling", "Construction", "Cooling", "Dewatering/water level control", "Drilling and testing (geothermal)",
    "Drilling and testing (non-geothermal)", "Drinking water supply - Domestic, rural or urban", "Drinking water supply - Emergency supply",
    "Drinking water supply - Hotel/Motel/Camp", "Drinking water supply - Industry", "Dust suppression", "Factory/industry processing",
    "Firefighting", "Fish farming", "Fish pass", "Frost protection", "Geothermal", "Heating (geothermal)", "Hydro turbine operation",
    "Investigations/research", "Irrigation", "Maintenance", "Pit/lake filling", "Pools/bathing (geothermal)", "Pools/bathing (non-geothermal)",
    "Power generation - Geothermal", "Power generation - Hydro", "Power generation - Thermal", "Recreation (geothermal)",
    "Recreation (non-geothermal)", "Shed wash", "Stock water", "Stock water and shed wash", "Transporting/loading slurry", "Washing",
    # Northland
    "Drinking - Commercial", "Drinking - Private Domestic Water Supply", "Drinking - Public Water Supply", "Drinking - School",
    "Electricity - Geothermal", "Electricity - Hydroelectricity", "Industrial - Cement/concrete manufacture", "Industrial - Dairy industry",
    "Industrial - Meat industry", "Industrial - Mining", "Industrial - Oil refinery", "Industrial - Other", "Industrial - Quarrying",
    "Industrial - Timber processing", "Irrigation - Arable/Crop", "Irrigation - Floriculture", "Irrigation - Frost Protection",
    "Irrigation - Horticulture", "Irrigation - Nursery", "Irrigation - Pasture", "Irrigation - Recreational/Sports",
    "Irrigation - Vegetables/Market Garden", "Other - Dewatering", "Stock - Dairy", "Stock - Dairy Shed", "Stock - Mixture of Stock", "Stock - Other",
    # Canterbury
    "Amenity", "Cropping", "Golf Course", "Hydroponics", "Industrial", "Lifestyle", "Market Garden", "Nursery", "Orchard - Fruit",
    "Orchard - Nut", "Pasture", "Ready Lawn", "Sports Field", "Vineyard",
}
IRRIGATION_METHODS = {"Border (Strip/Dyke)", "Flood", "Spray", "Spray - Gun", "Trickle"}
TAKE_TYPES = {
    "Ground water take": "groundwater", "Surface water take": "surface water",
    "Ground Water Take": "groundwater", "Surface Water Take": "surface water",
    "Dam Water Take": "dam", "Geothermal Fluid Take": "geothermal",
    "Take Groundwater": "groundwater", "Take Surface Water": "surface water",
}
STATUSES = {"Current", "Not yet commenced", "Expired s124", "Issued - Active", "Issued - s124 Continuance"}
BOP_WATER_BODIES = set("""
Aongatete River
Awaiti Canal
Hamurana Stream
Haumea Stream
Hawai River
Hikurangi Stream
Horomanga River
Kaiate Stream
Kaitemako Stream
Kaituna River
Kaituna Stream
Kereu River
Kopurererua Stream
Mangakotukutuku Stream
Mangamutu Stream
Mangaone Stream
Mangatoetoe Stream
Mangawai Stream
Mangawiki Stream
Mangorewa River
Maraetai Stream
Mimiha Stream
Ngongotaha Stream
Nukuhou River
Oeuteheuheu Stream
Ohineangaanga Stream
Omahuru Stream
Omanawa River
Omeheu canal
Opato Stream
Orini Stream
Otara River
Pakaranui Stream
Pakipaki Stream
Pokairoa Stream
Pokopoko Stream
Pongakawa Stream
Puanene Stream
Puremutahuri Stream
Rangitaiki River
Raparapahoe Stream
Raukokore River
Rerepa Stream
Ruareouae Stream
Ruruanga Stream
Tahawai Stream
Tarawera River
Tautau Stream
Te Mania Stream
Te Rereatukahia Stream
Te Rereauira Stream
Tirohanga Stream
Torere River
Tuapiro Creek
Tuapo Stream
Unnamed
Uretara Stream
Waiare Stream
Waiari Stream
Waiau River
Waiaua River
Waiiti Stream
Waingaehe Stream
Waingaue Stream
Waioeka River
Waioho Stream
Waioira Stream
Waiorahi Stream
Waipa Stream
Waipapa River
Wairere Stream
Wairoa River
Waitahanui Stream
Waitao Stream
Waitekohe Stream
Waiwherowhero Stream
Whakatane River
Whanarua Stream
Wharere Stream
Whataroa Stream
Whirinaki River
""".strip().splitlines())
BOP_AREAS = {
    "East Coast", "Kaituna, Maketu and Pongakawa", "Ohiwa Harbour and Waiotahi", "Rangitaiki", "Rotorua Lakes", "Tarawera",
    "Tauranga Harbour", "Waioeka and Otara", "Whakatane and Tauranga",
}

# rate and volume entries: (field, published unit, factor to the common unit)
RATE_L_S = "l/s"
TAKES = {
    "waikato": [{
        "url": f"{WAIKATO}/WDP_ALLOC_IRIS_WATER_TAKE_SEASONAL/FeatureServer/0", "max_age_days": 14,
        "where": "OBJECTTYPE='Authorisation'", "left_out": "OBJECTTYPE<>'Authorisation'",
        "id": "IRISID", "id_pattern": re.compile(r"AUTH\d+[\dA-Z]*(\.\d+[A-Z]?)*"),
        "type": "ACTIVITYSUBTYPE", "status": "CURRENTSTATUS", "uses": ("WATERUSEPRIMARY", "WATERUSESECONDARY"),
        "area_ha": "PROPOSEDTOTALAREAIRRIGATED", "commenced": "COMMENCEMENTDATE", "expires": "EXPIRYDATE",
        "rate": ("MAXRATEDERIVEDNET", "m3/s", 1000.0), "rate_label": "largest net rate",
        "volumes": (("daily", "MAXDAILYDERIVEDNET", "m3/day", 1.0), ("annual", "MAXANNUALDERIVEDNET", "m3/year", 1.0)),
        "unit_basis": "The layer states no units. Rate, daily and annual figures agree with each other as m3/s, m3/day and m3/year.",
        "note": "Net figures. Many takes are smaller or zero in some months.",
    }],
    "bay-of-plenty": [{
        "url": f"{BOP}/ConsentPointAccela_SurfaceWaterAllocation/FeatureServer/0", "max_age_days": 14,
        "where": "Status IN ('Current','Expired s124')", "left_out": "Status NOT IN ('Current','Expired s124')",
        "id": "ConsentID", "id_pattern": re.compile(r"(RM)?[\d.-]+-WT(\.\d+)?\+?"),
        "type": "ConsentType", "status": "Status", "uses": (), "water_body": "SurfaceWaterBody", "area_name": "WaterManagementArea",
        "area_ha": "IrrigationAreaHA", "commenced": "GrantedDate", "expires": "ExpiryDate",
        "flags": {"HorticulturalIrrigationUse": "horticultural irrigation", "PastureIrrigationUse": "pasture irrigation", "FrostProtectionUse": "frost protection",
                  "Commercial_IndustrialUse": "commercial or industrial", "Community_DomesticUse": "community or domestic", "MunicipalUse": "municipal", "OtherUse": "other"},
        "rate": ("MaxAbstractionRate", "l/s", 1.0), "rate_label": "maximum abstraction rate",
        "volumes": (("annual", "MaxTotalWater_M3perY", "m3/year", 1.0),),
        "unit_basis": "The volume field states its unit. The rate field does not, but it equals the layer's litres-per-second fields.",
        "note": "Limits can be shared between consents, so do not add them up.",
    }],
    "canterbury": [{
        "url": f"{CANTERBURY}/Resource_Consents_Active/MapServer/{number}", "max_age_days": None,
        "where": "ConsentStatus IN ('Issued - Active','Issued - s124 Continuance')",
        "left_out": "ConsentStatus NOT IN ('Issued - Active','Issued - s124 Continuance')",
        "id": "ConsentNo", "id_pattern": re.compile(r"CRC\d+[A-Z]?(\.\d+)?"),
        "type": "ActivityText", "status": "ConsentStatus", "uses": ("IrrigationOf",), "method": method,
        "area_ha": "IrrigationArea", "commenced": "fmDate", "expires": "Expires",
        "rate": ("MaxRate", "l/s", 1.0), "rate_label": "maximum rate",
        "volumes": (("per_period", "MaxVolume", "m3", None),) + annual, "period_days": period,
        "unit_basis": "The layer states no units. The largest takes match as l/s and m3 per period (560,000 l/s for one day is 48,384,000 m3).",
        "note": "",
    } for number, method, period, annual in (
        (14, "IrrigationType", "consecDays", ()),
        (4, "IrrigationTypeText", "ReturnPeriodDays", (("annual", "ConsentedAnnualVolume", "m3/year", 1.0),)),
    )],
    "northland": [{
        "url": f"{NORTHLAND}/WAT_Indicative_Surface_Water_Allocation_2026/FeatureServer/12", "max_age_days": 400,
        "where": "1=1", "left_out": None,
        "id": "IRISID", "id_pattern": re.compile(r"AUT\.\d+\.\d+\.\d+"),
        "type": "Type", "status": None, "uses": ("CatgoryPurpose",), "area_ha": None, "commenced": None, "expires": None,
        "rate": ("nettake", "l/s", 1.0), "rate_label": "net take",
        "volumes": (("daily", "dailyvol", "m3/day", 1.0), ("annual", "AllocationAnnualTakeperYear", "m3/year", 1.0)),
        "unit_basis": "Units are stated in the layer's field names.",
        "note": "The layer gives no status or expiry date.",
    }],
}

ALLOCATION = {
    "waikato": [{
        "url": f"{WAIKATO}/WDP_ALLOC_IRIS_AQUIFER/FeatureServer/0", "max_age_days": 14, "kind": "aquifer", "name": "AQUIFER",
        "limit": ("MANAGEMENT_LEVEL", "m3/year", 1.0), "allocated": ("SUM_TOT_M3S", "m3/s", 31_536_000.0), "remaining": ("TOT_AVL_M3S", "m3/s", 31_536_000.0),
        "percent": None, "common_unit": "m3/year", "note": "The limit is the plan's management level. m3/s is converted to m3/year over 365 days.",
    }],
    "bay-of-plenty": [{
        "url": f"{BOP}/GroundwaterManagementUnit_Primary/FeatureServer/0", "max_age_days": 14, "kind": "groundwater unit", "name": "GW_ManagementUnit",
        "limit": ("AvailableAllocation_Mm3_y", "million m3/year", 1e6), "allocated": ("AllocatedGW_Mm3_y", "million m3/year", 1e6), "remaining": ("AllocationRemaining_Mm3_y", "million m3/year", 1e6),
        "percent": "AllocatedGW_percent", "common_unit": "m3/year", "note": "Units can sit above each other at different depths.",
    }],
    "northland": [{
        "url": f"{NORTHLAND}/WAT_Indicative_Groundwater_Allocation_2026/FeatureServer/10", "max_age_days": 400, "kind": "groundwater unit", "name": "Name",
        "limit": ("GWU_Allocation_Limit", "m3/year", 1.0), "allocated": ("Total_GWUtake_m3y", "m3/year", 1.0), "remaining": None,
        "percent": "Total_GWU_perc_allo", "common_unit": "m3/year", "note": "Indicative figures from the council's 2026 run. The council publishes no remaining amount.",
    }, {
        "url": f"{NORTHLAND}/WAT_Indicative_Surface_Water_Allocation_2026/FeatureServer/13", "max_age_days": 400, "kind": "river reach", "name": None,
        "limit": ("AllocationLimit_ls", "l/s", 1.0), "allocated": None, "remaining": ("Actual_Allocation_Remaining_ls", "l/s", 1.0), "low_flow": ("MALF_ls", "l/s"),
        "percent": None, "common_unit": "l/s", "note": "Indicative figures from the council's 2026 run. Reaches are unnamed. A remaining value of 0 can mean fully or over allocated.",
    }],
    "canterbury": [{
        "url": f"{CANTERBURY}/PlanningZones/MapServer/2", "max_age_days": None, "kind": "groundwater zone", "name": "ZoneName",
        "limit": None, "allocated": None, "remaining": None, "percent": None, "common_unit": None, "note": "",
    }, {
        "url": f"{CANTERBURY}/PlanningZones/MapServer/15", "max_age_days": None, "kind": "surface water zone", "name": "ZONE_NAME",
        "limit": None, "allocated": None, "remaining": None, "percent": None, "common_unit": None, "note": "",
    }],
}


def take_fields(layer: dict) -> list[str]:
    names = [layer["id"], layer["type"], layer["status"], layer["area_ha"], layer["commenced"], layer["expires"], layer.get("method"),
             layer.get("water_body"), layer.get("area_name"), layer.get("period_days"), layer["rate"][0], *layer["uses"], *layer.get("flags", {}), *(v[1] for v in layer["volumes"])]
    return [n for n in names if n]


def allocation_fields(layer: dict) -> list[str]:
    pairs = [layer["limit"], layer["allocated"], layer["remaining"], layer.get("low_flow")]
    return [n for n in [layer["name"], layer["percent"], *(p[0] for p in pairs if p)] if n]
