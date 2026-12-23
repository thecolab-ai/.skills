"""Council Hilltop servers: addresses, collections, clocks, terms and name rules.

Every value here was read from the live server or the council's own terms page on
2026-12-22; see references/source-notes.md for the evidence.
"""
from __future__ import annotations

import re
from typing import Any

# Hilltop answers an unknown file name with the server's default file instead of
# an error, so a wrong path looks healthy. HBRC's default file is private water
# meters: only EMAR.hts, the file its open-data page links to, is right.
COUNCILS = {
    "gwrc": ("Greater Wellington Regional Council", "https://hilltop.gw.govt.nz/data.hts"),
    "hbrc": ("Hawke's Bay Regional Council", "https://data.hbrc.govt.nz/Envirodata/EMAR.hts"),
    "marlborough": ("Marlborough District Council", "https://hydro.marlborough.govt.nz/data.hts"),
    "northland": ("Northland Regional Council", "https://hilltop.nrc.govt.nz/data.hts"),
    "tasman": ("Tasman District Council", "https://envdata.tasman.govt.nz/data.hts"),
    "horizons": ("Horizons Regional Council", "https://hilltopserver.horizons.govt.nz/data.hts"),
    "gisborne": ("Gisborne District Council", "http://hilltop.gdc.govt.nz/data.hts"),
    "southland": ("Environment Southland", "http://odp.es.govt.nz/data.hts"),
    "westcoast": ("West Coast Regional Council", "https://hilltop.wcrc.govt.nz/data.hts"),
    "taranaki": ("Taranaki Regional Council", "https://extranet.trc.govt.nz/getdata/merged.hts"),
    "nelson": ("Nelson City Council", "https://envdata.nelson.govt.nz/data.hts"),
}

