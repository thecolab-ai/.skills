"""Pack sizes, barcodes and same-product matching. Pure functions, no network."""
from __future__ import annotations

import html
import re
from typing import Any, Iterable

MEASURES = {"kg": ("g", 1000.0), "g": ("g", 1.0), "l": ("ml", 1000.0), "ml": ("ml", 1.0)}
UNIT_PRICE = {"g": ("kg", 1000.0), "ml": ("L", 1000.0), "each": ("item", 1.0)}
NUMBER = r"(\d+(?:\.\d+)?)"
MEASURE = r"(kg|g|ml|l)\b"
PIECES = r"(?:pack|pk|pcs?|pieces?|count|ct|sheets|wipes|nappies|nappy pants|pants|pads|pouches|cans|tins|sachets|rolls|chews|tablets|capsules)\b"
# "4-8kg", "up to 10kg" and "15kg+" describe the child or animal, not the pack.
BODY_WEIGHT = re.compile(
    rf"{NUMBER}\s*(?:kg)?\s*(?:-|to)\s*{NUMBER}\s*kgs?\b\+?|(?:up to|over|under|from)\s*{NUMBER}\s*kgs?\b|{NUMBER}\s*\+\s*kgs?\b|{NUMBER}\s*kgs?\s*(?:\+|and over|and up|plus\b)"
)
# "Size 3", "Size: 3", "Stage - 1": see _take_labels for when the number is really a pack or a weight.
LABEL_NUMBER = re.compile(r"\b(size|stage|step)(\s*[:#=-]\s*|\s*)(\d+)(?!\.?\d)")
RANGE_END = re.compile(r"\s*(?:kg|cm)?\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*(kg|cm|months?|mths?|years?|yrs?)\b")
PACK_WORD = re.compile(r"\s*-?\s*(?:packs?|pks?|pcs?|pieces?|count|ct|boxes|cartons|cases|bags|trays|sets|packets|multi-?packs?|tubs|jars|bottles|lots"
                       r"|sheets|wipes|pads|pouches|cans|tins|sachets|rolls|chews|tablets|capsules)\b(?!\s+of\s+\d)")
NAPPIES = re.compile(r"\s*-?\s*(?:nappies|nappy pants|pants)\b")
MULTI = re.compile(rf"(?<![\d.])(\d+)\s*(?:x|\*)\s*{NUMBER}\s*{MEASURE}")
MULTI_REVERSED = re.compile(rf"(?<![\d.]){NUMBER}\s*{MEASURE}\s*(?:x|\*)\s*(\d+)\b(?!\s*(?:kg|g|ml|l)\b)")
MULTI_PIECES = re.compile(rf"(?<![\d.])(\d+)\s*(?:x|\*)\s*(\d+)\s*(?:packs\b|{PIECES})")
SINGLE = re.compile(rf"(?<![\d.,]){NUMBER}\s*{MEASURE}")
COUNT = re.compile(rf"(?<![\d.,])(\d+)\s*-?\s*{PIECES}|\b(?:pack|box|bag) of (\d+)\b")
# "60 x 90cm" is how big a thing is. Without a unit only two large numbers, "60x90", are read that way.
LENGTH = r"\d+(?:\.\d+)?\s*(?:cm|mm|m)\b"
DIMENSIONS = re.compile(rf"{LENGTH}\s*x\s*{LENGTH}\s*x\s*{LENGTH}|(?<![\d.])\d+(?:\.\d+)?\s*(?:cm|mm|m)?\s*x\s*{LENGTH}|{LENGTH}\s*x\s*\d+(?:\.\d+)?\b")
BARE_DIMENSIONS = re.compile(r"(?<!x )\b(?:[2-9]\d|\d{3})\s*x\s*(?:[2-9]\d|\d{3})\b(?!\s*x)")
# Fancy Feast variety packs are sold as "1 x Pack (50g x 6)", "2 x Pack (50g x 12)" and so on: the brackets give the whole.
# Only that brand is read this way; "2 x Pack (12 x 85g)" of anything else could be two packs.
WHOLE_IN_BRACKETS = re.compile(r"\b\d+\s*x\s*pack\s*(?=\()")
# Any sign of several packs that is still there once the size has been read: "2xPk", "2 xPack", "2 boxes", "twin pack".
# "2XL" and "2XSmall" are clothing sizes.
OUTER_PACK = r"(?:packs|box(?:es)?|cartons?|cases?|bags?|trays?|sets?|packets?|multi-?packs?|pks|tubs?|jars?|bottles?|lots?)\b"
LOOSE_MULTIPLIER = re.compile(rf"\b\d+\s*x(?!(?:l|s|large|small)\b)|\bx\s*\d+\b|\bbundle\b|\b(?:case|carton|tray) of \d+\b|(?<![\d.])(?!1\b)\d+\s*-?\s*{OUTER_PACK}"
                              rf"|\b(?:two|three|four|five|six|seven|eight|nine|ten|twelve|dozen|twin|double|dual|triple|quad)\s*-?\s*(?:pks?\b|packs?\b|{OUTER_PACK})")

