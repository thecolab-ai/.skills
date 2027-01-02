#!/usr/bin/env python3
"""Propose labels for unlabelled skills. --apply writes them and regenerates discovery files."""
import argparse
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

from catalogue_labels import CATEGORIES, LABELS, REGIONS, check_labels, packs_for

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
from skill_metadata import iter_skill_dirs, load_skill

# Existing categories are useful priors. More specific subjects take precedence.
LEGACY = {
    "transport": "transport",
    "travel-and-tourism": "travel tourism travel-safety",
    "government": "government local-government government-policy council statistics",
    "law-and-safety": "legal justice emergency emergencies safety public-safety",
    "health": "health",
    "education": "education",
    "community-and-support": "social-policy community social-services",
    "housing-and-property": "housing property",
    "money-and-business": "finance economics trade business",
    "jobs": "labour employment",
    "energy-water-and-telecoms": "energy utilities telecommunications infrastructure",
    "environment-and-weather": "environment weather recycling geospatial science",
    "farming": "agriculture farming",
    "shopping-and-food": "retail shopping food food-and-fuel",
    "events-arts-and-media": "culture events-and-media events arts music media heritage entertainment books",
    "sport-and-recreation": "sport recreation outdoors",
    "tools": "artifact-and-workflow",
}

# Ordered patterns on the task name, with the description as a fallback for new topics.
SUBJECTS = [
    ("government", "dog-registrations"),
    ("events-arts-and-media", "court-theatre"),
    ("energy-water-and-telecoms", "comcom-telecom|fuel-refined-costs|terminal-gate-prices"),
    ("jobs", "seek-co-nz"),
    ("tools", "dataforseo|colab-course-publisher"),
    ("health", "ambulance|tga-alerts|mental-health|healthpoint|health-consultations|pharmac(?:y|ist)?|podiatrist|psychologist|hpdt|hdc-decisions|hrc-funding|cancer|life-expectancy|vet-premises|healthcert|health-safety-nets"),
    ("law-and-safety", "case-law|legislation|court|crime|corrections|justice|fire-(danger|incidents|permits|stations|attendance|season)|safework|worksafe|recalls|product-safety|legal-aid|sanctions|undertakings|infringements|enforcement|disaster-declarations|ses-|privacy-cases|prosecutions|ipca|workplace-exposure|worker-fatalities|work-injury|mine-safety|name-suppression|tribunal|lawyers|lawyer|scam|victim-support|energy-safety|jp-signing|blue-card|emergency-water|safety-perceptions"),
    ("sport-and-recreation", "sports|sport-|playgrounds|park-facilities|park-amenities|park-booking|dog-(areas|parks)|swimming-pools|pool-(prices|lanes)|splash-palace|fishing-(licences|limits|gear)|spearfishing|recreational-fishing|kidsport|cricket|aflw|audax|a-leagues?|ultra-trail|olympic-pools|ice-stadium|bowls|breakers|chess|club-tournaments|cycling-clubs|disc-golf|equestrian|les-mills|orienteering|rugby|running-events|speedway|super-smash|surfing|triathlon|waka-ama|season-passes|snow-report|walking-tracks|bike-passes|adventure-park|racedays"),
    ("travel-and-tourism", "freedom-camping|campgrounds|park-(fees|passes)|zoo|zealandia|dreamworld|taronga|kaikoura|visitor-(arrivals|spending)|tourism|overseas-travel|nature-tours|sky-tower|bookme|abel-tasman-wilsons|ngawha-springs"),
    ("transport", "akl-ontrack|carjam|parking|ontrack|boating-notices|harbour-directions|road-closure|taic|marine-notices|registered-ships|skydrive|air-chathams|sounds-air|mvr|vehicle-crossing|tongariro-shuttles|water-taxi|go-rentals"),
    ("energy-water-and-telecoms", "broadband|mobile$|prepay-rates|connectivity-map|fuel-stocks|energy-|electricity|boil-water|gas-network|gas-(market|benchmarks|capacity|facilities|flows|linepack|projects|reserves|storage|trades)|solar|power-|market-notices|lng-shipments|interconnector|generator-availability|grid-|renewable-projects|default-(market-)?offer|outages|tiakiwai|water-(fees|use|restrictions|rates|connection|alerts|performance)|wastewater|watercare|hunter-water|lines-companies|gidi-fund|trade-waste|genesis-hydro|lpg4u|kiwigas|petroleum-wells"),
    ("environment-and-weather", "bin-(schedule|items|days|collections)|waste|transfer-stations|recycling|public-trees|indigenous-plants|waterway|regional-parks|safeswim|mfe-data|starkregen|air-pollutant|groundwater|tide-constituents|toxic-algae|environmental-alerts|bird-sounds|lake-depth|resource-consent|notified-consents|doc-nz|osm-|operating-mines|mining-leases"),
    ("education", "nzqa|teacher-register|teachnz|international-students|tertiary-enrolments|early-learning|school-leaver|student-loan-statistics|student-accommodation"),
    ("jobs", "board-vacancies|union-membership|enterprise-agreements|wage-|weekly-earnings|pay-scales|teacher-pay|occupation-income|electrical-(workers|licensing|registration)|plumbing-register|fair-jobs"),
    ("housing-and-property", "builder|building-|complying-development|development-applications|property-|real-estate|lbp-register|lim-fees|pool-inspection|council-da|rapid-number|public-housing|bush-fire-prone|land-zoning"),
    ("farming", "orchard-area|irrigated-land|irrigation|pesticide-entry"),
    ("community-and-support", "cab-|volunteer|age-pension|jobseeker|rent-assistance|youth-allowance|family-tax-benefit|child-care-subsidy|parental-leave|austudy|pension-limits|deprivation|hardship|working-for-families|find-a-feed|community-halls|hall-hire|public-toilets|beach-wheelchairs|dog-adoptions|skids|concessions|refugee-family|cemetery-hours|charities-services|charity-register|class4-grants|public-trust-grants"),
    ("shopping-and-food", "fuelcheck|fuelwatch|myfuel|caltex|waitomo-fuel|2-cheap-cars|dimples|legacy-aquatics|farmers-market|inner-west-food|trademe|first-table|food-inspections|night-markets|community-grocer|food-trucks|salamanca-market|eat-safe"),
    ("events-arts-and-media", "film-ratings|library|libraries|bookbus|festival|arts-|heritage|media-audiences|venue-capacity|bendigo-shows|tivoli|comedy-|market-events|auslan-events|vision-events|bluesky"),
    ("money-and-business", "abn-|business-|company-|companies-office|nzbn|fma-|insolvenc|insurers|austrac|super-fund|superstream|financial-services|trade-marks|services-trade|overseas-trade|design-register|dgr-register|wagering-register|industry-benchmarks|research-development|net-worth|taxable-income|inflation|living-cost|household-spending|postcode-income|state-accounts|home-loan|kiwisaver|iponz|takeovers|excise|merger-review|banned-directors|bankruptcy|noncompany-register"),
    ("government", "stats-nz|statsnz|abs-indicators|invoices|tenders|austender|grantconnect|data-catalogue|govt-nz|local-government|baby-names|ade-changes|ai-policy|comcom|grants|ogc-records|linz-data|pet-registrations|resolutions"),
]
SUBJECTS = [(category, re.compile(r"(?:^|-)(?:" + pattern + r")(?:(?<=-)|(?=-|$))"))
            for category, pattern in SUBJECTS]

