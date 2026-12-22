"""Which layer fields may be read, filtered or grouped, for every publisher.

Consent, property and permit layers name holders, owners and applicants,
sometimes inside ordinary-looking fields such as DESCRIPTION. Patterns alone
cannot find those, so such a layer is readable only when a person has reviewed
its fields and listed the safe ones in references/reviewed-layers.json.
"""
from __future__ import annotations

import re

# Layers whose rows are about somebody's consent, permit, property or grave.
SENSITIVE_LAYER = re.compile(
    r'consent|authori[sz]ation|propert(?:y|ies)|valuation|rate_?payer|rateable|cemeter|burial|interment|cremat|grave(?!l)'
    r'|occupier|applicant|licen[cs]ee|marine_?farm|aquaculture|water_?takes?|contaminated|selected_?land_?use|infringement|complaint'
    r'|(?<![a-z])(?:permits?|rates|titles?|hail|slur)(?![a-z])'
    r'|(?:land|property|consent|permit|licen[cs]e)_?(?:owner|holder)s?(?!hip)', re.I)

# Fields that name or reach a person or business, or identify one vehicle.
PERSON_FIELD = re.compile(
    r'holder|owner|applicant|appl_?name|surname|(?:first|last|given|full|middle|maiden)_?names?(?![a-z])|occupier|tenant|lessee'
    r'|licen[cs]ee|permittee|grantee|donor|rate_?payer|complainant|submitter|contact|client|customer|deceased'
    r'|e_?mail|phone|mobile_?(?:no|num)|principal_?organisation|legal_?name|authori[sz]ation_?name|activity_?name|ath_?name'
    r'|(?<![a-z])vin_?\d*(?![a-z])|engine_?number|chassis', re.I)
# Not people: who maintains an asset, how many owners, roads and boundaries.
NOT_PERSON = re.compile(
    r'(?:asset|sign|light|pole)_?owner(?:_?organisation)?|owner_?(?:ship|type)|number_?(?:of_?)?owners|phone_?box(?:_?etc)?'
    r'|(?:road|street|bylaw)_?full_?name|full_?(?:road|street)_?name|contactable|place_?holder', re.I)

# Staff and data-entry names. These are dropped from any layer.
STAFF_FIELD = re.compile(
    r'(?:^|_)(?:creator|editor|assessor|inspector|(?:processing_?)?officer)(?:$|_)'
    r'|(?:creat|edit|modifi|updat|add|chg|chang|input|mod|enter|captur|inspect|assess|check|approv)(?:e?d|e)?_?(?:by|user)(?:_?name)?$'
    r'|^(?:design|delivery|procurement|project|team)_?lead$', re.I)


def normalise(value):
    """WorksiteName, WORKSITE_NAME and 'Worksite Name' all compare alike."""
    value = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', str(value or ''))
    return re.sub(r'[\s\-./]+', '_', value).strip('_').lower()


def _matches(pattern, field, ignore=None):
    for key in ('name', 'alias'):
        text = normalise(field.get(key))
        if key == 'alias' and len(text) > 60:
            continue  # a sentence (census tables), not a field label
        if pattern.search(ignore.sub('', text) if ignore else text):
            return True
    return False


def person_fields(fields):
    return [f['name'] for f in fields if _matches(PERSON_FIELD, f, NOT_PERSON)]


def staff_fields(fields):
    return [f['name'] for f in fields if _matches(STAFF_FIELD, f)]


def sensitive_name(*names):
    return any(SENSITIVE_LAYER.search(normalise(n)) for n in names)
