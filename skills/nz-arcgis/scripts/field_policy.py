"""Field and layer rules that apply to every publisher.

Names a publisher serves openly are returned: consent holders, owners,
officers and applicants included. What stays out:

- vehicle identifiers (VIN, chassis and engine numbers), which identify one
  vehicle and so its owner through other registers;
- cemetery and burial records.

Consent layers are flagged so a caller is told that one consent can fill
several rows.
"""
from __future__ import annotations

import re

# Fields that identify one vehicle. Dropped from output and refused in filters, groups and sums.
VEHICLE_ID_FIELD = re.compile(r'(?<![a-z])vin_?\d*(?![a-z])|engine_?(?:no|num|number)s?(?![a-z])|chassis', re.I)

# Cemetery and burial records: left out on the owner's instruction. Service, folder or
# layer names use the wider pattern; any layer with a field about the dead is also left out.
BURIAL_RECORD = re.compile(r'cemeter|burial|interment|cremat|deceased|(?<![a-z])graves?(?![a-z])|headstone', re.I)
BURIAL_FIELD = re.compile(r'burial|interment|cremat|deceased', re.I)

# Layers whose rows are consents or permits, where one consent often fills several rows.
CONSENT_LAYER = re.compile(r'consent|authori[sz]ation|water_?takes?|(?<![a-z])permits?(?![a-z])', re.I)


def normalise(value):
    """WorksiteName, WORKSITE_NAME and 'Worksite Name' all compare alike."""
    value = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', str(value or ''))
    return re.sub(r'[\s\-./]+', '_', value).strip('_').lower()


def _matches(pattern, field):
    for key in ('name', 'alias'):
        text = normalise(field.get(key))
        if key == 'alias' and len(text) > 60:
            continue  # a sentence (census tables), not a field label
        if pattern.search(text):
            return True
    return False


def vehicle_id_fields(fields):
    return [f['name'] for f in fields if _matches(VEHICLE_ID_FIELD, f)]


def is_vehicle_id(name):
    return bool(VEHICLE_ID_FIELD.search(normalise(name)))


def burial_record(*names, fields=()):
    return any(BURIAL_RECORD.search(normalise(n)) for n in names if n) or any(_matches(BURIAL_FIELD, f) for f in fields)


def consent_like(*names):
    return any(CONSENT_LAYER.search(normalise(n)) for n in names if n)