# Reviewed scopes where the publisher, example query or short name is misleading.
SCOPES = {
    "global": "belib-ev-live berlin-starkregen-wfs bkg-starkregen-wms dft-pedal-cycle-factsheet paris-road-counters us-ntd-safety open-food-facts osm-notes pptx video-reels thecolab-brand colab-course-publisher dataforseo",
    "nz,au": "au-cycling-events au-nrl-ladder nz-breakers bunnings au-energy-rating au-mister-minit au-nz-a-league-fixtures au-nz-a-leagues au-nz-aurora au-nz-fireballs au-nz-netball-rankings au-passport-fees-nz kmart nz-on-screen-rentals nz-rugby-fixtures petrolmate-nz-au",
    "northland,waikato,bay-of-plenty,hawkes-bay,manawatu-whanganui,wellington,canterbury,otago,southland": "nz-council-meetings",
    "northland,waikato,bay-of-plenty,gisborne,hawkes-bay,manawatu-whanganui,wellington,canterbury,otago,southland": "nz-bin-days",
    "northland,auckland,waikato,gisborne,hawkes-bay,manawatu-whanganui,wellington,nelson,tasman,canterbury,otago": "nz-utility-outages",
    "northland,auckland,waikato,bay-of-plenty,hawkes-bay,taranaki,manawatu-whanganui,wellington,nelson,tasman,canterbury,otago": "nz-council",
    "far-north": "northland-waitangi northland-fullers-tours northland-ferries northland-ngawha-springs",
    "kaipara": "northland-kai-iwi-lakes",
    "whangarei": "northland-shipping",
    "canterbury,manawatu-whanganui": "nz-boil-water-notices",
    "wellington,marlborough,nelson": "nz-sounds-air",
    "canterbury,west-coast,nelson,wellington,marlborough,manawatu-whanganui": "nz-originair",
    "nz": "nz-adoption-court-statistics nz-legal-aid-statistics nz-solar-estimate nz-tide-constituents nz-road-safety-reports nz-social-housing-build-pipeline rental-bond-nz mbie-jobs-online-nz linz-tide-gauges-nz akahu-personal nzx milk-price-forecast-nz nz-arcgis nz-traffic-counts nz-traffic-delay nz-waitomo-fuel nz-airport-visitor-arrivals nz-cinemas nz-research-development nz-services-trade nz-visitor-arrivals nz-data-catalogue nz-ogc-records nz-local-government-data",
    "au": "au-southern-oscillation au-organ-donation au-food-recalls au-gas-storage au-services-trade au-smartraveller au-statewide-appliance-spares au-westpac-products au-lotto-results au-cocos-ferry anu-jobs",
    "nsw,vic,qld,sa,act": "au-auction-results",
    "nsw,vic,qld,sa,wa": "au-council-grants",
    "nsw,vic": "au-council-meetings au-library-catalogues",
    "nsw,qld,sa": "au-default-market-offer au-gas-market",
    "qld,sa": "au-drakes au-gas-benchmarks au-gas-trades",
    "qld,nsw": "au-fresh-and-save",
    "nsw,vic,qld": "au-hanaromart au-grain-receivals",
    "nsw,vic,qld,sa,tas,act": "au-energy-plans au-vinnies-shops",
    "vic": "au-ferguson-plarre",
    "sa,nsw": "sa-foodland",
    "gladstone": "au-lng-shipments",
    "nsw,vic,qld,sa,tas": "au-electricity au-electricity-history au-generator-availability au-grid-emissions au-interconnector-flows au-market-notices au-power-generation au-power-reserves au-rooftop-solar",
    "auckland,wellington,marlborough": "nz-ferries",
    "auckland,wellington,manawatu-whanganui": "nz-massey-accommodation",
    "nsw,act": "act-vehicle-inspections au-find-a-feed nsw-uac-offer-rounds",
    "vic,wa": "au-ple-computers au-timbecon",
    "vic,tas": "au-skybus-fares au-skybus-timetables au-spirit-of-tasmania au-sharp-airlines",
    "nsw,tas": "au-sydney-hobart",
    "qld,nt": "au-sea-swift",
    "sydney": "nsw-tolls",
    "canberra": "act-parking-fines act-school-zones act-water-quality act-water-samples act-public-facilities act-air-quality act-bin-collections act-myway-fares act-parking-fees act-park-and-ride act-transport-alerts act-public-transport-stops act-planned-closures act-sports-fields act-waiting-times",
    "nt": "darwin-river-dam",
    "qld": "qld-gold-coast-townsville-flights",
    "tasman": "abel-tasman-wilsons nz-abel-tasman-water-taxi",
    "southland": "fiordland-doubtful-sound stewart-island-ferry",
    "southland,otago": "fiordland-tracknet fiordland-southern-discoveries milford-sound-mitre-peak",
    "auckland": "auckland-dam-levels akl-ontrack akl-housing-capacity at-transport nz-ridereport nz-onehunga-stationery-packs gns-auckland-geology",
    "auckland,bay-of-plenty,marlborough,southland": "port-of-auckland",
    "auckland,canterbury,taranaki,otago,wellington": "property-rates-nz",
    "northland,auckland,waikato,bay-of-plenty,wellington,canterbury,west-coast,otago": "nz-haka-house",
    "auckland,otago,bay-of-plenty": "akl-rainfall",
    "auckland,wellington": "akl-transport-performance nz-unity-books",
    "auckland,northland": "auckland-northland-cinemas auckland-northland-clm-prices",
    "auckland,waikato,northland": "nz-explore-ferries",
    "auckland,waikato,northland,bay-of-plenty": "nz-barrier-air-baggage",
    "auckland,wellington,canterbury": "nz-airport-capital-projects nz-airport-service-disclosures",
    "auckland,wellington,canterbury,otago": "nz-airports",
    "auckland,canterbury,wellington,bay-of-plenty,otago,manawatu-whanganui": "flamingo-gbfs",
    "auckland,wellington,canterbury,waikato,otago,bay-of-plenty": "nz-libraries",
    "auckland,wellington,canterbury,taranaki,manawatu-whanganui,waikato,bay-of-plenty": "nz-district-plan",
    "auckland,wellington,canterbury,waikato,bay-of-plenty,hawkes-bay,taranaki,nelson,tasman,northland,otago": "gtfs-nz",
    "northland,gisborne,hawkes-bay,taranaki,manawatu-whanganui,wellington,nelson,tasman,marlborough,west-coast,southland": "gwrc-hilltop-nz",
    "wellington": "nz-fringe-festival nz-te-papa-exhibitions",
    "wellington/region": "kapiti-island-nature-tours tiakiwai-water-nz wcc-arcgis-nz wremo-nz nz-buses nz-trains wellington-dental-hubs wellington-water-restrictions nz-greater-wellington-meetings nz-emergency-water-sites nz-wellington-wastewater-plant-performance nz-wellington-water-projects nz-wellington-harbour-directions",
    "porirua": "mana-travel-vaccine-prices",
    "wellington,manawatu-whanganui": "midcentral-gp-fees kapiti-whanganui-airport-parking nz-local-election-results",
    "wellington,bay-of-plenty": "nz-emergency-hubs",
    "waikato,wellington": "nz-waikato-wellington-jobs",
    "waikato,bay-of-plenty": "hamilton-tauranga-parking nz-pathlab nz-waikato-papers",
    "waikato": "nz-iawai-water-alerts",
    "bay-of-plenty": "nz-motiti-protection-areas",
    "hamilton": "waikato-hall-fees nz-frankton-saleyards",
    "matamata": "nz-hobbiton-tours",
    "waitomo": "nz-waitomo-caves",
    "new-plymouth": "nz-carefirst-gp-fees",
    "stratford": "nz-itm-stratford",
    "winton": "nz-ab-lime",
    "christchurch": "nz-air-force-museum-aircraft canterbury-university-dates lyttelton-island-ferries",
    "canterbury": "canterbury-southern-woods hanmer-connection akaroa-french-connection nz-ara-programmes",
    "lincoln": "nz-gill-brothers",
    "methven": "nz-mt-hutt-season-passes",
    "wanaka": "nz-bike-glendhu",
    "lake-hawea": "hawea-campsite-rates",
    "dunedin": "otago-farmers-market",
    "otago": "nz-southern-notified-consents",
    "queenstown-lakes": "queenstown-info-track nz-queenstown-trail-segments",
    "manawatu-whanganui": "nz-horizons-observed-flooding",
    "ruapehu": "nz-turoa-snow-report nz-whakapapa-report nz-tukino-snow-report nz-tongariro-shuttles",
    "chatham-islands": "nz-chatham-water-samples",
    "nelson,tasman": "golden-bay-bus nelson-tasman-bus-fares nelson-tasman-road-closures nelson-tasman-gp-enrolments nelson-tasman-cycle-trails",
    "nelson,marlborough": "nelson-marlborough-airport-parking",
    "nelson,waikato,bay-of-plenty,manawatu-whanganui,hawkes-bay,otago": "nz-council-grants",
    "west-coast,tasman,nelson,wellington": "nz-golden-bay-air",
    "west-coast,tasman": "west-coast-old-ghost-road",
    "tasman,nelson,marlborough,west-coast,canterbury,otago,southland": "south-island-iqp nz-south-island-waves",
    "hawkes-bay,gisborne": "nz-east-coast-airport-parking",
    "hawkes-bay,otago": "nz-summerfruit-season-reports",
    "auckland,otago": "nz-resident-parking-permits nz-skydrive",
    "otago,bay-of-plenty": "nz-skyline-hours",
    "otago,west-coast,wellington": "nz-council-alerts",
    "canterbury,wellington": "nz-street-trees",
    "canterbury,otago": "nz-park-bbqs nz-linz-camping-areas",
    "canterbury,gisborne": "nz-tsunami-route-records",
    "canterbury,marlborough,northland": "nz-sports-ground-status nz-rapid-number-fees",
    "canterbury,waikato": "nz-water-connection-fees nz-mobile-trading-fees",
    "canterbury,otago,waikato": "nz-library-fees",
    "canterbury,otago,waikato,manawatu-whanganui": "nz-road-closure-fees",
    "canterbury,otago,manawatu-whanganui,wellington": "nz-vehicle-crossing-fees",
    "canterbury,otago,manawatu-whanganui,gisborne": "nz-local-road-closures",
    "canterbury,manawatu-whanganui,wellington": "nz-hall-hire-fees",
    "canterbury,hawkes-bay,manawatu-whanganui,wellington,gisborne": "nz-irrigation-restrictions",
    "waikato,bay-of-plenty,canterbury,northland": "nz-water-takes",
    "waikato,hawkes-bay,canterbury,manawatu-whanganui": "nz-genesis-hydro",
    "waikato,wellington,tasman": "nz-rates-due-dates",
    "waikato,bay-of-plenty,manawatu-whanganui": "nz-trade-waste-fees",
    "waikato,bay-of-plenty,manawatu-whanganui,wellington": "nz-cemetery-hours",
    "waikato,bay-of-plenty,otago,manawatu-whanganui,northland": "nz-noise-control",
    "auckland,waikato,bay-of-plenty": "nz-recreational-fishing-zones",
    "tasman,canterbury,bay-of-plenty": "nz-property-file-fees",
    "northland,tasman": "nz-metered-water-rates",
    "northland,wellington,bay-of-plenty": "nz-beach-dog-rules",
    "northland,wellington,tasman": "nz-dog-impound-fees nz-pool-inspection-fees",
    "northland,manawatu-whanganui": "nz-alcohol-licence-fees nz-building-consent-fees nz-council-consultations nz-resource-consent-fees",
    "northland,manawatu-whanganui,wellington": "nz-dog-registration-fees nz-lim-fees",
    "northland,manawatu-whanganui,tasman": "nz-food-registration-fees nz-waste-disposal-fees",
    "bay-of-plenty,manawatu-whanganui": "nz-beach-wheelchairs",
}
REVIEWED = {name: scope for scope, names in SCOPES.items() for name in names.split()}

