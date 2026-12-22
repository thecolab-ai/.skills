"""Hazard map layers this skill checks. Every row was queried live on 2026-12-22.

`expect` is the layer's own name; the CLI refuses the layer if that changes.
`fields` maps source fields to output names, and is the full list of what is returned.
`covers` says how we know the map covers a point where it shows nothing:
  None                    the publisher does not say, so an empty answer proves nothing
  ("region", why)         the publisher says the map covers the whole region
  ("inside", url, why)    covered when the point is inside a polygon of `url`
  ("outside", url, why)   covered when the point is outside every polygon of `url`
"""
from __future__ import annotations

HAZARDS = ("flood", "tsunami", "liquefaction", "fault", "landslide")

GNS = "https://gis.gns.cri.nz/server/rest/services/Active_Faults"
TSUNAMI = "https://services5.arcgis.com/cJn6oR1QqErYBL5d/arcgis/rest/services/Aotearoa_Tsunami_Evac_Zones/FeatureServer/117"
FAULT_TRACES = f"{GNS}/NZActiveFaultDatasets/MapServer/0"
FAULT_AVOIDANCE = f"{GNS}/NZActiveFaultDatasets/MapServer/7"
FAULT_AWARENESS = f"{GNS}/NZActiveFaultDatasets/MapServer/8"
FAULT_COVERAGE = f"{GNS}/WebNZActiveFaultsDatasets/MapServer/9"
REGIONS = "https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/Regional_Council_2025/FeatureServer/0"
DISTRICTS = "https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/Territorial_Authority_2025/FeatureServer/0"

GNS_LICENCE = ("Non-commercial: GNS Science says the NZ Active Faults Database may not be used for commercial purposes; "
               "credit GNS Science (data.gns.cri.nz/af)")
NEMA_LICENCE = "Crown copyright reserved, National Emergency Management Agency"

_AKL = "https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services"
_WRC = "https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services"
_HRC = "https://services1.arcgis.com/VuN78wcRdq1Oj69W/arcgis/rest/services"
_HRC_FLOOD = f"{_HRC}/Modelled_wet_extents_data_from_flood_plain_mapping_analysis/FeatureServer"
_GWRC = "https://mapping.gw.govt.nz/arcgis/rest/services/GW"
_CCC = "https://gis.ccc.govt.nz/server/rest/services/OpenData/WaterCharacteristic/FeatureServer"
_ECAN = "https://gis1.ecan.govt.nz/arcgis/rest/services/Public/Canterbury_Liquefaction_Susceptibility/MapServer"
_ORC = "https://services6.arcgis.com/ALxeDxaeNjQo1Mf0/arcgis/rest/services"
_ES = "https://maps.es.govt.nz/server/rest/services/Public/NaturalHazards/MapServer"

_AKL_LICENCE = "CC BY 4.0, Auckland Council; do not republish a substantial amount without its written consent"
_WRC_LICENCE = "CC BY-ND 4.0 (no derivatives), Waikato Regional Council"
_ORC_LICENCE = ("No open licence stated. Released under the Local Government Official Information and Meetings Act 1987, "
                "indicative only")
_NOT_STATED = "Not stated by the publisher on this service"


def _layer(hazard, region, name, owner, url, expect, fields, licence, *, covers=None, date=None, districts=None, caveat=None):
    return {"hazard": hazard, "region": region, "layer": name, "publisher": owner, "url": url, "expect": expect,
            "fields": fields, "licence": licence, "covers": covers, "date": date, "districts": districts, "caveat": caveat}


def _ecan(layer_id, district, year, expect, fields):
    return _layer("liquefaction", "Canterbury", f"{district} liquefaction vulnerability ({year})", "Environment Canterbury",
                  f"{_ECAN}/{layer_id}", expect, fields, _NOT_STATED, date=str(year), districts=(f"{district} District",))