FILLER = {"the", "and", "with", "for", "of", "in", "a", "an", "food", "bag", "pack", "pk", "box", "new", "nz"}
SAME_WORD = {"canine": "dog", "feline": "cat", "kibble": "dry", "nappie": "nappy", "diaper": "nappy", "gray": "grey"}
# "food" is left out of a product's identity because shops often omit it, so a search that says "food" is checked with these.
FOOD = re.compile(r"\b(?:foods?|kibble)\b")
FOOD_GEAR = re.compile(r"\b(?:bowls?|bins?|containers?|storage|scoops?|mats?|dispens(?:ers?|ing)|feeders?|puzzles?|balls?|lids?|openers?|makers?|processors?|mashers?|spoons?|scales?"
                       r"|treats?|supplements?|toys?(?!\s*(?:breeds?\b|[&/+]|and\b)))\b")  # "Toy Breed" and "Toy & Mini" are dog sizes
NOT_FOOD = re.compile(r"\b(?:chews?|bones?|litter|shampoos?|conditioners?|wipes?|beds?|collars?|leads?|leash(?:es)?|harness(?:es)?|tablets?|capsules?|powder|oil)\b")
KIND_GROUPS = ({"dog", "cat"}, {"dry", "wet"})
KIND_WORDS = set().union(*KIND_GROUPS)
# Two offers that name different words from one of these are different products, even under one barcode.
VARIANTS = (
    set("beef chicken cod duck fish goat hoki kangaroo lamb liver mackerel pork possum rabbit salmon sardine tuna turkey veal venison".split()),
    set("beige black blue brown charcoal cream gold green grey lilac mint navy orange pink purple red rose sage silver teal white yellow".split()),
    set("adult junior kitten newborn puppy senior".split()),
    set("lavender unscented scented fragranced".split()),
    *KIND_GROUPS,
)
NO_VARIANT = {"", "default title", "one size", "default", "tba", "."}
# "260 ml bottle" and "100 ml breast pump" state what a thing holds, not what is in the pack,
# so a price per litre is given only for products that are themselves liquid.
LIQUIDS = {"shampoo", "conditioner", "wash", "lotion", "oil", "milk", "gel", "spray", "liquid", "gravy", "broth", "cleaner", "cleanser", "detergent", "sanitiser", "drops", "drop", "supplement"}
CONTAINERS = {"bottle", "bin", "cup", "bowl", "dispenser", "pump", "storage", "container", "warmer"}


def clean(value: Any) -> str:
    text = html.unescape(str(value or "")).replace("×", "x")
    text = re.sub(r"[\u2010-\u2015\u2212\ufe58\ufe63\uff0d]", "-", text).replace("\u00ad", "")  # every kind of dash, and no soft hyphens
    return re.sub(r"\s+", " ", re.sub(r"[®™©]", " ", text)).strip()


