import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pydeck as pdk
import streamlit as st
from selenium.common.exceptions import WebDriverException

from ui.catalog_page import active_shows
from crawlers.naver import crawl_blog, map_url, search_venue
from services.venues import known_venue_point, ticket_venue_address, valid_seoul_point

CORE_ADDRESS_RE = re.compile(
    r"^(서울(?:특별시|시)?\s+[가-힣]+구\s+(?:[가-힣0-9]+동\s+)?[가-힣0-9·.-]+(?:로|길|동)\s+\d+(?:-\d+)?)"
)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_blog(venue):
    return crawl_blog(venue)


@st.cache_data(ttl=86400, show_spinner=False)
def cached_naver_venue(query):
    return search_venue(query)


def _address_candidates(address):
    clean = re.sub(r"\([^)]*\)", " ", address or "")
    clean = " ".join(clean.split()).strip()
    if not clean:
        return []
    candidates = [clean]
    if match := CORE_ADDRESS_RE.match(clean):
        core = match[1].strip()
        if core and core not in candidates:
            candidates.append(core)
    return candidates


def _arcgis_geocode(query):
    url = "https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?" + urlencode({
        "SingleLine": query,
        "countryCode": "KOR",
        "maxLocations": 1,
        "outSR": 4326,
        "f": "json",
    })
    req = Request(url, headers={"User-Agent": "MusicalGuideApp/1.0"})
    try:
        with urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for candidate in data.get("candidates", []):
            loc = candidate.get("location") or {}
            if point := valid_seoul_point(loc.get("y"), loc.get("x")):
                return point
    except Exception:
        return None
    return None


def _nominatim_geocode(query):
    url = "https://nominatim.openstreetmap.org/search?" + urlencode({
        "q": query,
        "format": "json",
        "limit": 1,
        "countrycodes": "kr",
    })
    req = Request(url, headers={"User-Agent": "MusicalGuideApp/1.0"})
    try:
        with urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data:
            return valid_seoul_point(data[0].get("lat"), data[0].get("lon"))
    except Exception:
        return None
    return None


def geocode_address(address):
    candidates = _address_candidates(address)
    if not candidates:
        return None
    cache = st.session_state.setdefault("_geocode_cache", {})
    key = candidates[0]
    if key in cache:
        return cache[key]
    for query in candidates:
        point = _arcgis_geocode(query) or _nominatim_geocode(query)
        if point:
            cache[key] = point
            return point
    return None


def resolve_venue_point(result, name, address):
    if result and result.point:
        return result.point, "네이버 지도"
    if known := known_venue_point(name):
        return known, "주요 공연장 기본 좌표"
    if geocoded := geocode_address(address):
        return geocoded, "주소 기반 위치 변환"
    return None, ""


def draw_map(point):
    latitude, longitude = point
    layer = pdk.Layer(
        "ScatterplotLayer",
        [{"latitude": latitude, "longitude": longitude}],
        get_position="[longitude, latitude]", get_radius=14, radius_min_pixels=8,
        get_fill_color=[202, 35, 79, 220], pickable=True,
    )
    view = pdk.ViewState(latitude=latitude, longitude=longitude, zoom=15.8)
    st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view,
                             map_provider="carto", map_style="light"),
                    height=340)


def fetch_naver_venue(query):
    with st.spinner("네이버 지도에서 공연장 주소를 확인하고 있습니다."):
        try:
            st.session_state.venue_result = cached_naver_venue(query)
        except (WebDriverException, RuntimeError):
            pass
        finally:
            st.session_state.venue_naver_tried = True


def lookup_venue(query):
    query = query.strip()
    st.session_state.venue_query = query
    st.session_state.venue_result = None
    st.session_state.venue_naver_tried = False
    if not query:
        return
    ticket_addr = ticket_venue_address(query, active_shows())
    if known_venue_point(query) or (ticket_addr and geocode_address(ticket_addr)):
        return
    fetch_naver_venue(query)


def venue_page():
    st.title("뮤지컬 공연장 정보")
    st.write("공연장 위치와 근처 맛집 정보를 조회할 수 있습니다.")
    from_card = st.session_state.pop("venue_from_card", "")
    if from_card:
        st.session_state.venue_input = from_card
    with st.form("venue_search"):
        query = st.text_input("공연장명", placeholder="공연장 이름을 입력하세요",
                              max_chars=90, key="venue_input")
        submitted = st.form_submit_button("공연장 찾기")
    if from_card or submitted:
        lookup_venue(from_card or query)
    query = st.session_state.get("venue_query", "")
    if not query:
        return
    result = st.session_state.get("venue_result")
    naver_tried = st.session_state.get("venue_naver_tried", False)
    name = result.name if result else query
    address = result.address if result else ticket_venue_address(query, active_shows())
    st.subheader(name)
    st.text(address or "주소 미확인")
    if result:
        st.caption("네이버 지도 첫 번째 검색결과" + ("" if result.precise else " · 상세 번지 미확인"))
    elif address:
        st.caption("예매처에서 수집한 주소입니다.")
    elif naver_tried:
        st.warning("네이버 지도 검색결과에서 주소를 읽지 못했습니다.")
    else:
        if st.button("네이버 지도에서 상세 주소 불러오기"):
            fetch_naver_venue(query)
            st.rerun()
    point, point_source = resolve_venue_point(result, name, address)
    if point:
        draw_map(point)
        st.caption(f"좌표 출처 · {point_source}")
    elif address:
        st.caption("주소는 확인했습니다. 위도·경도를 찾지 못해 앱에 지도를 표시할 수 없습니다.")
    st.link_button("네이버 지도에서 보기", map_url(query))
    st.subheader("공연장 근처 맛집 추천")
    st.caption("네이버 블로그의 상위 5개 글을 표시합니다.")
    search_url = "https://section.blog.naver.com/Search/Post.naver?" + urlencode(
        {"pageNo": 1, "rangeType": "ALL", "orderBy": "sim", "keyword": f"{name} 근처 맛집 내돈내산"}
    )
    if st.button("네이버 블로그 글 불러오기"):
        with st.spinner("네이버 블로그 검색 결과를 불러오는 중입니다."):
            try:
                st.session_state[f"blog:{name}"] = cached_blog(name)
            except (WebDriverException, RuntimeError):
                st.session_state[f"blog:{name}"] = []
    posts = st.session_state.get(f"blog:{name}")
    if posts == []:
        st.warning("블로그 결과를 읽지 못했습니다. 아래 버튼에서 검색 결과를 확인할 수 있습니다.")
    for title, link in posts or []:
        st.link_button(title, link)
    st.link_button("네이버 블로그 검색 열기", search_url)