_ECAN_FIELDS = {"LIQ_CAT": "category", "DESCRIP": "ground", "DETAIL": "assessment_level", "DATE": "assessed", "REPORT": "report"}

LAYERS = [
    _layer("flood", "Northland", "River flood zones, 1% a year with climate change", "Northland Regional Council",
           "https://services2.arcgis.com/J8errK5dyxu7Xjf7/arcgis/rest/services/Northland_RFHZ_100yearCC_Extents/FeatureServer/1",
           "Regionwide Models (100 year CC Extent)", {"ModelNo": "model"},
           'Stated as "Creative Commons Attribution 4.0 New Zealand (CC BY 4.0) non-commercial licence"; treat as non-commercial'),
    _layer("flood", "Auckland", "Flood plains, 1% a year", "Auckland Council", f"{_AKL}/Flood_Plains/FeatureServer/0", "Flood Plains",
           {"RAINFALL_EVENT": "rainfall_event_years", "CLIMATE_CHANGE_ADJUSTED": "climate_change", "YEAR_PRODUCED": "modelled",
            "DOCUMENT_NAME": "report", "PDF_Link": "report_link", "Superseded_Date": "superseded"},
           "No open licence stated. Auckland Council marks it for internal and external use, with a disclaimer"),
    _layer("flood", "Auckland", "Flood prone areas (places water can pond)", "Auckland Council", f"{_AKL}/Flood_Prone_Areas/FeatureServer/0",
           "Flood Prone Areas", {"Depth100y_text": "depth_1_percent_event", "CanFill": "can_fill_in_1_percent_event"},
           "Creative Commons, version not stated; Auckland Council says to ask Healthy Waters"),
    _layer("liquefaction", "Auckland", "Liquefaction vulnerability, basic assessment", "Auckland Council",
           f"{_AKL}/Liquefaction_Vulnerability_Basic_Assessment/FeatureServer/0", "Liquefaction Vulnerability - Basic Assessment",
           {"VulnerabilityDescription": "category", "LiquefactionAssessmentLevel": "assessment_level", "RecordStatus": "status"}, _AKL_LICENCE),
    _layer("landslide", "Auckland", "Large-scale landslide susceptibility 2025", "Auckland Council",
           f"{_AKL}/Large_Scale_Landslide_Susceptibility/FeatureServer/0", "Large Scale Landslide Susceptibility",
           {"SusceptibilityValue": "category", "Confidence": "confidence"}, _AKL_LICENCE,
           caveat="Shows where large landslides are more or less likely to start, not how often. Shallow landslides are a separate map."),
    _layer("flood", "Waikato", "Regional flood hazard", "Waikato Regional Council", f"{_WRC}/Regional_Flood_Hazard_Update/FeatureServer/0",
           "HAZ_REGIONAL_FLOOD_HAZARD", {"FLOOD_TYPE": "category", "FLOOD_HZD_NAME": "name", "RIVER_OR_CATCHMENT": "river",
                                          "FLOOD_PROTECTION_WORKS": "protection_works", "HIST_FLOOD_COMMENT": "past_floods",
                                          "CUMULATIVE_DATA_QUALITY": "data_quality"}, _WRC_LICENCE),
    _layer("liquefaction", "Waikato", "Liquefaction, level A", "Waikato Regional Council", f"{_WRC}/HAZ_LIQUEFACTION_LEVEL_A/FeatureServer/0",
           "HAZ LIQUEFACTION LEVEL A", {"LIQ_CAT": "category", "SIMPLENAME": "ground"}, _WRC_LICENCE),
    _layer("liquefaction", "Bay of Plenty", "Liquefaction vulnerability", "Bay of Plenty Regional Council",
           "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/NaturalHazard_Liquefaction/FeatureServer/0", "Liquefaction",
           {"LiquefactionVulnerabilityCatego": "category", "LateralSpreading": "lateral_spreading", "Detail": "assessment_level",
            "Terrain": "ground", "Date": "assessed", "ReportReference": "report"}, "CC BY-ND (no derivatives), Bay of Plenty Regional Council"),
    _layer("flood", "Gisborne", "District plan flood overlays", "Gisborne District Council",
           "https://services7.arcgis.com/8G10QCd84QpdcTJ9/arcgis/rest/services/plan_flood_hazard/FeatureServer/0", "Flood Hazard Overlays",
           {"ZONE": "category", "DISTPLAN_T": "plan_code"}, "CC BY 4.0, Gisborne District Council"),
    _layer("flood", "Hawke's Bay", "Flood hazard extent", "Hawke's Bay Regional Council",
           "https://services1.arcgis.com/hWByVnSkh6ElzHkf/arcgis/rest/services/Hawkes_Bay_Flood_Hazard_Extent_-_Open_View/FeatureServer/0",
           "Hawkes Bay Flood Hazard Extent", {"description": "category", "name": "name", "aep_percentage": "chance_each_year_percent",
                                               "climate_scenario": "climate_scenario", "dataset_status": "status", "valid_from": "valid_from"},
           "CC BY 4.0, Hawke's Bay Regional Council",
           caveat="On 22 December 2026 this layer held Esk Valley models only. Other parts of Hawke's Bay have flood maps elsewhere."),
    _layer("flood", "Manawatū-Whanganui", "Modelled flood extent, 0.5% a year", "Horizons Regional Council", f"{_HRC_FLOOD}/11",
           "Flood Hazard 200yr - Modelled Wet Extent", {"Name1": "name", "Scenario": "scenario", "ARI": "return_period", "Information": "information"},
           "CC BY 4.0, Horizons Regional Council", covers=("inside", f"{_HRC_FLOOD}/9", "the publisher's model boundary layer includes this point"),
           caveat="Mostly river flooding. Horizons says it does not show every area that might get wet, such as stormwater ponding."),
    _layer("liquefaction", "Manawatū-Whanganui", "Liquefaction susceptibility", "Horizons Regional Council",
           f"{_HRC}/Liquefaction_Susceptibility/FeatureServer/0", "Liquefaction Susceptibility (use > 50k scale)",
           {"LiquefactionSusceptibilityClass": "category"}, "Not stated. Horizons says GNS Science supplied the data",
           caveat="Made for use at 1:50,000 or broader, not for one property."),
    _layer("flood", "Wellington", "River flood extents, 1% a year", "Greater Wellington Regional Council", f"{_GWRC}/Flood_Hazards_Areas/MapServer/3",
           "1% AEP flood hazard extent", {"Title": "name", "Description": "category", "Weblink": "report_link"}, _NOT_STATED,
           caveat="Covers a small number of modelled rivers. Entries named Draft are drafts."),
    _layer("flood", "Wellington", "Stormwater flood extent, eastern Lower Hutt, 1% a year", "Greater Wellington Regional Council",
           f"{_GWRC}/Flood_Hazards_Areas/MapServer/2", "1% AEP flood hazard extent (WWL)",
           {"Title": "name", "Description": "category", "Weblink": "report_link"}, _NOT_STATED, districts=("Lower Hutt City",)),
    _layer("liquefaction", "Wellington", "Liquefaction potential", "Greater Wellington Regional Council", f"{_GWRC}/Emergencies_P/MapServer/10",
           "Liquefaction", {"Liquefaction": "category", "Simplified": "ground", "Source": "geology_source"}, _NOT_STATED,
           covers=("region", "the publisher says it shows soils with a significant liquefaction risk for the entire region"),
           date="2018 (GNS Science report 2014/16)", caveat="Made for use between 1:50,000 and 1:250,000, not for one property."),
    _layer("landslide", "Wellington", "Slope failure in an earthquake", "Greater Wellington Regional Council", f"{_GWRC}/Emergencies_P/MapServer/11",
           "Slope failure", {"SEVERITY": "category"}, _NOT_STATED, date="1995 (publication WRC/PP-T-95/06)",
           caveat="Scale runs from 1 Low to 5 High. Covers slopes failing in an earthquake, not in rain."),
    _layer("flood", "Canterbury", "Christchurch flood extent, 0.5% a year", "Christchurch City Council", f"{_CCC}/3", "FloodExtent200Year",
           {"RainfallEvent": "return_period", "Catchment": "catchment", "SeaLevelRise": "sea_level_rise", "ModelBaseYear": "model_base_year",
            "ClimateChangeEffectsToYear": "climate_change_to", "ModelReport": "report_link", "LastEditDate": "last_edited"}, _NOT_STATED,
           covers=("outside", f"{_CCC}/9", "the point is in Christchurch City and outside the council's unmodelled areas"),
           districts=("Christchurch City",), caveat="Includes 1.2 m of sea level rise."),
    _layer("liquefaction", "Canterbury", "Eastern Canterbury liquefaction vulnerability (2012)", "Environment Canterbury", f"{_ECAN}/3",
           "Eastern Canterbury liquefaction vulnerability categories (2012)", {"Liquefaction": "category", "Superseded": "superseded"}, _NOT_STATED,
           date="2012", districts=("Christchurch City", "Selwyn District", "Waimakariri District"),
           caveat="Entries marked superseded have a newer map that this skill does not hold; ask the city or district council."),
    _ecan(20, "Kaikoura", 2019, "Kaikoura liquefaction vulnerability categories (2019)",
          {"Liquefaction_Vulnerability": "category", "Description": "ground", "Superseded": "superseded"}),
    _ecan(32, "Hurunui", 2026, "Hurunui liquefaction vulnerability categories (2026)", _ECAN_FIELDS),
    _ecan(31, "Ashburton", 2024, "Ashburton liquefaction vulnerability categories (2024)", _ECAN_FIELDS),
    _ecan(9, "Timaru", 2020, "Timaru liquefaction vulnerability categories (2020)", {"F2020_vul_c": "category", "Descriptio": "ground"}),
    _ecan(29, "Mackenzie", 2023, "Mackenzie liquefaction vulnerability categories (2023)", _ECAN_FIELDS),
    _ecan(28, "Waimate", 2022, "Waimate liquefaction vulnerability categories (2022)", _ECAN_FIELDS),
    _ecan(30, "Waitaki", 2023, "Waitaki liquefaction vulnerability categories (2023)", _ECAN_FIELDS),
    _layer("flood", "Otago", "Known flood hazard areas 2024", "Otago Regional Council", f"{_ORC}/FloodHazard_Otago_2024/FeatureServer/183",
           "FloodHazard_Otago_2024", {"Descriptio": "category", "Flood_Sour": "river", "Notable_Fl": "past_floods", "Source_Rep": "report",
                                       "Limitation": "limitation"}, _ORC_LICENCE,
           caveat="Areas known from past floods and floodplain mapping, not every place that could flood."),
    _layer("liquefaction", "Otago", "Liquefaction susceptibility 2019", "Otago Regional Council", f"{_ORC}/Liquefaction_and_ground_class_Otago/FeatureServer/65",
           "Seismic Liquefaction Otago 2019", {"Liq_potential": "category", "Domain": "domain", "Description": "ground", "Source_Report": "report"},
           _ORC_LICENCE),
    _layer("flood", "Southland", "Significant floodplains", "Environment Southland", f"{_ES}/7", "Significant Floodplains", {"Region": "name"}, _NOT_STATED,
           caveat="Twelve named floodplains, with no flood depth or likelihood."),
    _layer("liquefaction", "Southland", "Liquefaction risk", "Environment Southland", f"{_ES}/11", "Liquefaction Risk",
           {"LIQ_RISK": "category", "Description": "limitation"}, _NOT_STATED),
]