def _normal(value: Any) -> str:
    text = clean(value).lower().replace("'", "").replace("’", "")
    text = re.sub(r"(?<=\d)\s*(?:kilograms?|kilos?|kgs)\b", "kg", text)
    text = re.sub(r"(?<=\d)\s*(?:grams?|gms?)\b", "g", text)
    text = re.sub(r"(?<=\d)\s*(?:millilitres?|mls)\b", "ml", text)
    return re.sub(r"(?<=\d)\s*(?:litres?|liters?|ltrs?)\b", "l", text)


def _times(text: str) -> str:
    """One way to write "times": 12x85g, 12*85g, 85g*12, 2*(12 x 85g)."""
    text = re.sub(r"(?<=\d)\s*\*|(?<=[)\]])\s*\*(?=\s*\d)", " x ", text)
    text = re.sub(r"(?<=\d)(\s*(?:kg|g|ml|l|mm|cm|m))?\s*[x*]\s*(?=\d)", r"\1 x ", text)
    text = re.sub(r"(?<=\d)\s*x(?=[a-z]{2})(?!(?:large|small)\b)", " x ", text)  # "2xPack", but not the size "2XLarge"
    return re.sub(r"\s+", " ", text)


def _dimensions(text: str) -> str:
    """One word for "60 x 90cm", "60cm x 90cm", "600x900mm" and "60x90". A number without a unit has its neighbour's, or cm."""
    parts = re.findall(r"(\d+(?:\.\d+)?)\s*(cm|mm|m)?\b", text)
    stated = next((unit for _, unit in reversed(parts) if unit), "cm")
    sizes = sorted(float(number) * {"mm": 0.1, "cm": 1, "m": 100}[unit or stated] for number, unit in parts)
    return "x".join(f"{size:g}" for size in sizes) + "cm"


def _number(value: float) -> str:
    return f"{value:g}"


def _size(count: int, amount: float, unit: str, *, clear: bool = True, note: str | None = None, total_stated: bool = False) -> dict[str, Any]:
    if unit == "each":
        text = f"{count} x {_number(amount)} pack" if count > 1 else f"{_number(amount)} pack"
    else:
        shown, label = (amount / 1000, "kg" if unit == "g" else "L") if amount >= 1000 else (amount, unit)
        text = f"{count} x {_number(shown)} {label}" if count > 1 else f"{_number(shown)} {label}"
    return {"text": text, "count": count, "amount": amount, "unit": unit, "total": round(count * amount, 3) if clear else None, "clear": clear, "note": note, "total_stated": total_stated}


def _take_labels(text: str) -> tuple[set[str], str]:
    """The size, stage and step labels ("size3"), and the text without them.

    In "Newborn Size - 24 Pack", "Size: 85g" and "Size 4-8kg" the number is the pack or who it is for, not a label.
    """
    labels = set()

    def take(match: re.Match[str]) -> str:
        name, gap, number = match.groups()
        rest, marked = text[match.end():], bool(gap.strip())
        until = RANGE_END.match(rest)
        # Formula comes in stages, not in body weights: "Stage 1 - 2kg" is stage 1 in a 2 kg tin.
        in_range = until and float(number) < float(until[1]) and not (until[2] == "kg" and name != "size")
        measured = re.match(r"\s*(?:kg|g|ml|l|cm|mm)\b" if marked else r"(?:kg|g|ml|l|cm|mm)\b", rest)
        # "Size 3 Pack" and "Size 4 Nappies" can be labels, "Size - 3 Pack" and "Size 24 Pack" are counts.
        counted = (marked or len(number) > 1) and PACK_WORD.match(rest) or len(number) > 1 and NAPPIES.match(rest) or marked and re.match(r"\s*(?:x\b|x\d|\*)", rest)
        if in_range or measured or counted:
            return match[0]
        labels.add(name + number)
        return " "

    return labels, LABEL_NUMBER.sub(take, text)


