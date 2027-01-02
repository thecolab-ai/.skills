#!/usr/bin/env python3
"""Generate skills.json, trust-pack manifests, and browse pages and README counts."""

from __future__ import annotations

import argparse
import json
import re
import sys
import textwrap
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "lib"))

from catalogue_labels import CATEGORIES, COUNTRIES, LABELS, REGIONS, check_labels, packs_for
from skill_metadata import PACKS, iter_skill_dirs, load_skill, split_csv  # noqa: E402


PACK_DESCRIPTIONS = {
    "nz-public-data": "Public, read-only New Zealand data and public-interest sources.",
    "au-public-data": "Public, read-only Australian data and public-interest sources.",
    "global-public-data": "Public, read-only sources outside New Zealand and Australia.",
    "au-commercial-web": "Read-only public Australian commercial websites and market surfaces.",
    "nz-commercial-web": "Read-only public commercial websites and market surfaces.",
    "nz-personal-data": "User-authorised personal data with runtime credentials and no live personal CI fixtures.",
    "thecolab-internal": "TheColab-specific documentation and operational workflows.",
    "artifact-tools": "Local artifact creation and editing with declared filesystem writes.",
    "paid-data-connectors": "Providers that require paid credentials or consume credits.",
}


def records() -> list[dict[str, object]]:
    output: list[dict[str, object]] = []
    for skill_dir in iter_skill_dirs(REPO_ROOT):
        document = load_skill(skill_dir)
        metadata = document.metadata
        labels = {key: metadata.get("thecolab." + key) for key in ("country", "region", "place")}
        check_labels(**labels, category=metadata["thecolab.category"], pack=metadata["thecolab.pack"])
        public_profile = None
        if metadata.get("thecolab.public_pack"):
            required_public = (
                "thecolab.public_commands",
                "thecolab.public_description",
                "thecolab.public_access_mode",
                "thecolab.public_health",
                "thecolab.public_risk",
                "thecolab.public_allowed_domains",
            )
            missing = [key for key in required_public if not metadata.get(key)]
            if missing:
                raise ValueError(
                    f"{skill_dir.name}: public profile is missing {', '.join(missing)}"
                )
            public_pack = metadata["thecolab.public_pack"]
            if public_pack not in PACKS or public_pack == metadata["thecolab.pack"]:
                raise ValueError(
                    f"{skill_dir.name}: public profile must name a distinct known pack"
                )
            public_profile = {
                "pack": public_pack,
                "description": metadata["thecolab.public_description"],
                "auth": "none",
                "access_mode": metadata["thecolab.public_access_mode"],
                "data_class": "public",
                "writes": False,
                "browser": False,
                "risk": metadata["thecolab.public_risk"],
                "health": metadata["thecolab.public_health"],
                "allowed_commands": split_csv(metadata["thecolab.public_commands"]),
                "allowed_domains": split_csv(metadata["thecolab.public_allowed_domains"]),
            }
        output.append(
            {
                "name": document.fields["name"],
                "description": document.fields["description"],
                "path": f"skills/{skill_dir.name}",
                **labels,
                "category": metadata["thecolab.category"],
                "source_owner": metadata["thecolab.source_owner"],
                "source_type": metadata["thecolab.source_type"],
                "source_url": metadata["thecolab.source_url"],
                "auth": metadata["thecolab.auth"],
                "access_mode": metadata["thecolab.access_mode"],
                "data_class": metadata["thecolab.data_class"],
                "writes": metadata["thecolab.writes"] == "true",
                "browser": metadata["thecolab.browser"] == "true",
                "risk": metadata["thecolab.risk"],
                "cache_ttl": metadata["thecolab.cache_ttl"],
                "schema_version": metadata["thecolab.schema_version"],
                "skill_type": metadata["thecolab.skill_type"],
                "pack": metadata["thecolab.pack"],
                "allowed_domains": [item for item in metadata["thecolab.allowed_domains"].split(",") if item],
                "last_verified": metadata["thecolab.last_verified"],
                "health": metadata["thecolab.health"],
                "maintainer": metadata["thecolab.maintainer"],
                **({"mutations": metadata["thecolab.mutations"].split(",")} if metadata.get("thecolab.mutations") else {}),
                **({"local_output": metadata["thecolab.local_output"].split(",")} if metadata.get("thecolab.local_output") else {}),
                **({"public_profile": public_profile} if public_profile else {}),
            }
        )
    return output


