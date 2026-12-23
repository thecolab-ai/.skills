#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,sys,pathlib,urllib.parse
import datetime as dt
import math
import time
from typing import Any
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
BASE='https://data.linz.govt.nz/services/api/v1/'
UA='Mozilla/5.0'
MIRROR = 'https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/'
FEATURE_LAYERS = {
    'primary-parcels': 'LINZ_NZ_Primary_Parcels/FeatureServer/0',
    'building-outlines': 'LINZ_NZ_Building_Outlines/FeatureServer/0',
    'addresses': 'LINZ_NZ_Addresses/FeatureServer/0',
    'titles': 'LINZ_NZ_Property_Titles/FeatureServer/0',
    'property-boundaries': 'LINZ_NZ_Property_Boundaries/FeatureServer/0',
}
# The only source fields requested or returned. None holds an owner's name.
LAYER_FIELDS = {
    'primary-parcels': ('OBJECTID', 'id', 'appellation', 'affected_surveys', 'parcel_intent', 'topology_type',
        'statutory_actions', 'land_district', 'titles', 'survey_area', 'calc_area', 'Shape__Area', 'Shape__Length', 'GlobalID'),
    'building-outlines': ('OBJECTID', 'building_id', 'name', 'use_', 'suburb_locality', 'town_city',
        'territorial_authority', 'capture_method', 'capture_source_group', 'capture_source_id', 'capture_source_name',
        'capture_source_from', 'capture_source_to', 'last_modified', 'GlobalID', 'Shape__Area', 'Shape__Length'),
    'addresses': ('OBJECTID', 'address_id', 'full_address', 'full_address_number', 'unit', 'full_road_name',
        'suburb_locality', 'town_city', 'territorial_authority', 'address_lifecycle'),
    'titles': ('OBJECTID', 'id', 'title_no', 'status', 'type', 'land_district', 'issue_date', 'guarantee_status',
        'estate_description', 'number_owners', 'spatial_extents_shared'),
    'property-boundaries': ('OBJECTID', 'source', 'source_id', 'valuation_reference', 'legal_description', 'title_no',
        'title_type', 'territorial_authority', 'area', 'parcel_id'),
}
MAX_LIMIT = 2000
PAGE_SIZE = 1000
TIMEOUT = 10
def die(m,c=1): print(f'linz-data-service: {m}',file=sys.stderr); raise SystemExit(c)
def get(path, params=None):
    url=BASE+path
    if params: url+='?'+urllib.parse.urlencode({k:v for k,v in params.items() if v is not None})
    try:
        return nzfetch.fetch_json(url,timeout=TIMEOUT,accept='application/json'), url
    except nzfetch.Blocked as e: die(f'network error calling {url}: {e}')
    except nzfetch.FetchError as e: die(str(e))
    except Exception as e: die(f'failed calling {url}: {e}')
def norm_layer(x):
    return {k:x.get(k) for k in ['id','type','title','first_published_at','published_at','featured_at','public_access','user_permissions','user_capabilities','url','url_html','url_canonical','thumbnail_url','services','num_views','num_downloads'] if k in x}
