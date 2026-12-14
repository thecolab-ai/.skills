"""Compare two MBIE GETS supplier exports without disclosing names or contact fields."""
from collections import Counter, defaultdict
import csv
import hashlib
import io
import re
from datetime import datetime

HEADER = ["RFx ID", "Supplier NZBN", "Business Name", "Full Address",
          "Country", "Website", "Report Date"]
EXPONENT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)[Ee][+-]?[0-9]+")


def screen(value):
    """Assess text as published. Never parse a rounded value as an identifier."""
    if EXPONENT.fullmatch(value.strip()):
        return "scientific"
    if not re.fullmatch("94[0-9]{11}", value):
        return "missing_or_format"
    checksum = sum(int(d) * (1, 3)[i % 2] for i, d in enumerate(value))
    return "checksum" if checksum % 10 else "pass"


def snapshot(raw):
    encoding = "utf-8-sig"
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError:
        encoding = "cp1252"
        text = raw.decode(encoding)
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Unexpected supplier header")
    index = {}
    report = None
    count = 0
    for number, row in enumerate(reader, 2):
        if not any(row):
            continue
        if (len(row) != len(HEADER) or not re.fullmatch("[0-9]+", row[0])
                or not re.fullmatch("[0-9]{8}", row[-1])):
            raise ValueError(f"Malformed record {number}")
        if report is None:
            report = row[-1]
            datetime.strptime(report, "%Y%m%d")
        if report != row[-1]:
            raise ValueError("Mixed report dates")
        count += 1
        key = row[0]
        # None excludes the entire RFx, including identical duplicate records.
        index[key] = None if key in index else (number, tuple(row[1:6]))
    if not count:
        raise ValueError("Empty report")
    single = {key: entry for key, entry in index.items() if entry is not None}
    return single, dict(report=report, sha256=hashlib.sha256(raw).hexdigest(),
                        encoding=encoding, records=count, single_ids=len(single),
                        multiple_ids=len(index) - len(single))


def usable(value):
    """Filter common placeholders without attempting entity resolution."""
    return (value not in {"", "NULL", "N/A", "-"}
            and not EXPONENT.fullmatch(value)
            and not re.fullmatch(r"[+-]?[0-9][0-9., ]*", value))


def controls(left, right, detail):
    """Compare all repeated profiles under each well-formed earlier NZBN."""
    old = defaultdict(list)
    for rfx, (_, profile) in left.items():
        old[profile].append(rfx)
    by_number = defaultdict(list)
    counts = Counter()
    for profile, ids in old.items():
        number, label = profile[0], profile[1].strip().upper()
        if len(ids) < 2 or screen(number) != "pass" or not usable(label):
            continue
        labels = {right[rfx][1][1].strip().upper() if rfx in right else "" for rfx in ids}
        if not all(usable(value) for value in labels):
            kind = "unavailable"
        elif len(labels) > 1:
            kind = "mixed"
        else:
            kind = "unchanged" if label in labels else "one_new_label"
        counts[kind] += 1
        by_number[number].append((kind, ids))

    comparable = contrasts = 0
    examples = []
    for groups in by_number.values():
        kinds = {kind for kind, _ in groups}
        if len(groups) < 2 or "unavailable" in kinds:
            continue
        comparable += 1
        if {"one_new_label", "unchanged"} <= kinds:
            contrasts += 1
            if detail != "none":
                examples.append([{"status": kind, "rfx": ids} for kind, ids in groups])
    return dict(groups={k: counts[k] for k in ("unchanged", "one_new_label", "mixed", "unavailable")},
                comparable_multi_profile_nzbns=comparable, contrasts=contrasts, examples=examples)


def compare(before, after, detail="changes"):
    left, first = snapshot(before)
    right, second = snapshot(after)
    if first["report"] > second["report"]:
        raise ValueError("Reports in reverse order")
    pool = left.keys() & right.keys()
    counts = dict(common_single_ids=len(pool), both_pass=0, nzbn_changes=0,
                  both_changed=0, label_changes=0, usable_label_changes=0, placeholder_changes=0, changed_exponent_labels_both_sides=0)
    rows = []
    pairs = set()
    for key in sorted(pool):
        i, old = left[key]
        j, new = right[key]
        x, y = old[0], new[0]
        a, b = old[1].strip().upper(), new[1].strip().upper()
        status = [screen(x), screen(y)]
        eligible = status == ["pass", "pass"]
        switched = (x != y) if eligible else None
        changed = a != b
        exponent = bool(EXPONENT.fullmatch(a) and EXPONENT.fullmatch(b))
        counts["both_pass"] += eligible
        counts["label_changes"] += changed
        counts["usable_label_changes"] += changed and usable(a) and usable(b)
        counts["changed_exponent_labels_both_sides"] += changed and exponent
        if changed and (a in {"N/A", "-"} or b in {"N/A", "-"}):
            counts["placeholder_changes"] += 1
        if switched:
            counts["nzbn_changes"] += 1
            counts["both_changed"] += changed
            pairs.add((x, y))
        if detail == "all" or (detail == "changes" and (switched or changed)):
            rows.append(dict(rfx=key, records=[i, j], nzbn_checks=status,
                             nzbn_changed=switched, label_changed=changed, usable_labels=usable(a) and usable(b),
                             other_fields_equal=old[:1] + old[2:] == new[:1] + new[2:],
                             exponent_labels_both_sides=exponent))
    counts["excluded_label_changes"] = counts["label_changes"] - counts["usable_label_changes"]
    counts["distinct_changed_ordered_pairs"] = len(pairs)
    return dict(before=first, after=second, same_report_date=first["report"] == second["report"],
                different_bytes=before != after, profile_controls=controls(left, right, detail),
                counts=counts, detail=detail, rows=rows)
