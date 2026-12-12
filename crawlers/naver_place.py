"""네이버 지도 검색 URL과 장소 상세 문서를 해석합니다."""

import json
import re
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

from bs4 import BeautifulSoup

from services.catalog import normalized
from services.place_coordinates import PLACE_PATH, naver_coordinates, place_nodes
from services.venues import ADDRESS_PARTS, address_search_term, venue_building

MAP_HOME = "https://map.naver.com/p"
MAP_HOSTS = {"map.naver.com", "pcmap.place.naver.com", "m.place.naver.com", "place.naver.com"}
MAP_PLACE_TITLE = "#_title .GHAhO, .GHAhO, .Fc1rA"
MAP_PLACE_ADDRESS = "span.pz7wy"


@dataclass
class MapMatch:
    name: str
    address: str
    precise: bool
    point: tuple[float, float] | None = None
    place_id: str = ""


def naver_map_link(value):
    try:
        url = urlsplit(value)
    except ValueError:
        return ""
    if url.scheme != "https" or not url.path:
        return ""
    host = url.netloc.lower()
    if host == "naver.me" and re.fullmatch(r"/[A-Za-z0-9]+/?", url.path):
        return value
    if host in MAP_HOSTS and (url.path.startswith(("/p/search/", "/search/")) or PLACE_PATH.search(url.path)):
        return value
    return ""


def place_id_from_link(value):
    if naver_map_link(value):
        match = PLACE_PATH.search(urlsplit(value).path)
        if match:
            return match[1]
    return ""


def map_url(query):
    return naver_map_link(query) or f"{MAP_HOME}/search/{quote(query, safe='')}"


def place_url(match, query):
    if match.place_id:
        return f"{MAP_HOME}/entry/place/{match.place_id}"
    if naver_map_link(query) and urlsplit(query).netloc.lower() == "naver.me":
        return query
    return map_url(venue_building(match.name) or query)


def precise_address(text):
    match = ADDRESS_PARTS.search(address_search_term(text))
    return match[0] if match else ""


def structured_address(soup, place_id, name):
    addresses = set()
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or script.get_text())
        except (ValueError, TypeError):
            continue
        for node in place_nodes(data):
            node_url = node.get("url") or node.get("@id")
            node_id = place_id_from_link(node_url) if isinstance(node_url, str) else ""
            if node_id and place_id:
                if node_id != place_id:
                    continue
            elif not name or normalized(str(node.get("name") or "")) != normalized(name):
                continue
            address = node.get("address")
            if isinstance(address, dict):
                address = " ".join(str(address.get(key) or "") for key in
                                   ("addressRegion", "addressLocality", "streetAddress")).strip()
            if isinstance(address, str) and precise_address(address):
                addresses.add(address)
    return next(iter(addresses)) if len(addresses) == 1 else ""


def parse_map_detail(html, *, detail_frame=False, place_id="", fallback_name=""):
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one(MAP_PLACE_TITLE) or soup.select_one("#_title span")
    address = soup.select_one(MAP_PLACE_ADDRESS)
    if detail_frame or place_id or (title and address):
        canonical = soup.select_one('link[rel="canonical"][href], meta[property="og:url"][content]')
        if canonical and not place_id:
            place_id = place_id_from_link(canonical.get("href") or canonical.get("content", ""))
        if address is None:
            address = soup.select_one(".LDgIH, [itemprop='streetAddress']")
    shown = (address.get("content") or address.get_text(" ", strip=True)) if address else ""
    name = title.get_text(" ", strip=True) if title else ""
    if not name and (detail_frame or place_id):
        if metadata := soup.select_one('meta[property="og:title"][content]'):
            name = metadata.get("content", "").split(" : 네이버", 1)[0].strip()
            if name in {"네이버 지도", "네이버 플레이스"}:
                name = ""
        name = name or fallback_name

    if not shown and (detail_frame or place_id or title):
        shown = structured_address(soup, place_id, name)
    if not ((name and shown) or place_id):
        return None
    document_path = f"/place/{place_id}/" if place_id else ""
    point = naver_coordinates(soup, name, document_path)
    return MapMatch(name, shown, bool(precise_address(shown)), point, place_id)