def out(d,j):
    d.setdefault('publisher', 'Toitū Te Whenua LINZ')
    d.setdefault('retrieved_at', dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00', 'Z'))
    if j: print(json.dumps(d,indent=2,ensure_ascii=False)); return
    if d['kind']=='search':
        print(f"LINZ layers for {d['query']!r}: {len(d['layers'])} shown")
        for x in d['layers']: print(f"- {x.get('id')} {x.get('title')} | access: {x.get('public_access')} | published: {str(x.get('published_at',''))[:10]}")
    elif d['kind']=='layer':
        x=d['layer']; print(f"{x.get('id')} {x.get('title')}"); print(f"access: {x.get('public_access')} | permissions: {', '.join(x.get('user_permissions') or [])}"); print((x.get('description') or '')[:700].replace('\n',' '))
    elif d['kind']=='services':
        print(f"LINZ services for layer {d['layer_id']}: {len(d['services'])}")
        for s in d['services']: print(f"- {s.get('key')} ({s.get('short_name')}): auth={','.join(s.get('auth_method') or []) or 'none'} advertised={s.get('advertised')}")
    elif d['kind']=='features':
        print(f"LINZ {d['dataset']}: {d['returned']} of {d['total_matching']} intersecting features (truncated: {d['truncated']})")
        for feature in d['records']: print(json.dumps(feature['properties'],ensure_ascii=False))
    elif d['kind']=='feature-layers':
        for layer in d['layers']: print(f"- {layer['dataset']}: {layer['status']} | {layer.get('source_url') or layer.get('note')}")
def cmd_search(a):
    arr,url=get('layers/',{'q':a.query}); arr=arr[:a.limit]
    out({'kind':'search','source':'linz-data-service','query':a.query,'source_url':url,'layers':[norm_layer(x) for x in arr]},a.json)
def cmd_layer(a):
    x,url=get(f'layers/{a.id}/'); y=norm_layer(x); y.update({k:x.get(k) for k in ['description','license','tags','categories','metadata','group','data'] if k in x})
    payload={'kind':'layer','source':'linz-data-service','source_url':url,'layer':y}
    if x.get('license'): payload['licence']=x['license']
    if x.get('published_at'): payload['latest_data']=x['published_at']
    out(payload,a.json)
def cmd_services(a):
    arr,url=get(f'layers/{a.id}/services/');
    sv=[{k:s.get(k) for k in ['id','authority','key','short_name','label','auth_method','auth_scopes','domain','template_urls','advertised','enabled']} for s in arr]
    out({'kind':'services','source':'linz-data-service','source_url':url,'layer_id':a.id,'services':sv},a.json)


def bbox_value(raw):
    try:
        values=tuple(float(x) for x in raw.split(','))
    except ValueError as exc:
        raise argparse.ArgumentTypeError('--bbox requires comma-separated numbers') from exc
    if len(values)!=4 or not all(math.isfinite(x) for x in values):
        raise argparse.ArgumentTypeError('--bbox requires four finite numbers: minLon,minLat,maxLon,maxLat')
    west,south,east,north=values
    if not (-180<=west<east<=180 and -90<=south<north<=90):
        raise argparse.ArgumentTypeError('--bbox requires ordered WGS84 longitude/latitude bounds')
    if east-west>1 or north-south>1:
        raise argparse.ArgumentTypeError('--bbox must be at most 1 degree wide/high; split larger areas')
    return values


def feature_limit(raw):
    try: value=int(raw)
    except ValueError as exc: raise argparse.ArgumentTypeError('--limit must be an integer') from exc
    if not 1<=value<=MAX_LIMIT: raise argparse.ArgumentTypeError(f'--limit must be between 1 and {MAX_LIMIT}')
    return value


def arcgis_get(url,params=None):
    params=params or {}
    options={'max_bytes':8*1024*1024}
    if 'objectIds' in params:  # up to 1000 IDs is too long for a URL
        options.update(data=urllib.parse.urlencode(params).encode(),method='POST',
                       headers={'Content-Type':'application/x-www-form-urlencoded'})
    elif params:
        # ArcGIS keeps copies of replies by address for up to an hour, and an old copy would hide a refresh.
        url+='?'+urllib.parse.urlencode({**params,'_':time.time_ns()})
        if 'returnIdsOnly' in params: options['max_bytes']=16*1024*1024
    try:
        data=nzfetch.fetch_json(url,timeout=TIMEOUT,accept='application/json',**options)
    except nzfetch.Blocked as exc: die(f'network error calling LINZ mirror: {exc}',4)
    except nzfetch.UnexpectedReply as exc: die(f'LINZ mirror has changed: {exc}',6)
    except nzfetch.FetchError as exc: die(f'network error: LINZ mirror fetch failed: {exc}',5)
    if not isinstance(data,dict): die('invalid LINZ mirror response: expected an object',6)
    if data.get('error'):
        error=data['error'] if isinstance(data['error'],dict) else {}
        outage=isinstance(error.get('code'),int) and error['code']>=500
        die(f"{'network error: ' if outage else ''}LINZ mirror query failed: {error.get('message')} ({error.get('details')})",5 if outage else 6)
    return data


def last_edit(metadata):
    """What the layer says about its last edit. Without it a refresh cannot be noticed, so rows looked up by ID cannot be trusted."""
    info=metadata.get('editingInfo') or {}
    marks=(info.get('dataLastEditDate'),info.get('lastEditDate'))
    if marks==(None,None): die('LINZ mirror schema changed: the layer no longer says when it was last edited',6)
    return marks


def feature_provenance(layer_url,metadata):
    result={'source_url':layer_url,'publisher':'Toitū Te Whenua LINZ','licence':'CC BY 4.0',
            'retrieved_at':dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00','Z')}
    latest=(metadata.get('editingInfo') or {}).get('dataLastEditDate')
    if latest:
        result['latest_data']=dt.datetime.fromtimestamp(latest/1000,dt.timezone.utc).isoformat().replace('+00:00','Z')
    return result


def cmd_features(a):
    if a.dataset=='parcels':
        die('NZ Parcels is not published in the verified LINZ public ArcGIS mirror. Use primary-parcels for current primary parcels only; it excludes non-primary, historic and pending parcels. For the full layer, download 51571 from data.linz.govt.nz with your own free LINZ account or API key; this skill never uses a key.',7)
    layer_url=MIRROR+FEATURE_LAYERS[a.dataset]
    fields=LAYER_FIELDS[a.dataset]
    if a.dataset=='addresses' and a.point:
        die('addresses are points, so nothing sits exactly at --lat/--lon. Use --bbox for a small box, or the nz-place skill to find an address by its text.',2)
    metadata=arcgis_get(layer_url,{'f':'json'})
    expected='esriGeometryPoint' if a.dataset=='addresses' else 'esriGeometryPolygon'
    if metadata.get('geometryType')!=expected or metadata.get('objectIdField')!='OBJECTID':
        die(f'LINZ mirror schema changed: expected {expected} records with an OBJECTID field',6)
    missing=sorted(set(fields)-{f.get('name') for f in metadata.get('fields') or []})
    if missing: die(f"LINZ mirror schema changed: missing fields {', '.join(missing)}",6)
    edited=last_edit(metadata)
    # Ask for matching IDs first. A spatial query with a small resultRecordCount takes this
    # server 12-20 s in rural areas, because it walks the whole table looking for a few rows.
    if a.point: shape={'geometry':f'{a.point[0]},{a.point[1]}','geometryType':'esriGeometryPoint'}
    else: shape={'geometry':','.join(map(str,a.bbox)),'geometryType':'esriGeometryEnvelope'}
    found=arcgis_get(layer_url+'/query',{'where':'1=1',**shape,'inSR':4326,
        'spatialRel':'esriSpatialRelIntersects','f':'json','returnIdsOnly':'true'})
    ids=found.get('objectIds',False)
    if ids is None: ids=[]
    if not isinstance(ids,list) or any(not isinstance(i,int) for i in ids) or found.get('exceededTransferLimit'):
        die('invalid LINZ mirror response: missing or incomplete object ID list',6)
    ids=sorted(ids); total=len(ids); wanted=ids[:a.limit]
    records=[]
    page_size=min(PAGE_SIZE,metadata.get('maxRecordCount') or PAGE_SIZE)
    for start in range(0,len(wanted),page_size):
        batch=wanted[start:start+page_size]
        page=arcgis_get(layer_url+'/query',{'objectIds':','.join(map(str,batch)),'f':'geojson',
            'outFields':','.join(fields),'returnGeometry':'true','outSR':4326})
        features=page.get('features')
        if page.get('type')!='FeatureCollection' or not isinstance(features,list) or not features:
            die('invalid LINZ mirror response: expected a non-empty GeoJSON feature page',6)
        if any(not isinstance(f,dict) or f.get('type')!='Feature' or not isinstance(f.get('properties'),dict) for f in features):
            die('invalid LINZ mirror response: malformed GeoJSON feature',6)
        if any(set(fields)-set(f['properties']) for f in features):
            die('invalid LINZ mirror response: expected fields are missing',6)
        if sorted(f['properties']['OBJECTID'] for f in features)!=batch:
            die('LINZ mirror returned a different set of features than it listed; try again',5)
        records.extend(sorted(features,key=lambda f:f['properties']['OBJECTID']))
    # The rows are looked up by ID, and a refresh can give an ID to another parcel or address, or leave the ID list empty.
    if last_edit(arcgis_get(layer_url,{'f':'json'}))!=edited:
        die('LINZ mirror was refreshed while it was being read; try again',5)
    for feature in records:
        feature['properties']={k:feature['properties'][k] for k in fields}
        if isinstance(feature['properties'].get('issue_date'),(int,float)):
            feature['properties']['issue_date']=(dt.datetime(1970,1,1)+dt.timedelta(milliseconds=feature['properties']['issue_date'])).date().isoformat()
    provenance=feature_provenance(layer_url,metadata)
    for feature in records: feature['properties'].update(provenance)
    notes=['Features intersect the area asked for; polygon boundaries are not clipped.',
           'latest_data is the mirror data edit time, not an imagery capture date.']
    if a.dataset=='titles': notes.append('number_owners is a count. Owner names are not in this source and are never returned; order a title from LINZ for those.')
    payload={'kind':'features','dataset':a.dataset,'bbox':a.bbox,
             **({'point':{'lat':a.point[1],'lon':a.point[0]}} if a.point else {}),'returned':len(records),
             'total_matching':total,'limit':a.limit,'truncated':len(records)<total,**provenance,
             'notes':notes}
    if a.format=='geojson':
        payload['query_bbox']=payload.pop('bbox')
        payload.update({'type':'FeatureCollection','features':records})
        out(payload,True)
    else:
        payload['records']=records
        out(payload,a.json)


def cmd_feature_layers(a):
    layers=[]
    for dataset,path in FEATURE_LAYERS.items():
        url=MIRROR+path; metadata=arcgis_get(url,{'f':'json'})
        layers.append({'dataset':dataset,'name':metadata['name'],'status':'available',
                       **feature_provenance(url,metadata)})
    layers.append({'dataset':'parcels','status':'unsupported',
                   'note':'No NZ Parcels service is published in the verified public mirror; primary parcels are a different dataset.'})
    out({'kind':'feature-layers','source_url':MIRROR,'layers':layers},a.json)


def main():
    p=argparse.ArgumentParser(description='Query LINZ Data Service public catalogue')
    sub=p.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('search'); s.add_argument('query'); s.add_argument('--limit',type=int,default=10); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_search)
    s=sub.add_parser('layer'); s.add_argument('id'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_layer)
    s=sub.add_parser('services'); s.add_argument('id'); s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_services)
    s=sub.add_parser('features',help='Query keyless LINZ mirror features in a bbox or at a point')
    s.add_argument('dataset',choices=(*FEATURE_LAYERS,'parcels'))
    s.add_argument('--bbox',type=bbox_value,help='minLon,minLat,maxLon,maxLat (WGS84), at most 1 degree wide/high')
    s.add_argument('--lat',type=float,help='WGS84 latitude; with --lon, returns what covers that point')
    s.add_argument('--lon',type=float,help='WGS84 longitude')
    s.add_argument('--limit',type=feature_limit,default=100,help=f'maximum features, 1-{MAX_LIMIT}')
    s.add_argument('--format',choices=('json','geojson'),default='json')
    s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_features)
    s=sub.add_parser('feature-layers',help='Inspect verified public mirror layer availability')
    s.add_argument('--json',action='store_true'); s.set_defaults(func=cmd_feature_layers)
    a=p.parse_args()
    if a.cmd=='features':
        a.point=None
        if a.lat is not None or a.lon is not None:
            if a.bbox or a.lat is None or a.lon is None: p.error('give either --bbox or both --lat and --lon')
            if not (-90<=a.lat<=90 and -180<=a.lon<=180): p.error('--lat must be -90 to 90 and --lon -180 to 180')
            a.point=(a.lon,a.lat)
        elif not a.bbox: p.error('features needs --bbox, or --lat and --lon')
    a.func(a)
if __name__=='__main__': main()
