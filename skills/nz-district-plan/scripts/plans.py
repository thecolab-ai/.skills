"""Which public council layer answers for each area, and what each one says about itself.

Every layer here was opened on 22 December 2026. Only the fields named here are
requested: some layers also hold staff emails, appellants' names and addresses.
"""
from __future__ import annotations

from typing import Any

TERRITORIAL = "https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/Territorial_Authority_2026/FeatureServer/0"
TERRITORIAL_CODE, TERRITORIAL_NAME = "TA2026_V1_00", "TA2026_V1_00_NAME"

AUCKLAND = "https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/{}/FeatureServer/0"
WELLINGTON = "https://gis.wcc.govt.nz/arcgis/rest/services/2024DistrictPlan/2024DistrictPlan/MapServer"
CANTERBURY = "https://services1.arcgis.com/RNxkQaMWQcgbiF98/arcgis/rest/services/Canterbury_Operational_District_Plan_Zones_(View)/FeatureServer/0"
NEW_PLYMOUTH = "https://services2.arcgis.com/JthOmqz8HxPqljUO/arcgis/rest/services/OpenData_Strategy_DistrictPlan_PartOperative/FeatureServer"
PALMERSTON_NORTH = "https://services.arcgis.com/Fv0Tvc98QEDvQyjL/arcgis/rest/services/{}/FeatureServer/0"
TAUPO = "https://services7.arcgis.com/S7DHOirgbYgdtrbR/arcgis/rest/services/{}/FeatureServer/{}"
ROTORUA = "https://services6.arcgis.com/NIWVPpy3nWPIOE2J/arcgis/rest/services/Zoning/FeatureServer/0"
WAIPA = "https://services9.arcgis.com/OsxSXqmTWVTZQ9ie/arcgis/rest/services/{}/FeatureServer/0"

CC_BY = "CC BY 4.0"

# Overlay entry: (title, layer URL, name fields in order of preference, reference field, status field)
Overlay = tuple[str, str, tuple[str, ...], "str | None", "str | None"]


def _auckland(title: str, service: str) -> Overlay:
    return title, AUCKLAND.format(service), ("NAME", "SUBTYPE", "TYPE"), "SCHEDULE", "VERSIONSTATUS"


AUCKLAND_OVERLAYS: list[Overlay] = [
    ("Precincts", AUCKLAND.format("Precincts"), ("PRECINCT",), "SUBPRECINCT", "STATUS"),
    _auckland("Designations", "Designation"),
    _auckland("Aircraft Noise Overlay", "Aircraft_Noise_Overlay"),
    _auckland("City Centre Port Noise Overlay", "City_Centre_Port_Noise_Overlay"),
    _auckland("Historic Heritage Overlay Extent of Place", "Historic_Heritage_Overlay_Extent_of_Place"),
    _auckland("Special Character Areas Overlay Residential and Business", "Special_Character_Areas_Overlay_Residential_and_Business"),
    _auckland("Sites and Places of Significance to Mana Whenua Overlay", "Sites_and_Places_of_Significance_to_Mana_Whenua_Overlay"),
    _auckland("Significant Ecological Areas Overlay", "Significant_Ecological_Areas_Overlay"),
    _auckland("High Natural Character Overlay", "High_Natural_Character_Overlay"),
    _auckland("Outstanding Natural Character Overlay", "Outstanding_Natural_Character_Overlay"),
    _auckland("Outstanding Natural Features Overlay", "Outstanding_Natural_Features_Overlay"),
    _auckland("Outstanding Natural Landscapes Overlay", "Outstanding_Natural_Landscapes_Overlay"),
    _auckland("Waitakere Ranges Heritage Area Overlay", "Waitakere_Ranges_Heritage_Area_Overlay"),
    _auckland("Ridgeline Protection Overlay", "Ridgeline_Protection_Overlay"),
    _auckland("Local Public Views Overlay", "Local_Public_Views_Overlay"),
    _auckland(
        "Regionally Significant Volcanic Viewshafts And Height Sensitive Areas Overlay",
        "Regionally_Significant_Volcanic_Viewshafts_And_Height_Sensitive_Areas_Overlay",
    ),
    _auckland("Locally Significant Volcanic Viewshafts Overlay", "Locally_Significant_Volcanic_Viewshafts_Overlay"),
    _auckland("Auckland War Memorial Museum Viewshaft Overlay", "Auckland_War_Memorial_Museum_Viewshaft_Overlay"),
    _auckland("National Grid Corridor Overlay", "National_Grid_Corridor_Overlay"),
    _auckland("Quarry Buffer Area Overlay", "Quarry_Buffer_Area_Overlay"),
    _auckland("Identified Growth Corridor Overlay", "Identified_Growth_Corridor_Overlay"),
]