def _plain(*texts: Any) -> str:
    """The words with body weights, "Size 2" and dimensions taken out."""
    text = _normal(" | ".join(clean(t) for t in texts if t))
    return DIMENSIONS.sub(" ", _times(BODY_WEIGHT.sub(" ", _take_labels(text)[1])))


def parse_size(*texts: Any) -> dict[str, Any] | None:
    """Read the pack size stated in a title and variant name.

    None means no size is stated. ``clear`` is False when the words could mean
    more than one thing; an unclear size is never matched and has no unit price.
    """
    text = _normal(" | ".join(clean(t) for t in texts if t))
    whole_in_brackets = "fancy feast" in text and "*" not in text
    text = _plain(*texts)

    multis = {(int(c), float(a) * MEASURES[u][1], MEASURES[u][0]) for c, a, u in MULTI.findall(text)}
    multis |= {(int(c), float(a) * MEASURES[u][1], MEASURES[u][0]) for a, u, c in MULTI_REVERSED.findall(text)}
    multis |= {(int(c), float(a), "each") for c, a in MULTI_PIECES.findall(text)}
    rest = MULTI_PIECES.sub(" ", MULTI_REVERSED.sub(" ", MULTI.sub(" ", text)))
    rest = BARE_DIMENSIONS.sub(" ", WHOLE_IN_BRACKETS.sub(" ", rest) if whole_in_brackets else rest)
    singles = {(float(a) * MEASURES[u][1], MEASURES[u][0]) for a, u in SINGLE.findall(rest)}
    counts = {int(a or b) for a, b in COUNT.findall(rest)}

    if multis:
        count, amount, unit = sorted(multis)[0]
        explained = {(amount, unit), (count * amount, unit)}
        conflict = len(multis) > 1 or singles - explained
        # "90 pack (3 x 30 packs)" states its own total; "2 pk (2 x 85g)" can be two packs of two.
        conflict = conflict or counts - ({count * amount} if unit == "each" else set())
        note = "more than one size is stated" if conflict else None
        if not note and LOOSE_MULTIPLIER.search(rest):  # "2 x 12 x 85g": the first number is still there
            note = "it is multiplied more than once, or sold as a bundle, so the number of items is not clear"
        return _size(count, amount, unit, clear=not note and count > 0 and amount > 0, note=note, total_stated=(count * amount, unit) in singles or count * amount in counts)
    if singles:
        amount, unit = sorted(singles)[0]
        if len(singles) > 1:
            return _size(1, amount, unit, clear=False, note="more than one size is stated")
        if counts:
            return _size(sorted(counts)[0], amount, unit, clear=False, note="does not say whether the weight or volume is for each item or the whole pack")
        if LOOSE_MULTIPLIER.search(rest):
            return _size(1, amount, unit, clear=False, note="sold as a bundle; the number of items is not clear")
        return _size(1, amount, unit, clear=amount > 0)
    if counts:
        clear = len(counts) == 1 and not LOOSE_MULTIPLIER.search(rest) and min(counts) > 0
        return _size(1, float(sorted(counts)[0]), "each", clear=clear, note=None if clear else "more than one pack count is stated")
    return None


def size_key(size: dict[str, Any] | None) -> tuple[int, float, str] | None:
    if not size or not size["clear"]:
        return None
    return size["count"], round(size["amount"], 3), size["unit"]


def is_size(size: dict[str, Any] | None, wanted: dict[str, Any]) -> bool:
    """Whether a pack is the size searched for. A listing that says "90 pack (3 x 30 packs)" is also a 90 pack."""
    key = size_key(size)
    if key is None or size is None:
        return False
    return key == size_key(wanted) or bool(size["total_stated"] and size_key(wanted) == (1, round(size["total"], 3), size["unit"]))


