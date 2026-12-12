"""공개 장소 상세 문서에 실린 동일 장소의 좌표를 읽습니다."""

import json
import re
from urllib.parse import parse_qs, urlsplit

from services.catalog import normalized
from services.venues import valid_seoul_point

APOLLO_ASSIGNMENT = re.compile(r"\bwindow\.__APOLLO_STATE__\s*=\s*")
JSON_ASSIGNMENT = re.compile(
    r"\b(?:window\.__APOLLO_STATE__|window\.__INITIAL_STATE__|window\.__PLACE_STATE__)\s*=\s*"
)
PLACE_PATH = re.compile(r"/(?:place|restaurant|cafe|accommodation|hairshop|hospital)/(\d+)(?:/|$)")
PLACE_TYPES = {"PlaceDetailBase", "PlaceDetail", "Place", "PlaceSummary", "PlaceBase", "BusinessBase"}


def _name_matches(candidate, target):
    candidate_name = normalized(str(candidate or ""))
    return bool(candidate_name and candidate_name == normalized(target))


def _unique_point(points):
    unique = set(points)
    return next(iter(unique)) if len(unique) == 1 else None


def _extract_point_from_dict(item):
    if not isinstance(item, dict):
        return None
    for lat_key, lng_key in (("y", "x"), ("lat", "lng"), ("latitude", "longitude")):
        if point := valid_seoul_point(item.get(lat_key), item.get(lng_key)):
            return point
    for nested_key in ("coordinate", "coords", "position", "location", "geo"):
        nested = item.get(nested_key)
        if isinstance(nested, dict):
            for lat_key, lng_key in (("y", "x"), ("lat", "lng"), ("latitude", "longitude")):
                if point := valid_seoul_point(nested.get(lat_key), nested.get(lng_key)):
                    return point
    return None


def place_nodes(data):
    if isinstance(data, list):
        for entry in data:
            yield from place_nodes(entry)
    elif isinstance(data, dict):
        yield data
        for key in ("@graph", "mainEntity"):
            yield from place_nodes(data.get(key))


def structured_coordinates(soup, place_name):
    if not normalized(place_name):
        return None
    exact_points = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or script.get_text())
        except (TypeError, ValueError):
            continue
        for item in place_nodes(data):
            geo = item.get("geo")
            if not isinstance(geo, dict):
                continue
            point = valid_seoul_point(geo.get("latitude"), geo.get("longitude"))
            if not point:
                continue
            item_name = item.get("name", "")
            if _name_matches(item_name, place_name):
                exact_points.append(point)
    for geo in soup.select('[itemprop~="geo"][itemscope]'):
        place = geo.find_parent(attrs={"itemscope": True})
        title = place.select_one('[itemprop~="name"]') if place else None
        if title is None:
            continue
        latitude = geo.select_one('meta[itemprop~="latitude"][content]')
        longitude = geo.select_one('meta[itemprop~="longitude"][content]')
        if latitude and longitude:
            point = valid_seoul_point(latitude["content"], longitude["content"])
            if not point:
                continue
            item_name = title.get("content") or title.get_text(strip=True)
            if _name_matches(item_name, place_name):
                exact_points.append(point)
    return _unique_point(exact_points)


def apollo_state(soup):
    decoder = json.JSONDecoder()
    for script in soup.find_all("script", string=APOLLO_ASSIGNMENT):
        if match := APOLLO_ASSIGNMENT.search(script.string):
            try:
                state, _ = decoder.raw_decode(script.string[match.end():])
            except ValueError:
                continue
            if isinstance(state, dict):
                return state
    return {}


def apollo_coordinates(soup, place_name, document_path=""):
    place_match = PLACE_PATH.search(document_path)
    place_id = place_match[1] if place_match else ""
    points_by_id, points_by_exact_name = [], []

    for key, item in apollo_state(soup).items():
        kind, _, record_id = key.partition(":")
        if kind not in PLACE_TYPES or not isinstance(item, dict):
            continue
        point = _extract_point_from_dict(item)
        if point is None:
            continue
        state_name = item.get("name") or ""
        if place_id and (record_id == place_id or str(item.get("id")) == place_id):
            points_by_id.append(point)
        elif not place_id and _name_matches(state_name, place_name):
            points_by_exact_name.append(point)
    return _unique_point(points_by_id if place_id else points_by_exact_name)


def _walk_json_nodes(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk_json_nodes(value)
    elif isinstance(node, list):
        for entry in node:
            yield from _walk_json_nodes(entry)


def script_state_coordinates(soup, place_name, document_path=""):
    place_match = PLACE_PATH.search(document_path)
    place_id = place_match[1] if place_match else ""
    decoder = json.JSONDecoder()
    payloads = []

    next_data = soup.find("script", id="__NEXT_DATA__")
    if next_data and (next_data.string or next_data.get_text()):
        try:
            payloads.append(json.loads(next_data.string or next_data.get_text()))
        except ValueError:
            pass

    for script in soup.find_all("script", string=JSON_ASSIGNMENT):
        text = script.string or ""
        for match in JSON_ASSIGNMENT.finditer(text):
            try:
                parsed, _ = decoder.raw_decode(text[match.end():])
            except ValueError:
                continue
            if isinstance(parsed, (dict, list)):
                payloads.append(parsed)

    points_by_id, points_by_exact_name = [], []
    for payload in payloads:
        for item in _walk_json_nodes(payload):
            point = _extract_point_from_dict(item)
            if point is None:
                continue
            item_id = str(item.get("id") or item.get("placeId") or "")
            item_name = item.get("name") or item.get("placeName") or item.get("title") or ""
            if place_id and item_id == place_id:
                points_by_id.append(point)
            elif not place_id and _name_matches(item_name, place_name):
                points_by_exact_name.append(point)
    return _unique_point(points_by_id if place_id else points_by_exact_name)


def route_coordinates(soup, place_name):
    exact_points = []
    for link in soup.select('a[href^="nmap://"], a[href*="map.naver.com"]'):
        parsed = urlsplit(link.get("href", ""))
        params = parse_qs(parsed.query)
        dname = params.get("dname", [""])[0] or params.get("title", [""])[0]
        if not _name_matches(dname, place_name):
            continue
        for lat_key, lng_key in (("dlat", "dlng"), ("elat", "elng"), ("lat", "lng")):
            if point := valid_seoul_point(params.get(lat_key, [None])[0], params.get(lng_key, [None])[0]):
                exact_points.append(point)
                break
    return _unique_point(exact_points)


def naver_coordinates(soup, place_name, document_path=""):
    return (
        apollo_coordinates(soup, place_name, document_path)
        or script_state_coordinates(soup, place_name, document_path)
        or structured_coordinates(soup, place_name)
        or route_coordinates(soup, place_name)
    )
