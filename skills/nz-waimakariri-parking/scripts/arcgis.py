"""Read every row of one layer of an ArcGIS map service, page by page."""
from __future__ import annotations

from urllib.parse import urlencode

import source
import empty_page

PAGE = 1000
MOST = 20  # pages; far more than the layers hold


def rows(service, layer, fields, hosts, geometry=False):
    """All features of a layer in OBJECTID order. Raises when a page is missing rather than returning part of the layer."""
    found, seen = [], set()
    for page in range(MOST):
        query = {"f": "json", "where": "1=1", "outFields": ",".join(fields), "orderByFields": "OBJECTID",
                 "returnGeometry": str(geometry).lower(), "resultOffset": page * PAGE, "resultRecordCount": PAGE}
        if geometry:
            query["outSR"] = 4326
        data = source.fetch_json(f"{service}/{layer}/query?{urlencode(query)}", hosts)
        problem = data.get("error")
        if problem:
            code = problem.get("code") if isinstance(problem, dict) else None
            if code in (498, 499, 403):
                raise source.nzfetch.Blocked(f"the map service now asks for a login (code {code})")
            text = f"the map service answered with error {code}: {str(problem.get('message') if code else problem)[:120]}"
            if isinstance(code, int) and code >= 500:
                raise source.nzfetch.FetchError(text)
            raise source.SourceError(text)
        empty_page.no_error(data, ignore=("exceededTransferLimit",))
        if not isinstance(data.get("exceededTransferLimit", False), bool):
            raise source.SourceError(f"layer {layer} has an invalid paging flag")
        features = data.get("features")
        if not isinstance(features, list):
            raise source.SourceError(f"layer {layer} has no feature list")
        if page and not features:
            raise source.SourceError(f"layer {layer} did not return the promised next page")
        for feature in features:
            cells = feature.get("attributes") if isinstance(feature, dict) else None
            if not isinstance(cells, dict) or type(cells.get("OBJECTID")) is not int:
                raise source.SourceError(f"layer {layer} no longer has the fields {', '.join(fields)}")
            key = cells["OBJECTID"]
            if key in seen:
                raise source.SourceError(f"layer {layer} repeated row {key} on page {page + 1}")
            seen.add(key)
            found.append((cells, feature.get("geometry")))
        if not data.get("exceededTransferLimit"):
            if found and any(all(field not in cells for cells, _ in found) for field in fields):
                raise source.SourceError(f"layer {layer} is missing a requested field")
            return [({field: cells.get(field) for field in fields}, shape) for cells, shape in found]
        if not features:
            raise source.SourceError(f"layer {layer} says it has more rows but sent none")
    raise source.SourceError(f"layer {layer} has more than {MOST * PAGE:,} rows")