STATES = {name.lower().replace(" ", "-"): code for code, name in LABELS["state_names"].items()}
ALIASES = {"akl": "auckland", "kapiti": "kapiti-coast", "coromandel": "thames-coromandel",
           "chatham": "chatham-islands", **STATES}
PLACES = {place: region for regions in REGIONS.values() for region, places in regions.items() for place in places}
REGION_COUNTRY = {region: code for code, regions in REGIONS.items() for region in regions}


def slug(value):
    value = re.sub(r"(?i)(australia|zealand|auckland|wellington|christchurch|hamilton|canterbury|otago|nelson|brisbane|sydney|melbourne|perth|queensland|tasmania|victoria)[’']s\b", r"\1", value)
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub("[^a-z0-9]+", "-", ascii_text.lower().replace("'", "")).strip("-")


def geography(name, description, owner, hosts):
    if name in REVIEWED:
        scope = REVIEWED[name]
        if scope in {"au", "nz", "nz,au", "global"}:
            return scope, "none" if scope == "global" else "national", None, False
        place = scope if scope in PLACES else None
        region = PLACES.get(scope, scope.split("/")[0])
        return REGION_COUNTRY[region.split(",")[0]], region, place, False

    text = "-" + slug(description + " " + owner) + "-"
    text = text.replace("-western-australian-", "-western-australia-").replace("-south-australian-", "-south-australia-")
    topic = "-" + name + "-"
    domains = {host.split(".")[-1] for host in hosts}
    evidence = {code for code in ("nz", "au") if code in domains or f"-{code}-" in text}
    if "-new-zealand-" in text or "-aotearoa-" in text:
        evidence.add("nz")
    if "-australia-" in text or "-australian-" in text:
        evidence.add("au")
    matches = set()
    for key in (*REGION_COUNTRY, *PLACES, *ALIASES):
        token = f"-{key}-"
        if token in text or (len(key) <= 3 and any(f".{key}.gov.au" in h for h in hosts)):
            matches.add(ALIASES.get(key, key))
    supported = {key for key in matches if f"-{key}-" in topic or
                 any(v == key and f"-{k}-" in topic for k, v in ALIASES.items())}
    regions = {PLACES.get(k, k) for k in supported}
    if len(regions) == 1:
        region = regions.pop()
        country = REGION_COUNTRY[region]
        places = [k for k in supported if k in PLACES]
        place = places[0] if len(places) == 1 else None
        uncertain = (bool(evidence - {country}) or
                     any(PLACES.get(k, k) != region for k in matches))
        return country, region, place, uncertain

    # A national provider can publish a local dataset. Ignore places used in examples.
    slug_scope = "-" + slug(re.split(r"[.?!]|\bUse for\b", description)[0]) + "-"
    if not supported and len(matches) == 1:
        key = next(iter(matches))
        region = PLACES.get(key, key)
        code = REGION_COUNTRY[region]
        if (not evidence or evidence == {code}):
            if key in PLACES and re.search(rf"-(?:in|for|at)-{key}-", slug_scope):
                return code, region, key, True
    country = next(iter(evidence)) if len(evidence) == 1 else "global"
    if len(evidence) > 1:
        country = "nz,au"
    hint = {code for code in ("nz", "au") if f"-{code}-" in topic}
    limited = re.search(r"\b\d+ (?:locations|councils|cities|ports|regions)\b", description, re.I)
    uncertain = bool(matches or len(evidence) != 1 or hint - evidence or limited)
    return country, "none" if country == "global" else "national", None, uncertain