# Layer numbers in one map service, asked for in one request. The titles come from the service.
WELLINGTON_LAYERS = (
    157, 33,  # plan changes, appeals
    *range(5, 24), 161,  # designations
    27, 28, 29,  # development areas
    34, 131, 42, 43, 38, 45,  # coastal environment, noise
    49, 50, 52, 53, 54, 56, 57, 58, 59, 61, 62, 63, 64,  # natural hazards
    68, 71, 73, 79, 83, 84,  # heritage, notable trees, sites of significance
    86, 87, 88, 89, 91, 92,  # natural environment
    94, 95, 142, 96, 97, 98, 99, 100, 101, 102, 103,  # precincts
    124,  # height control areas
)

# Field names in this service vary in spacing, so they are compared without spaces or underscores.
# The appeals layer's status field names who appealed, so it is never returned.
WELLINGTON_APPEALS = 33
WELLINGTON_NAMES = (
    "planchange", "proposedzone", "advicenote", "designationname", "name", "devareaname", "noisearea", "sitename", "commonname",
)
WELLINGTON_REFERENCES = ("uniqueid", "dpref", "sitenumber", "hazardranking", "dphazardranking", "code")

_NAME = ("Name",)
NEW_PLYMOUTH_LAYERS: dict[int, tuple[str, tuple[str, ...], "str | None"]] = {
    0: ("Appeal", (), "Reference"),
    10: ("Entrance Corridor", _NAME, None),
    # Some of these sites are held as "silent files", so only the site number is requested.
    13: ("Site of Significance to Māori Extent", (), "SiteID"),
    18: ("Archaeological Site Extent", (), "SiteID"),
    14: ("Heritage Building or Item Extent", ("site_name",), "SiteID"),
    15: ("Notable Tree Group", ("CommonName",), "SiteID"),
    16: ("Heritage Character Area", (), None),
    17: ("Height Management Area", _NAME, None),
    20: ("Coastal Environment", (), None),
    21: ("Noise Control Boundary", ("Label", "Location"), None),
    22: ("Rail Corridor Vibration Alert Area", (), None),
    23: ("Rail Corridor Noise Alert Area", (), None),
    24: ("Designation", ("DesignatedPurpose",), "DesignationUniqueID"),
    25: ("Precinct", _NAME, "ID"),
    26: ("Development Area", _NAME, "ID"),
    27: ("Coastal Frontage Site", (), None),
    28: ("Specific Control Area", _NAME, None),
    29: ("Risk Management Contour", ("HazardousFacilityType",), None),
    31: ("National Grid Subdivision Corridor", (), None),
    32: ("National Grid Substation Corridor", _NAME, None),
    34: ("Gas Transmission Station Corridor", _NAME, None),
    35: ("Gas Transmission Pipeline Corridor", (), None),
    37: ("Coastal Flooding Hazard Area", (), None),
    38: ("Coastal Erosion Hazard Area", (), None),
    39: ("Fault Hazard Area", (), None),
    40: ("Flood Detention Area/Spillway", (), None),
    41: ("Volcanic Hazard Area", (), None),
    42: ("Flood Plain", (), None),
    46: ("Outstanding Natural Character", _NAME, None),
    47: ("Goat Control Area", (), None),
    48: ("Significant Natural Area", (), "SiteID"),
    49: ("Waterbody Catchment Control", _NAME, None),
}

# On 22 December 2026 the council's service refused every location query on this
# layer, and one refusal fails a whole combined request. It is asked for on its own.
NEW_PLYMOUTH_SEPARATE: list[Overlay] = [
    ("Outstanding Natural Feature and Landscape", NEW_PLYMOUTH + "/45", _NAME, None, None),
]


def _palmerston(title: str, service: str, names: tuple[str, ...] = (), reference: str | None = None) -> Overlay:
    return title, PALMERSTON_NORTH.format(service), names, reference, None