def unit_price(price: float | None, size: dict[str, Any] | None, *titles: Any) -> dict[str, Any] | None:
    if price is None or not size or not size["clear"] or not size["total"]:
        return None
    if size["unit"] == "ml" and (not words(*titles) & LIQUIDS or words(*titles) & CONTAINERS):
        return None
    per, scale = UNIT_PRICE[size["unit"]]
    return {"nzd": round(price / size["total"] * scale, 2), "per": per}


def valid_gtin(value: Any) -> str | None:
    """Return a 14-digit GTIN when the check digit is right and it is not a shop's own code."""
    text = str(value or "").strip()
    if not re.fullmatch(r"\d{8}|\d{12,14}", text):
        return None
    digits = text.zfill(14)
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(digits[:13]))
    if (10 - total % 10) % 10 != int(digits[13]) or not int(text):
        return None
    if len(text) != 8 and (digits[1] == "2" or digits[1:3] in {"02", "04"}):
        return None  # GS1 prefixes reserved for a shop's internal use
    return digits


def show_gtin(gtin: str | None) -> str | None:
    if not gtin:
        return None
    short = gtin.lstrip("0")
    return short.zfill(next(n for n in (8, 12, 13, 14) if len(short) <= n))


def words(*texts: Any) -> set[str]:
    """Identity words: size text, filler and plurals removed; "Size 2" kept as "size2"."""
    text = _normal(" ".join(clean(t) for t in texts if t))
    labels, text = _take_labels(text)
    weights = {re.sub(r"\s+", "", m.group(0)) for m in BODY_WEIGHT.finditer(text)}
    text = _times(BODY_WEIGHT.sub(" ", text))
    labels |= {_dimensions(m.group(0)) for m in DIMENSIONS.finditer(text)}
    text = DIMENSIONS.sub(" ", text)
    for pattern in (MULTI, MULTI_REVERSED, MULTI_PIECES, SINGLE):
        text = pattern.sub(" ", text)
    labels |= {_dimensions(m.group(0)) for m in BARE_DIMENSIONS.finditer(text)}
    text = BARE_DIMENSIONS.sub(" ", text)
    # Drop the pack count but keep the word counted: "24 nappies" is still nappies.
    text = COUNT.sub(lambda m: re.sub(r"\d+", " ", m.group(0)), text)
    found = set()
    for word in re.findall(r"\w+\+?", text):
        if len(word) > 3 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        word = SAME_WORD.get(word, word)
        if word not in FILLER:
            found.add(word)
    # A nappy's size number is its identity; the weight range beside it is a gloss.
    return found | labels | (set() if labels else weights)


def asks_for_food(query: str) -> bool:
    return bool(FOOD.search(_normal(query))) and not FOOD_GEAR.search(_normal(query)) and not NOT_FOOD.search(_normal(query))


def is_food(title: str, variant: str | None, categories: Iterable[str]) -> bool:
    """Whether a result is food: it says so, or it is sold by weight and is not a treat, toy or litter."""
    name = _normal(f"{title} | {variant or ''}")
    if FOOD_GEAR.search(name):
        return False
    if FOOD.search(name):
        return True
    if NOT_FOOD.search(name):
        return False
    size = parse_size(title, variant)
    return bool(size and size["unit"] == "g") or any(FOOD.search(_normal(c)) for c in categories)


def variant_text(value: Any) -> str:
    text = clean(value)
    return "" if text.lower() in NO_VARIANT else text


def identity(offer: dict[str, Any]) -> set[str]:
    found = words(offer.get("brand"), offer["title"], offer.get("variant"))
    hints = words(*(offer.get("categories") or []))
    # A puppy food is dog food whether or not the shop says so.
    found |= {animal for young, animal in (("puppy", "dog"), ("kitten", "cat")) if young in found}
    for group in KIND_GROUPS:
        if not found & group and len(hints & group) == 1:
            found |= hints & group
    return found


def _brand(offer: dict[str, Any]) -> list[str]:
    return re.findall(r"\w+", _normal(offer.get("brand")))


