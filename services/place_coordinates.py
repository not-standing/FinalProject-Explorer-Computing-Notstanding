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
CENTER_PARAM = re.compile(r"^(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)(?:,|$)")


def _name_matches(candidate, target, *, allow_partial=False):
    c = normalized(str(candidate or ""))
    t = normalized(str(target or ""))
    if not c or not t:
        return False
    if c == t:
        return True
    return allow_partial and len(t) >= 2 and (t in c or c in t)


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
    exact_points, partial_points = [], []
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
            if _name_matches(item_name, place_name, allow_partial=False):
                exact_points.append(point)
            elif _name_matches(item_name, place_name, allow_partial=True):
                partial_points.append(point)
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
            if _name_matches(item_name, place_name, allow_partial=False):
                exact_points.append(point)
            elif _name_matches(item_name, place_name, allow_partial=True):
                partial_points.append(point)
    for candidates in (exact_points, partial_points):
        unique = list(dict.fromkeys(candidates))
        if unique:
            return unique[0]
    return None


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
    points_by_id, points_by_exact_name, points_by_partial_name, fallback_points = [], [], [], []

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
        elif _name_matches(state_name, place_name, allow_partial=False):
            points_by_exact_name.append(point)
        elif _name_matches(state_name, place_name, allow_partial=True):
            points_by_partial_name.append(point)
        else:
            fallback_points.append(point)

    for candidates in (points_by_id, points_by_exact_name, points_by_partial_name, fallback_points):
        unique = list(dict.fromkeys(candidates))
        if unique:
            return unique[0]
    return None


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

    points_by_id, points_by_exact_name, points_by_partial_name, fallback_points = [], [], [], []
    for payload in payloads:
        for item in _walk_json_nodes(payload):
            point = _extract_point_from_dict(item)
            if point is None:
                continue
            item_id = str(item.get("id") or item.get("placeId") or "")
            item_name = item.get("name") or item.get("placeName") or item.get("title") or ""
            if place_id and item_id == place_id:
                points_by_id.append(point)
            elif _name_matches(item_name, place_name, allow_partial=False):
                points_by_exact_name.append(point)
            elif _name_matches(item_name, place_name, allow_partial=True):
                points_by_partial_name.append(point)
            elif any(k in item for k in ("name", "placeName", "address", "roadAddress")):
                fallback_points.append(point)

    for candidates in (points_by_id, points_by_exact_name, points_by_partial_name, fallback_points):
        unique = list(dict.fromkeys(candidates))
        if unique:
            return unique[0]
    return None


def route_coordinates(soup, place_name):
    exact_points, partial_points, fallback_points = [], [], []
    for link in soup.select('a[href^="nmap://"], a[href*="map.naver.com"]'):
        parsed = urlsplit(link.get("href", ""))
        params = parse_qs(parsed.query)
        dname = params.get("dname", [""])[0] or params.get("title", [""])[0]
        point = None
        for lat_key, lng_key in (("dlat", "dlng"), ("elat", "elng"), ("lat", "lng")):
            point = valid_seoul_point(params.get(lat_key, [None])[0], params.get(lng_key, [None])[0])
            if point:
                break
        if not point and "c" in params:
            if match := CENTER_PARAM.match(params["c"][0]):
                point = valid_seoul_point(match[2], match[1])
        if not point:
            continue
        if _name_matches(dname, place_name, allow_partial=False):
            exact_points.append(point)
        elif _name_matches(dname, place_name, allow_partial=True):
            partial_points.append(point)
        else:
            fallback_points.append(point)

    for node in soup.select("[data-lat][data-lng], [data-latitude][data-longitude]"):
        lat = node.get("data-lat") or node.get("data-latitude")
        lng = node.get("data-lng") or node.get("data-longitude")
        if point := valid_seoul_point(lat, lng):
            fallback_points.append(point)

    for candidates in (exact_points, partial_points, fallback_points):
        unique = list(dict.fromkeys(candidates))
        if unique:
            return unique[0]
    return None


def naver_coordinates(soup, place_name, document_path=""):
    return (
        structured_coordinates(soup, place_name)
        or apollo_coordinates(soup, place_name, document_path)
        or script_state_coordinates(soup, place_name, document_path)
        or route_coordinates(soup, place_name)
    )