PALMERSTON_NORTH_OVERLAYS: list[Overlay] = [
    _palmerston("Overlays", "DISTRICTPLAN_Overlays", ("DESCRIPTION",)),
    _palmerston("Stormwater Overlay", "PNCC_District_Plan_Stormwater_Overlay_view", ("DESCRIPTION",)),
    _palmerston("Airport Noise Zones", "DISTRICTPLAN_AirportNoiseZones", ("NOISEZONE",)),
    _palmerston("Airport Runway Protection Areas", "DISTRICTPLAN_AirportRunwayProtectionAreas"),
    _palmerston("Designations", "DISTRICTPLAN_Designations", ("DESIGNATION",), "DESIGNUM"),
    _palmerston("Flood Prone Areas", "DISTRICTPLAN_FLOODPRONEAREAS"),
    _palmerston("Ponding Areas", "PNCC_District_Plan_DISTRICTPLAN_Ponding_Areas", ("NAME",)),
    _palmerston("Multi Unit Housing Areas", "PNCC_District_Plan_MultiUnitHousingAreas", ("DESCRIPTION",)),
    _palmerston("Development Areas", "PNCC_District_Plan_Development_Areas", ("NAME",)),
    _palmerston("Planning Controls", "PNCC_District_Plan_Planning_Controls", ("NAME",), "DP_REFERENCE"),
]


def _taupo(
    title: str, service: str, names: tuple[str, ...] = (), reference: str | None = None, status: str | None = None, layer: int = 0
) -> Overlay:
    return title, TAUPO.format(service, layer), names, reference, status


TAUPO_OVERLAYS: list[Overlay] = [
    _taupo("Precinct", "Precinct_NPS_view", ("CombinedName", "PrecinctName")),
    _taupo("Development Area", "Development_Area_NPS_view", ("DevelopmentAreaCombined",)),
    _taupo("Designation", "Designation_NPS_view", ("Designation",), "TDC_ID"),
    _taupo("Statutory Acknowledgements", "Statutory_Acknoweldgements_NPS_view", ("Name",), "Plan_No"),
    _taupo("Natural Features and Landscapes", "Natural_Features_and_Landscapes_NPS_view", ("FEATURE",), "TDC_ID", layer=1),
    _taupo("Natural Features and Amenity Landscapes", "Natural_Features_and_Amenity_Landscapes_NPS_view", ("FEATURE",), "TDC_ID", "Status"),
    _taupo("Significant Natural Areas", "Significant_Natural_Areas_NPS_view", ("DBS_Name",), "SigNatID", "Status_2"),
    _taupo("Flood Hazard Area (1% AEP)", "Flood_Hazard_Area_1_percent_AEP_NPS_view", status="Status"),
    _taupo("Defended Areas", "Defended_Areas_NPS_view", status="Status"),
    _taupo("Fault Avoidance Zone", "Fault_Avoidance_Zone_(FAZ)", ("fault_name",)),
    _taupo("Hot Ground Hazard Area", "Hot_Ground_Hazard_Area_NPS_view", status="Status"),
    _taupo("Land Instability Area", "Land_Instability_Area_NPS_view", ("Description",), layer=1),
    _taupo("Erosion Hazard Area", "Erosion_Hazard_Area_NPS_view", ("Description",), status="Status"),
    _taupo("Foreshore Protection Area", "Foreshore_Protection_Area_NPS_view", status="Status"),
    _taupo("Known Contaminated Site", "Known_Contaminated_Site_NPS_view", ("Description",), "TDC_Id"),
    _taupo("Electricity Transmission Line 20m Buffer", "Electricity_Transmission_Line_20m_Buffer_NPS_view"),
    _taupo("Noise Control", "Noise_Control_NPS_view", ("Type",), "Class"),
    _taupo("Road Noise Overlay", "Road_Noise_Overlay"),
    _taupo("Light and Landscaping Overlay", "Light_and_Landscaping_Overlay", ("Label",), status="Status"),
    _taupo("Height Restricted Area", "Height_Restricted_Area_NPS_view", ("Height",)),
]


def _waipa(title: str, service: str, names: tuple[str, ...] = ("Name",), reference: str | None = None) -> Overlay:
    return title, WAIPA.format(service), names, reference, None