def encode(payload: object) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=False) + "\n"


BROWSE = REPO_ROOT / "docs" / "browse"
MARKER = "<!-- Generated by scripts/generate_catalogue.py -->"
PAGE_SIZE = 150


def title(slug):
    if slug in REGIONS["au"]:
        return f'{LABELS["state_names"][slug]} ({slug.upper()})'
    if slug in REGIONS["nz"]:
        return LABELS["region_names"].get(slug, slug.replace("-", " ").title())
    return slug.replace("-", " ").capitalize().replace("Energy water", "Energy, water").replace("Events arts", "Events, arts")


def by_country(catalogue, country):
    return [r for r in catalogue if country in r["country"].split(",")]


def count_table(catalogue, prefix):
    countries = {c: by_country(catalogue, c) for c in COUNTRIES}
    headings = [f"[{label}]({prefix}{c}.md)" for c, label in COUNTRIES.items()]
    rows = [
        f"Browse **{len(catalogue):,} skills**. Skills covering both countries count in both columns.",
        "",
        "| Category | " + " | ".join(headings) + " | Total |",
        "|---|---:|---:|---:|---:|",
    ]
    for category in CATEGORIES:
        cells = []
        for code, members in countries.items():
            n = sum(r["category"] == category for r in members)
            cells.append(f"[{n}]({prefix}{code}-{category}.md)" if n else "0")
        total = sum(r["category"] == category for r in catalogue)
        rows.append(f"| {title(category)} | " + " | ".join(cells) + f" | {total} |")
    counts = " | ".join(f"**{len(members):,}**" for members in countries.values())
    rows.append(f"| **All skills** | {counts} | **{len(catalogue):,}** |")
    return rows


def readme(catalogue):
    content = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    start = content.index("## Browse")
    end = content.index("\n## ", start + 4)
    rows = ["## Browse", "", "[Browse by region](docs/browse/index.md#regions) · [Machine-readable catalogue](skills.json)",
            "", *count_table(catalogue, "docs/browse/"), ""]
    return content[:start] + "\n".join(rows) + content[end:]


def listing(record):
    def plain(text):
        return re.sub(r"([\\`*_\[\]<>])", r"\\\1", " ".join(text.split()))

    summary = re.split(r"(?<=[.!?])\s+", record["description"], maxsplit=1)[0]
    if len(summary) < 48:
        summary = record["description"]
    line = plain(textwrap.shorten(summary, width=145, placeholder="…"))
    owner = plain(textwrap.shorten(record["source_owner"], width=65, placeholder="…"))
    url = record["source_url"].replace("(", "%28").replace(")", "%29")
    return f"- [{record['name']}](../../{record['path']}/SKILL.md) — {line} [{owner}]({url})"


