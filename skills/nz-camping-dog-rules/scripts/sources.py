"""Map layers for nz-camping-dog-rules. Every entry was checked live on 2026-12-22."""
from __future__ import annotations

from typing import Any

BOUNDARIES = "https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/Territorial_Authority_Local_Board_2026/FeatureServer/0"
CHECKED = "2026-12-22"

# name, rule: the council's own wording. details: other council fields returned as text.
# dates: council date fields. keep: values of a status field that mean the rule is in force.
# map_check: how the map compared with the bylaw in force on CHECKED.
CAMPING: dict[str, dict[str, Any]] = {
    "Christchurch City": {
        "url": "https://gis.ccc.govt.nz/server/rest/services/OpenData/Regulatory/FeatureServer/5",
        "name": "LocationName", "rule": "Classification",
        "details": {"ClassificationDescription": "rule text", "LocationDescription": "area description", "ServiceStatus": "status"},
        "dates": {"LastEditDate": "last edited"}, "keep": ("ServiceStatus", ["Effective"]),
        "bylaw": ("Freedom Camping Bylaw 2021", "https://ccc.govt.nz/freedom-camping-bylaw"),
        "map_check": ("no_conflict_found", "The council's bylaw page lists the 2021 bylaw, amended November 2023."),
    },
    "Taupo District": {
        "url": "https://services7.arcgis.com/S7DHOirgbYgdtrbR/arcgis/rest/services/freedom_camping_area/FeatureServer/0",
        "name": "Site_Name", "rule": "Status", "details": {}, "dates": {"record_edited_date": "last edited"},
        "bylaw": ("Freedom Camping Bylaw 2023", "https://www.taupodc.govt.nz/recreation/freedom-camping"),
        "map_check": ("may_be_out_of_date", "The map's description still names the 2017 bylaw, which the 2023 bylaw replaced, although the map was edited in December 2026."),
        "notes": ["The map says only 'Open' or 'Prohibited'. Limits such as self-containment and length of stay are in the bylaw."],
    },
    "Hurunui District": {
        "url": "https://services.arcgis.com/yz3Bly07x1dczMks/arcgis/rest/services/Freedom_Camping_Areas_Pro_Public_View/FeatureServer/0",
        "name": "Location_Description", "rule": "Restriction",
        "details": {"Description": "rule text", "Reference": "bylaw reference"}, "dates": {}, "link": "Link",
        "bylaw": ("Freedom Camping Bylaw 2018, amended 2025", "https://www.hurunui.govt.nz/repository/libraries/id:23wyoavbi17q9ssstcjd/hierarchy/Support_Services/Policies/Freedom%20Camping/Amended%20Freedom%20Camping%20Bylaw%202025.pdf"),
        "map_check": ("no_conflict_found", "The map links to the amended 2025 bylaw."),
    },
    "Gisborne District": {
        "url": "https://services7.arcgis.com/8G10QCd84QpdcTJ9/arcgis/rest/services/Tairawhiti_Freedom_Camping_Areas/FeatureServer/0",
        "name": "Name", "rule": "Class", "details": {"Details": "rule text", "Comments": "comments"}, "dates": {},
        "bylaw": ("Tairāwhiti Freedom Camping Bylaw 2021", "https://www.gdc.govt.nz/council/plans-policies-and-bylaws/bylaws/tairawhiti-freedom-camping-bylaw-2021"),
        "licence": "CC BY 4.0 (stated on the layer)",
        "map_check": ("may_be_out_of_date", "An amendment removed some areas from the bylaw. Check the area is still in its schedules."),
    },
    "Waitaki District": {
        "url": "https://services6.arcgis.com/18uRagbQ26OU6noY/arcgis/rest/services/PolicyandBylaws/FeatureServer/3",
        "name": "Area", "rule": "Status", "details": {"Notes": "council note"},
        "dates": {"DateEffective": "effective"}, "removed": "DateRemoved", "keep": ("Status", ["PROHIBITED", "RESTRICTED"]),
        "bylaw": ("Freedom Camping Bylaw 2021", "https://www.waitaki.govt.nz/Council/Council-Documents/Policies-and-Bylaws"),
        "licence": "CC BY-SA 4.0 (stated on the layer)",
        "map_check": ("may_be_out_of_date", "Some areas on the map still carry notes that call them proposed."),
    },
}

