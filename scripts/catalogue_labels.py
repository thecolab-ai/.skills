"""Shared discovery vocabulary, coverage checks and pack routing."""
import json
from pathlib import Path

LABELS = json.loads((Path(__file__).resolve().parents[1] / "spec/labels.json").read_text(encoding="utf-8"))
REGIONS = LABELS["regions"]
CATEGORIES = LABELS["categories"]
COUNTRIES = LABELS["countries"]
COUNTRY_PACKS = {"public-data", "commercial-web"}


def packs_for(country: str, pack: str) -> list[str]:
    """The first country owns the canonical pack field. Keep specialised packs intact."""
    _, _, kind = pack.partition("-")
    if kind in COUNTRY_PACKS:
        return [f"{code}-{kind}" for code in country.split(",")]
    return [pack]


def check_labels(country: str, region: str, place: str | None, category: str, pack: str) -> None:
    if country not in LABELS["coverage"]:
        raise ValueError(f"unknown thecolab.country: {country}")
    if category not in CATEGORIES:
        raise ValueError(f"unknown thecolab.category: {category}")
    allowed = {key: places for code in country.split(",") for key, places in REGIONS[code].items()}
    regions = region.split(",")
    if region != ("none" if country == "global" else "national"):
        if (len(regions) != len(set(regions)) or not set(regions) <= allowed.keys()
                or any(not set(regions).intersection(REGIONS[code]) for code in country.split(","))):
            raise ValueError(f"thecolab.region {region} does not match {country}")
    if place is not None and place not in allowed.get(region, []):
        raise ValueError(f"thecolab.place {place} does not match {region}")
    if pack != packs_for(country, pack)[0]:
        raise ValueError(f"thecolab.pack {pack} does not match {country}")