def browse_pages(catalogue):
    pages = {}
    index = ["# Browse skills", "", *count_table(catalogue, ""), "",
             "Region pages list local skills first, then skills covering several regions. "
             "For national sources, open the country page."]

    def publish(slug, heading, intro, members, region=None):
        chunks = [members[i:i + PAGE_SIZE] for i in range(0, len(members), PAGE_SIZE)] or [[]]

        def filename(i):
            return f"{slug}-{i + 1}.md" if i else f"{slug}.md"

        for i, chunk in enumerate(chunks):
            nav = ["[All skills](index.md)"]
            if slug != code:
                nav.append(f"[{country}]({code}.md)")
            if len(chunks) > 1:
                nav.extend(str(j + 1) if i == j else f"[{j + 1}]({filename(j)})" for j in range(len(chunks)))
            rows = [MARKER, "", f"# {heading}", "", " · ".join(nav), ""]
            if not i:
                rows.extend(intro)
            if not chunk:
                rows.append("No skills yet.")
            elif region:
                for local, label in [(True, "Only this region"), (False, "Several regions")]:
                    subset = [r for r in chunk if (r["region"] == region) == local]
                    if subset:
                        rows.extend([f"## {label}", "", *map(listing, subset), ""])
            else:
                first = i * PAGE_SIZE + 1
                last = first + len(chunk) - 1
                rows.extend([f"## Skills {first}–{last} of {len(members):,}", "", *map(listing, chunk)])
            if len(chunks) > 1:
                rows.extend(["", " · ".join(nav)])
            pages[BROWSE / filename(i)] = "\n".join(rows).rstrip() + "\n"

    index.extend(["", "## Regions"])
    for code, country in COUNTRIES.items():
        members = by_country(catalogue, code)
        intro = ["## Categories", ""]
        for category in CATEGORIES:
            subset = [r for r in members if r["category"] == category]
            slug = f"{code}-{category}"
            if subset:
                intro.append(f"- [{title(category)}]({slug}.md) ({len(subset)})")
            publish(slug, f"{country} · {title(category)}", [], subset)
        intro.append("")
        if REGIONS[code]:
            links = []
            for region in REGIONS[code]:
                subset = [r for r in members if region in r["region"].split(",")]
                subset.sort(key=lambda r: r["region"] != region)
                slug = f"{code}-{region}"
                links.append(f"- [{title(region)}]({slug}.md) ({len(subset)})")
                publish(slug, f"{country} · {title(region)}", [], subset, region)
            index.extend(["", f"### [{country}]({code}.md)", "", *links])
            intro.extend(["## Regions", "", *links, ""])
        publish(code, country, intro, members)
    pages[BROWSE / "index.md"] = "\n".join([MARKER, "", *index]) + "\n"
    return pages


def desired_files() -> dict[Path, str]:
    catalogue = records()
    last_verified = max(str(record["last_verified"]) for record in catalogue)
    outputs: dict[Path, str] = {
        REPO_ROOT / "skills.json": encode(
            {
                "schema_version": "1",
                "generated_from": "skills/*/SKILL.md metadata",
                "last_verified": last_verified,
                "skill_count": len(catalogue),
                "skills": catalogue,
            }
        ),
        REPO_ROOT / "README.md": readme(catalogue),
        **browse_pages(catalogue),
    }
    for pack in sorted(PACKS):
        members = [record for record in catalogue if pack in packs_for(record["country"], record["pack"])]
        profiles = {
            str(record["name"]): record["public_profile"]
            for record in catalogue
            if isinstance(record.get("public_profile"), dict)
            and record["public_profile"]["pack"] == pack
        }
        outputs[REPO_ROOT / "packs" / f"{pack}.json"] = encode(
            {
                "schema_version": "1",
                "name": pack,
                "description": PACK_DESCRIPTIONS[pack],
                "default": pack == "nz-public-data",
                "skill_count": len(members),
                "skills": [record["name"] for record in members],
                **(
                    {
                        "public_profile_count": len(profiles),
                        "public_profiles": profiles,
                    }
                    if profiles
                    else {}
                ),
            }
        )
    return outputs


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if generated files differ")
    args = parser.parse_args(argv)
    outputs = desired_files()
    drift: list[str] = []
    for path in BROWSE.glob("*.md"):
        if path not in outputs and path.read_text(encoding="utf-8").startswith(MARKER):
            if args.check:
                drift.append(str(path.relative_to(REPO_ROOT)))
            else:
                path.unlink()
    for path, expected in outputs.items():
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != expected:
                drift.append(str(path.relative_to(REPO_ROOT)))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8")
            print(f"[OK] generated {path.relative_to(REPO_ROOT)}")
    if drift:
        for path in drift:
            print(f"[ERROR] generated output drift: {path}")
        print("Run: python3 scripts/generate_catalogue.py")
        return 1
    if args.check:
        print(f"[OK] {len(outputs)} generated catalogue files are current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