def fill_brands(offers: list[dict[str, Any]], left_out: Iterable[dict[str, Any]] = ()) -> None:
    """Give an unbranded offer a brand another shop states, when its title starts with it."""
    known = sorted({clean(o["brand"]) for o in offers if o.get("brand")}, key=len, reverse=True)
    for offer in [*offers, *left_out]:
        if offer.get("brand"):
            continue
        title = _normal(offer["title"])
        for brand in known:
            if re.match(re.escape(_normal(brand)) + r"\b", title):
                offer["brand"], offer["brand_source"] = brand, "title"
                break


def drop_shared_barcodes(offers: list[dict[str, Any]], left_out: Iterable[dict[str, Any]] = ()) -> list[str]:
    """A shop that puts one barcode on different products or sizes cannot be matched by it.

    left_out holds products the shop returned that are not offers: unpriced, or not what was searched for.
    """
    used = {(offer["shop"], offer.get("gtin")) for offer in offers}
    seen: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for offer in [*offers, *(o for o in left_out if (o["shop"], o.get("gtin")) in used)]:
        if offer.get("gtin"):
            seen.setdefault((offer["shop"], offer["gtin"]), []).append(offer)
    notes = []
    for (shop, gtin), group in seen.items():
        if len({(frozenset(identity(o)), size_key(o["pack_size"])) for o in group}) > 1:
            notes.append(f"{shop} lists barcode {show_gtin(gtin)} on more than one product or size, so it was not used for matching.")
            for offer in group:
                offer["gtin"] = None
    return notes


def _names_another_variant(a: set[str], b: set[str]) -> bool:
    """Lamb against chicken, grey against blue, size 2 against size 3. A word that only one shop gives is not a conflict."""
    labels = {w for w in a | b if re.fullmatch(r"(?:size|stage|step)\d+", w)}
    return any(a & group and b & group and not (a & group <= b or b & group <= a) for group in (*VARIANTS, labels))


def match_basis(a: dict[str, Any], b: dict[str, Any]) -> str | None:
    """"barcode", "brand_size_name" or None. Any doubt is None."""
    size_a, size_b = size_key(a["pack_size"]), size_key(b["pack_size"])
    if size_a != size_b:
        return None  # including a size that only one of them states
    if any(not o["pack_size"]["clear"] if o["pack_size"] else LOOSE_MULTIPLIER.search(BARE_DIMENSIONS.sub(" ", _plain(o["title"], o.get("variant")))) for o in (a, b)):
        return None  # a bundle, "Twin Pack" with no size included, can carry the barcode of the single pack inside it
    if a.get("gtin") and b.get("gtin"):
        return "barcode" if a["gtin"] == b["gtin"] and not _names_another_variant(identity(a), identity(b)) else None
    brand_a, brand_b = _brand(a), _brand(b)
    if not size_a or size_a != size_b or not brand_a or not brand_b or brand_a[0] != brand_b[0]:
        return None
    words_a, words_b = identity(a), identity(b)
    # Something beyond the brand and "dry dog food" must name the product.
    if words_a != words_b or not words_a - set(brand_a) - set(brand_b) - KIND_WORDS:
        return None
    return "brand_size_name"


def group_offers(offers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group offers for the same product. Every pair in a group must match."""
    groups: list[dict[str, Any]] = []
    for offer in offers:
        for group in groups:
            bases = [match_basis(offer, other) for other in group["offers"]]
            if all(bases):
                group["offers"].append(offer)
                group["bases"].update(bases)
                break
        else:
            groups.append({"offers": [offer], "bases": set()})
    output = []
    for group in groups:
        members = sorted(group["offers"], key=lambda o: (o["price_nzd"], o["shop"]))
        shops = {o["shop"] for o in members}
        basis = None
        if len(shops) > 1:
            basis = "barcode" if group["bases"] == {"barcode"} else "brand_size_name"
        output.append({"matched_by": basis, "shop_count": len(shops), "offers": members})
    return sorted(output, key=lambda g: -g["shop_count"])