# Per council:
#   region        words people use for the area
#   rainfall/rivers/soil/groundwater
#                 collections to read; {"measurement": X} means "every site with X",
#                 for councils that publish no suitable collection
#   rain          measurement holding rainfall increments (never a moving total)
#   clock         "nzst" = NZ standard time all year; "mixed" = differs by gauge
#   scoped        sites lists only the collections above, because the full site
#                 list also holds consent, trade-waste or private-property sites
#   name          (pattern, replacement) that cuts a site label down to its public
#                 bore number, dropping landowner names and addresses
#   hide          site names never shown (consent numbers, meters)
#   groundwater_names
#                 bore labels that are a number or public place; any other bore
#                 label may be a landowner's name, so the row is withheld
#   robots        the host's robots.txt disallows all automated fetching: only the
#                 commands that existed before that was found are kept
#   sentinels     sites that must be present, proving the right file answered
CONFIG: dict[str, dict[str, Any]] = {
    "gwrc": {
        "region": "Wellington, Kapiti, Hutt, Wairarapa",
        "rainfall": ["Rainfall"],
        "rivers": ["River and Stream Levels"],
        "soil": ["Climate"],
        "groundwater": ["Groundwater Levels"],
        "hide": r"^WAR\d",
        "groundwater_names": r"^[A-Z]{1,2}\d{2}/\d{4}$",
        "licence": "CC BY 4.0; attribute Greater Wellington Regional Council",
    },
    "hbrc": {
        "region": "Hawke's Bay, Napier, Hastings, Wairoa, Central Hawke's Bay",
        "rainfall": ["HBRC_Rainfall"],
        "rivers": ["HBRC_Flow"],
        "soil": ["Fire Weather"],
        "groundwater": ["GWL_for_Ensemble_Stats"],
        "scoped": True,
        "name": (r"^(Well\.+\d+)\b.*$", r"\1"),
        "sentinels": {
            "rivers": ["Tukituki River at Red Bridge", "Tutaekuri River at Puketapu HBRC Site", "Waipawa River at RDS/SH2"],
            "rainfall": ["Aniwaniwa Park HQ", "Anawai Met", "Aniwaniwa Met"],
        },
        "groundwater_names": r"^Well\.+\d+$",
        "licence": "CC BY 4.0; attribute Hawke's Bay Regional Council",
    },
    "marlborough": {
        "region": "Marlborough, Blenheim, Wairau, Awatere",
        "rainfall": ["Rainfall2"],
        "rivers": ["Rivers"],
        "soil": {"measurement": "Soil Moisture"},
        "groundwater": ["Groundwater2"],
        "scoped": True,  # the full list is mostly private water meters
        "name": (r"^(\d+)\s.+$", r"\1"),
        "groundwater_names": r"^\d+$",
        "licence": "Council copyright; personal and non-commercial use",
    },
    "northland": {
        "region": "Northland, Whangarei, Kaipara, Far North",
        "rainfall": ["Rainfall"],
        "rivers": ["Rivers_flows_levels"],
        "soil": ["Climate_soil"],
        "groundwater": ["Groundwater_levels"],
        "hide": r"^\d+[A-Z]\d$",
        "licence": "Council copyright; free for non-commercial use with acknowledgement, commercial use needs permission",
    },
    "tasman": {
        "region": "Tasman, Motueka, Takaka, Golden Bay",
        "rainfall": ["ActiveTDCrainSites"],
        "rivers": ["WebRiverLevel", "ActiveFlowSites"],
        "name": (r"^(GW \d+)\b.*$", r"\1"),
        "hide": r"^WM\b",
        "robots": True,
        "licence": "Council copyright; personal and non-commercial use with acknowledgement",
    },
    "horizons": {
        "region": "Manawatu, Whanganui, Horowhenua, Rangitikei, Tararua, Ruapehu",
        "rainfall": ["Rainfall"],
        "rivers": ["Flow", "River Level"],
        "soil": ["SoilMoisture"],
        "groundwater": ["Groundwater-Telemetered"],
        "scoped": True,
        "hide": r"^ATH-",
        "groundwater_names": r"^(\d+|[HM]DC .+|Te Matai Road .+|Kuku Beach|Saddle Road|Waitarere)$",
        "licence": "Council copyright; personal and business use, no republishing of substantial amounts without consent",
    },
    "gisborne": {
        "region": "Gisborne, Tairawhiti, East Coast, Waipaoa",
        "rainfall": ["GDC_Rainfall"],
        "rivers": ["GDC_RiverLevel"],
        "soil": ["GDC_Soil"],
        "groundwater": ["GDC_SWL_MASL"],
        "scoped": True,
        "name": (r"^.*\b([A-Z]{2,5}\d{3})\b.*$", r"Bore \1"),
        "groundwater_names": r"^Bore ",
        "licence": "Council copyright; non-commercial personal or internal business use, no sale or commercial exploitation",
    },
    "southland": {
        "region": "Southland, Invercargill, Gore, Fiordland",
        "rainfall": ["ODP_Rainfall"],
        "rivers": ["ODP_Flow"],
        "soil": ["ODP_SoilMoisture"],
        "groundwater": {"measurement": "Groundwater"},
        "scoped": True,
        "licence": "Council copyright; non-commercial entities may reproduce with acknowledgement, commercial entities need written consent",
    },
    "westcoast": {
        "region": "West Coast, Buller, Grey, Westland",
        # WebRainfall and WebFlow stopped updating in July and October 2026.
        "rainfall": ["WCRC_PublicLive_RainfallRaw"],
        "rivers": ["WCRC_PublicLive_StageFlowRaw"],
        "rain": "Rainfall (raw)",
        "clock": "mixed",
        "scoped": True,
        "licence": "No data reuse terms found; ask West Coast Regional Council before republishing",
    },
    "taranaki": {
        "region": "Taranaki, New Plymouth, Stratford, Hawera",
        "rainfall": ["WebRainfall"],
        "rivers": ["WebRivers"],
        "soil": ["WebSoil"],
        "scoped": True,
        "licence": "Council copyright; personal, informational and non-commercial use only",
    },
    "nelson": {
        "region": "Nelson city",
        "rainfall": ["rainfall"],
        "rivers": ["water_level"],
        "scoped": True,
        "licence": "Council copyright; personal non-commercial viewing only, reproduction needs written consent",
    },
}

# Collections that hold individual people's or consent holders' water use.
PRIVATE_COLLECTION = re.compile(
    r"landowner|compliance|water ?matters|^WM_|water ?meter|restricted|internal|dailyvolume|venturi", re.IGNORECASE
)
# Measurements that are a pump or meter on someone's take, not the environment.
PRIVATE_MEASUREMENT = re.compile(
    r"meter reading|water meter|pumping|pump flow|abstraction|water take|\bvolumes?\b|manual rate|irrigation season|totali[sz]er", re.IGNORECASE
)
MODELLED = re.compile(r"predict|model|simulat|forecast", re.IGNORECASE)


def key_for(base: str) -> str:
    return next((key for key, (_, url) in COUNCILS.items() if url == base), "gwrc")


def public_name(key: str, name: str | None) -> str | None:
    """The label we may show for a site, or None when it must be withheld."""
    if not name:
        return None
    cfg = CONFIG[key]
    if cfg.get("hide") and re.search(cfg["hide"], name):
        return None
    if cfg.get("name"):
        pattern, replacement = cfg["name"]
        return re.sub(pattern, replacement, name)
    return name