DOC = {
    "url": "https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/DOC_FreedomCampingSites/FeatureServer/0",
    "name": "Name", "rule": "Site_Category_Type",
    "details": {"Condition_1": "condition 1", "Condition_2": "condition 2", "Condition_3": "condition 3", "Condition_4": "condition 4", "Notice_Number": "notice number", "Status": "status"},
    "dates": {"Action_Date": "action date"}, "keep": ("Status", ["Current"]),
    "bylaw": ("DOC freedom camping rules", "https://www.doc.govt.nz/freedomcamping"),
    "licence": "DOC disclaimer only; no reuse licence stated on the layer",
    "map_check": ("no_conflict_found", "The layer was edited in December 2026."),
    "notes": ["DOC says camping is also banned in its scenic and recreation reserves unless a site is provided, and that not every such place has a sign. This map may not show them all.", "The map does not say whether this point is on public conservation land."],
}

DOGS: dict[str, dict[str, Any]] = {
    "Christchurch City": {
        "url": "https://gis.ccc.govt.nz/server/rest/services/OpenData/Regulatory/FeatureServer/4",
        "name": "SiteName", "rule": "ImposedControl",
        "details": {"RestrictionDescription": "rule text", "Regulation": "bylaw cited", "ServiceStatus": "status"},
        "dates": {"EffectiveFromDate": "effective from", "LastEditDate": "last edited"},
        "removed": "RepealDate", "keep": ("ServiceStatus", ["In Effect"]),
        "replaced": ("Regulation", "Dog Control Policy and Bylaw 2016"),
        "bylaw": ("Dog Control Policy and Bylaw 2025", "https://ccc.govt.nz/the-council/plans-strategies-policies-and-bylaws/bylaws/"),
        "map_check": ("may_be_out_of_date", "The map mixes areas that cite the 2025 bylaw with areas that cite the 2016 bylaw it replaced."),
    },
    "Taupo District": {
        "url": "https://services7.arcgis.com/S7DHOirgbYgdtrbR/arcgis/rest/services/Dog_Control_Bylaw/FeatureServer/0",
        "name": "Location", "rule": "Schedule",
        # Wording from the layer's own description.
        "rule_words": {"1": "Areas where dogs are prohibited (First schedule)", "2": "Dog exercise areas (Second schedule)"},
        "details": {"Schedule": "schedule item", "When_": "when", "Status": "status"},
        "dates": {"FromDate": "from", "ToDate": "to"}, "keep": ("Status", ["Current"]),
        "bylaw": ("Control of Dogs Bylaw 2021", "https://www.taupodc.govt.nz/repository/libraries/id:25026fn3317q9slqygym/hierarchy/Rules-regulations-and-licences/Bylaws/TDC%20Control%20of%20Dogs%20Bylaw%202021.pdf"),
        "licence": "CC BY 4.0 (stated on the layer)",
        "map_check": ("no_conflict_found", "The map and the published bylaw are both dated 2021."),
    },
    "Palmerston North City": {
        "url": "https://services.arcgis.com/Fv0Tvc98QEDvQyjL/arcgis/rest/services/PARKS_DOG_AREAS/FeatureServer/0",
        "name": "RESERVE_NAME", "rule": "DOG_CONTROL", "details": {}, "dates": {},
        "bylaw": ("Dog Control Bylaw 2024", "https://www.pncc.govt.nz/Participate-Palmy/Public-notices/Adoption-of-the-Palmerston-North-Animals-and-Bees-Bylaw-2024-the-Palmerston-North-Dog-Control-Policy-2024-and-the-Palmerston-North-Dog-Control-Bylaw-2024"),
        "licence": "CC BY 4.0, subject to the council's terms (stated on the layer)",
        "map_check": ("no_conflict_found", "The council updates the map daily."),
    },
    "Whakatane District": {
        "url": "https://services7.arcgis.com/j6iZKHlCHnF3lABj/arcgis/rest/services/Dog_Control_Areas/FeatureServer/0",
        "name": "ParkName", "rule": "Status", "details": {"Condition": "condition", "Town": "town"}, "dates": {},
        "bylaw": ("Dog Control Bylaw (reviewed 2026)", "https://www.whakatane.govt.nz/node/5058"),
        "map_check": ("may_be_out_of_date", "The map follows the council's 2025/2026 bylaw review. This skill could not confirm that the reviewed bylaw is in force."),
    },
    "Hamilton City": {
        "url": "https://services1.arcgis.com/R6s0QqCMQdwKY6yp/arcgis/rest/services/Dogparks2024/FeatureServer/0",
        "name": "Name", "rule": "Status2024",
        "details": {"DesignatedTime": "times", "Weekday": "weekday", "Weekend": "weekend", "Notes": "council note", "Status": "status"}, "dates": {},
        "bylaw": ("Dog Control Bylaw 2015, amended 2025", "https://storage.googleapis.com/hccproduction-web-assets/public/Uploads/Documents/Bylaws/Dog-Control-Bylaw-2015-amended-2025-Final.pdf"),
        "map_check": ("may_be_out_of_date", "The map was last edited in February 2025, before the amended bylaw took effect on 1 July 2025."),
    },
    "Waitaki District": {
        "url": "https://services6.arcgis.com/18uRagbQ26OU6noY/arcgis/rest/services/PolicyandBylaws/FeatureServer/2",
        "name": None, "rule": "Area_Type", "details": {"Proviso": "council note"}, "dates": {},
        "bylaw": ("Dog Control Bylaw 2024", "https://www.waitaki.govt.nz/Council/Council-Documents/Policies-and-Bylaws"),
        "licence": "CC BY-SA 4.0 (stated on the layer)",
        "map_check": ("no_conflict_found", "The layer is titled Dog Control Bylaw (2024)."),
    },
    "Waipa District": {
        "url": "https://services9.arcgis.com/OsxSXqmTWVTZQ9ie/arcgis/rest/services/Waip%C4%81_District_Council__Animal_Exercise_Areas/FeatureServer/0",
        "name": "Location", "rule": "Category", "details": {"Locality": "town"}, "dates": {},
        "bylaw": ("Dog Control Bylaw 2023", "https://www.waipadc.govt.nz/our-services/animals/dog-control/dog-exercise-areas"),
        "licence": "CC BY 4.0 (stated on the layer)",
        "map_check": ("no_conflict_found", "The layer describes the 2023 bylaw."),
    },
    "Far North District": {
        "url": "https://services5.arcgis.com/H4FlrMy6xTBd6Ywx/arcgis/rest/services/DogManagementAreas_2018_FNDC/FeatureServer/0",
        "name": "Location", "rule": "DogAccess", "details": {"Description": "area description"}, "dates": {"Operative": "operative"},
        "bylaw": ("Dog Management Policy and Bylaw 2018", "https://www.fndc.govt.nz/__data/assets/pdf_file/0012/5034/dog-management-policy-2018.pdf"),
        "licence": "CC BY 4.0 (stated on the layer)",
        "map_check": ("no_conflict_found", "A council bylaw of August 2025 still names the 2018 dog rules as current."),
    },
    "Ashburton District": {
        "url": "https://gis.adc.govt.nz/server/rest/services/Dog_Control_Bylaw_Areas/FeatureServer/1",
        "name": "Name", "rule": "TypeofArea", "details": {"Rules": "rule text", "Location": "town"}, "dates": {}, "link": "Bylaw_link",
        "bylaw": ("Dog Control Bylaw, 2026 amendment", "https://www.ashburtondc.govt.nz/services/dogs-and-animals/where-can-i-exercise-my-dog"),
        "map_check": ("no_conflict_found", "The map links to the 2026 amendment."),
        "notes": ["The council's page also bans dogs from cemeteries, sports playing surfaces, playgrounds, boat ramps and council buildings, whether mapped or not."],
    },
    "Waimakariri District": {
        "url": "https://gisservices.waimakariri.govt.nz/arcgis/rest/services/Community_Facilities/Dog_Control_Areas/MapServer/2",
        "name": "ParkName", "rule": "Type", "details": {}, "dates": {"Data_Update": "data updated"},
        "bylaw": ("Dog Control Bylaw 2019, schedule amended 2023", "https://www.waimakariri.govt.nz/council/documents-bylaws-plans/bylaws"),
        "licence": "CC BY 3.0 NZ (stated on the layer)",
        "map_check": ("may_be_out_of_date", "Almost every mapped area is dated November 2021, before the 2023 change to the bylaw's schedule."),
    },
    "Gisborne District": {
        "url": "https://services7.arcgis.com/8G10QCd84QpdcTJ9/arcgis/rest/services/Dog_Exercise_Areas/FeatureServer/2",
        "name": "NAME", "rule": "STATUS", "details": {}, "dates": {},
        "bylaw": ("Tairāwhiti Dog Control Bylaw 2023", "https://www.gdc.govt.nz/__data/assets/pdf_file/0030/55938/Tairawhiti-Dog-Control-Bylaw-2023.pdf"),
        "licence": "CC BY 4.0 (stated on the layer)",
        "map_check": ("no_conflict_found", "The layer describes the 2023 bylaw."),
    },
}