def propose(name, description, metadata):
    hosts = [urlparse(metadata["thecolab.source_url"]).hostname, *metadata["thecolab.allowed_domains"].split(",")]
    country, region, place, review = geography(name, description, metadata["thecolab.source_owner"], hosts)
    old = metadata.get("thecolab.category", "").lower()
    # Classify the action, even when the legacy sector describes the product.
    if re.search(r"food relief|food pantr|community meals?", description, re.I):
        category = "community-and-support"
    elif old in {"farming", "property", "shopping", "retail"} and re.search(
            r"\bSKUs?\b|sold.out|online availability|stock and season|catalogue prices|variant options", description, re.I):
        category = "shopping-and-food"
    else:
        category = next((key for key, pattern in SUBJECTS if pattern.search(name)), None)
    if not category:
        category = next((key for key, words in LEGACY.items() if old in words.split()), None)
    if not category:
        category = old if old in CATEGORIES else next(
            (key for key, pattern in SUBJECTS if pattern.search(slug(description))), "government")
        review = True
    pack = packs_for(country, metadata["thecolab.pack"])[0]
    return dict(country=country, region=region, place=place, category=category, pack=pack), review


def rewrite(raw, labels):
    header, separator, body = raw.partition(b"\n---")
    newline = b"\r\n" if b"\r\n" in header else b"\n"
    fields = newline.join(f'  thecolab.{k}: "{v}"'.encode() for k, v in labels.items() if v and k != "pack")
    for key, value in (("category", fields), ("pack", f'  thecolab.pack: "{labels["pack"]}"'.encode())):
        header, count = re.subn(rb"(?m)^  thecolab\." + key.encode() + rb":[^\r\n]*", value, header)
        if count != 1:
            raise ValueError(f"expected exactly one {key} line")
    return header + separator + body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    for folder in iter_skill_dirs(ROOT):
        doc = load_skill(folder)
        if "thecolab.country" in doc.metadata:
            continue
        labels, review = propose(folder.name, doc.fields["description"], doc.metadata)
        print("REVIEW" if review else "proposed", folder.name, *labels.values(), sep="\t")
        if args.apply:
            check_labels(**labels)
            doc.path.write_bytes(rewrite(doc.path.read_bytes(), labels))
    if args.apply:
        import generate_catalogue
        return generate_catalogue.main([])


if __name__ == "__main__":
    raise SystemExit(main())