WAIPA_OVERLAYS: list[Overlay] = [
    _waipa("Policy Overlay Areas", "WaipaDistrictPlan_Policy_Overlay_Areas"),
    _waipa("Policy Areas", "WaipaDistrictPlan_Policy_Areas", reference="Reference"),
    _waipa("Structure Plan Area", "WaipaDistrictPlan_StructurePlanArea_Overlay"),
    _waipa("Qualifying Matters", "WaipaDistrictPlan_QualifyingMatters", ("Category",), "Source"),
    _waipa("Designation", "Waipa_District_Plan_-_Designation", ("facility", "Activity"), "Reference"),
    _waipa("Heritage Areas", "WaipaDistrictPlan_Policy_Heritage_Areas", ("Descriptio",)),
    _waipa("Significant Natural Areas", "WaipaDistrictPlan_SNA", reference="SiteNumber"),
    _waipa("Special Feature Areas", "WaipaDistrictPlan_SpecialFeature_Area", ("Comments", "Reference")),
    _waipa("Airport Noise Overlay", "WaipaDistrictPlan_Airport_Noise_Overlay"),
    _waipa("Airport Zone Overlays", "WaipaDistrictPlan_Zone_Overlays_Airport"),
    _waipa("Hydro Area Overlay", "WaipaDistrictPlan_HydroArea_Overlay"),
    _waipa("Indigenous Forest Corridor", "WaipaDistrictPlan__IndigenousForestCorridor"),
    _waipa("Peat Lake Catchment Areas", "WaipaDistrictPlan_PeatLakeCatchmentAreas"),
    _waipa("River and Stream Corridor", "Waipa_District_Plan_River_Stream_Corridor", ("Reference",)),
]

LAYER_TITLE = "The layer is titled operative district plan zones and gives no status for each zone."
NEWER_PLAN = (
    "{council} also has a newer partially operative plan. These zone names come from the earlier plan and may no longer apply here. "
    "Check the newer plan: {link}"
)


def _canterbury(plan: str, link: str, note: str | None = None, newer: bool = False) -> dict[str, Any]:
    return {
        "area": "Canterbury",
        "plan": plan,
        "layer": CANTERBURY,
        "zone_fields": ("Zone_Description", "Zone_Type"),
        "code_field": "Zone_Code",
        "group_field": "Zone_Grouping",
        "status_field": None,
        "status": "earlier operative plan, partly replaced" if newer else "operative",
        "status_basis": LAYER_TITLE,
        "link": link,
        "link_field": None,
        "licence": CC_BY,
        "terms": "Credit: Sourced from Canterbury Maps and partners and licensed for reuse under the CC BY 4.0 licence.",
        "road_zones": {"Transport"},
        "note": note,
        "overlays": None,
    }


def _newer(council: str, plan: str, link: str) -> dict[str, Any]:
    return _canterbury(plan, link, NEWER_PLAN.format(council=council, link=link), newer=True)


# Keyed by Stats NZ territorial authority code.
PLANS: dict[str, dict[str, Any]] = {
    "076": {
        "area": "Auckland",
        "plan": "Auckland Unitary Plan",
        "layer": AUCKLAND.format("Unitary_Plan_Base_Zone"),
        "zone_fields": ("ZONE",),
        "code_field": None,
        "group_field": "GROUPZONE",
        "status_field": "VERSIONSTATUS",
        "status": None,
        "status_basis": "The council's status for this zone record.",
        "link": "https://unitaryplanmaps.aucklandcouncil.govt.nz/upviewer/",
        "link_field": None,
        "licence": CC_BY,
        "terms": "The council's item page also says not to republish a substantial amount without its written consent.",
        "road_zones": {"Road", "Strategic Transport Corridor Zone"},
        "note": "This layer may not show rezoning proposed by plan changes, such as Plan Change 120. Check the council's map viewer.",
        "overlays": AUCKLAND_OVERLAYS,
    },
    "047": {
        "area": "Wellington",
        "plan": "Wellington City District Plan (2024)",
        "layer": WELLINGTON + "/122",
        "zone_fields": ("DPZone",),
        "code_field": "DPZoneCode",
        "group_field": None,
        "status_field": "Status",
        "status": None,
        "status_basis": "The council's status for this zone record.",
        "link": "https://eplan.wellington.govt.nz/proposed/",
        "link_field": "ePlan_URL",
        "licence": None,
        "terms": "No open licence is stated. The council made this layer for its district plan and asks people to contact it about other uses.",
        "road_zones": set(),
        "note": None,
        "overlays": "wellington",
    },
    "033": {
        "area": "New Plymouth",
        "plan": "New Plymouth Part Operative District Plan (released 29 August 2025)",
        "layer": NEW_PLYMOUTH + "/51",
        "zone_fields": ("Zone",),
        "code_field": None,
        "group_field": "Type",
        "status_field": None,
        "status": "part operative",
        "status_basis": "The plan's title. Land under appeal is a separate layer, which the overlays command checks.",
        "link": "https://districtplan.npdc.govt.nz/eplan",
        "link_field": None,
        "licence": CC_BY,
        "terms": None,
        "road_zones": set(),
        "note": None,
        "overlays": "new_plymouth",
    },
    "040": {
        "area": "Palmerston North",
        "plan": "Palmerston North City District Plan",
        "layer": PALMERSTON_NORTH.format("DISTRICTPLAN_PlanningZones"),
        "zone_fields": ("ZONE",),
        "code_field": None,
        "group_field": None,
        "status_field": None,
        "status": "not stated",
        "status_basis": "The layer doesn't say whether a zone is operative or proposed.",
        "link": "https://www.pncc.govt.nz/Council/Official-documents/District-Plan",
        "link_field": None,
        "licence": CC_BY,
        "terms": None,
        "road_zones": set(),
        "note": "The council has proposed plan changes that may rezone land. They are listed on the linked page.",
        "overlays": PALMERSTON_NORTH_OVERLAYS,
    },
    "021": {
        "area": "Taupō",
        "plan": "Taupō District Plan",
        "layer": TAUPO.format("Zone_NPS_view", 0),
        "zone_fields": ("Zone",),
        "code_field": None,
        "group_field": None,
        "status_field": "Status",
        "status": None,
        "status_basis": "The council's status for this zone record.",
        "link": "https://eplan.taupodc.govt.nz/eplan",
        "link_field": None,
        "licence": CC_BY,
        "terms": "This work is a derivative of the Taupō District Plan. You can view the full Taupō District E-Plan here: https://eplan.taupodc.govt.nz/eplan",
        "road_zones": set(),
        "note": None,
        "overlays": TAUPO_OVERLAYS,
    },
    "024": {
        "area": "Rotorua",
        "plan": "Rotorua operative District Plan (2016)",
        "layer": ROTORUA,
        "zone_fields": ("Type",),
        "code_field": "Code",
        "group_field": "Description",
        "status_field": None,
        "status": "operative",
        "status_basis": "The council's item page says the zones come from the operative plan.",
        "link": "https://www.rotorualakescouncil.nz/districtplan",
        "link_field": None,
        "licence": CC_BY,
        "terms": None,
        "road_zones": {"Road Parcel", "Road Buffer"},
        "note": None,
        "overlays": None,
    },
    "017": {
        "area": "Waipā",
        "plan": "Operative Waipā District Plan (14 August 2017)",
        "layer": WAIPA.format("WaipaDistrictPlan_Zones"),
        "zone_fields": ("Zone",),
        "code_field": None,
        "group_field": None,
        "status_field": None,
        "status": "operative",
        "status_basis": "The council's item page says the layer holds the zones in the operative plan.",
        "link": "https://www.waipadc.govt.nz/our-council/waipa-district-plan",
        "link_field": None,
        "licence": CC_BY,
        "terms": None,
        "road_zones": set(),
        "note": None,
        "overlays": WAIPA_OVERLAYS,
    },
    "060": _canterbury("Christchurch District Plan", "https://districtplan.ccc.govt.nz/"),
    "054": _canterbury("Kaikōura District Plan", "https://www.kaikoura.govt.nz/"),
    "058": _canterbury("Hurunui District Plan", "https://dp.hurunui.govt.nz/eplan/"),
    "063": _canterbury("Ashburton District Plan", "https://www.ashburtondc.govt.nz/"),
    "065": _canterbury(
        "Mackenzie District Plan",
        "https://www.mackenzie.govt.nz/council/strategies-plans-and-reports/district-plan",
        "The council is replacing this plan in stages, and some newer provisions already have legal effect. Check the linked page.",
    ),
    "066": _canterbury("Waimate District Plan", "https://www.waimatedc.govt.nz/council/publications/district-plan"),
    "068": _canterbury(
        "Waitaki District Plan",
        "https://www.waitaki.govt.nz/District/District-Plan",
        "The council also has a Proposed District Plan with its own maps. Check the linked page.",
    ),
    "059": _newer("Waimakariri", "Waimakariri Operative District Plan (2005)", "https://waimakariri.isoplan.co.nz/eplan/"),
    "062": _newer("Selwyn", "Selwyn District Plan 2000", "https://eplan.selwyn.govt.nz/eplan/"),
    "064": _newer("Timaru", "Timaru District Plan 2005", "https://www.timaru.govt.nz/services/planning/district-plan/proposed-district-plan"),
}
