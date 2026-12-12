import json
import re
from html import escape
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pydeck as pdk
import streamlit as st
from selenium.common.exceptions import WebDriverException

from ui.catalog_page import active_shows
from crawlers.naver import crawl_blog
from crawlers.naver_map import MapChoices, search_venue
from crawlers.naver_place import map_url, naver_map_link, place_url
from services.venues import ADDRESS_PARTS, address_search_term, matches_address, ticket_venue_address, valid_seoul_point, venue_building


@st.cache_data(ttl=3600, show_spinner=False)
def cached_blog(venue):
    return crawl_blog(venue)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_naver_venue(query, selection=None):
    return search_venue(query, selection)


def _address_candidates(address):
    clean = re.sub(r"\([^)]*\)", " ", address or "")
    clean = " ".join(clean.split()).strip()
    preferred = address_search_term(clean)
    if not ADDRESS_PARTS.search(preferred):
        return []
    return list(dict.fromkeys((preferred, clean)))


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
            if not matches_address(query, candidate.get("address") or ""):
                continue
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
        "addressdetails": 1,
    })
    req = Request(url, headers={"User-Agent": "MusicalGuideApp/1.0"})
    try:
        with urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for candidate in data:
            address = candidate.get("address") or {}
            street = " ".join((address.get("road", ""), address.get("house_number", "")))
            candidate_address = street + ", " + (candidate.get("display_name") or "")
            if matches_address(query, candidate_address):
                return valid_seoul_point(candidate.get("lat"), candidate.get("lon"))
    except Exception:
        return None
    return None


@st.cache_data(ttl=3600, show_spinner=False)
def geocode_address(address):
    for query in _address_candidates(address):
        point = _arcgis_geocode(query) or _nominatim_geocode(query)
        if point:
            return point
    return None


def resolve_venue_point(result, address):
    if result and result.point:
        return result.point, "네이버 지도"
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


def fetch_naver_venue(query, selection=None):
    with st.spinner("네이버 지도에서 공연장 주소를 확인하고 있습니다."):
        try:
            return cached_naver_venue(query, selection)
        except (WebDriverException, RuntimeError):
            return None


def lookup_venue(query, card_address=""):
    query = query.strip()
    st.session_state.venue_query = query
    st.session_state.pop("venue_candidate", None)
    st.session_state.venue_blog_pending = bool(query)
    is_link = bool(naver_map_link(query))
    saved_address = card_address.strip()
    if not saved_address and query and not is_link:
        saved_address = ticket_venue_address(query, active_shows())
    search_query = query if is_link else venue_building(query)
    st.session_state.venue_saved_address = saved_address
    st.session_state.venue_search_query = search_query
    st.session_state.venue_result = fetch_naver_venue(search_query) if search_query and not saved_address else None


def choose_venue(query, choices):
    st.info("검색 결과에서 공연장 건물을 선택하세요.")
    with st.form("venue_candidate_select"):
        selection = st.selectbox(
            "검색된 공연장", choices.candidates, index=None, key="venue_candidate",
            placeholder="공연장을 선택하세요",
            format_func=lambda item: f"{item.name} · {item.area}" if item.area else item.name,
        )
        submitted = st.form_submit_button("선택한 공연장 보기")
    if submitted and selection:
        result = fetch_naver_venue(query, selection)
        if result and not isinstance(result, MapChoices):
            st.session_state.venue_result = result
            st.rerun()
        st.warning("선택한 장소의 정보를 불러오지 못했습니다. 네이버 지도에서 검색 결과를 열 수 있습니다.")
    st.link_button("네이버 지도에서 검색 결과 보기", map_url(query))


def venue_page():
    st.title("뮤지컬 공연장 정보")
    st.write("💡 공연장 위치와 근처 맛집 정보를 조회할 수 있습니다.")
    from_card = st.session_state.pop("venue_from_card", "")
    if from_card:
        card_venue, card_address = from_card
        st.session_state.venue_input = card_venue
    with st.form("venue_search"):
        query = st.text_input("공연장명 또는 네이버 지도 링크", placeholder="예시 두산아트센터",
                              max_chars=500, key="venue_input")
        submitted = st.form_submit_button("공연장 찾기")
    if from_card:
        lookup_venue(card_venue, card_address)
    elif submitted:
        lookup_venue(query)
    query = st.session_state.get("venue_query", "")
    if not query:
        return
    map_query = st.session_state.venue_search_query
    saved_address = st.session_state.venue_saved_address
    result = st.session_state.get("venue_result")
    if isinstance(result, MapChoices):
        choose_venue(map_query, result)
        return
    name = (result.name if result else "") or ("" if naver_map_link(query) else query)
    address = saved_address or (result.address if result else "")
    st.subheader(name or "공연장 상세")
    if address:
        st.text(address)
    if result and address:
        st.caption("네이버 지도 검색 결과" + ("" if result.precise else " · 상세 번지 미확인"))
    elif address:
        st.caption("예매처에서 수집한 주소입니다.")
    else:
        st.info("앱에서 주소를 불러오지 못했습니다. 아래 링크에서 네이버 지도의 정보를 확인할 수 있습니다.")
    point, point_source = resolve_venue_point(result, address)
    if point:
        draw_map(point)
        st.caption(f"좌표 출처 · {point_source}")
    elif address:
        st.caption("주소는 확인했습니다. 위도·경도를 찾지 못해 앱에 지도를 표시할 수 없습니다.")
    if saved_address:
        st.link_button("네이버 지도에서 공연장 보기", map_url(map_query))
    elif result:
        st.link_button("네이버 지도에서 장소 보기", place_url(result, map_query))
    else:
        st.link_button("네이버 지도에서 보기", map_url(map_query))
    if not name:
        return
    st.subheader("🔍 공연장 근처 맛집 추천")
    st.caption("""
        네이버 블로그 검색 결과를 최대 5개 보여드립니다. 글 제목을 누르면 원문이 열립니다. 
        공연장 근처 맛집 내돈내산'을 검색했을 때의 결과이며, 검색 결과에 따라 관련성이 부족한 정보가 제공될 수 있습니다.
        """)
    search_url = "https://section.blog.naver.com/Search/Post.naver?" + urlencode(
        {"pageNo": 1, "rangeType": "ALL", "orderBy": "sim", "keyword": f"{name} 근처 맛집 내돈내산"}
    )
    if st.session_state.pop("venue_blog_pending", False):
        with st.spinner("네이버 블로그 검색 결과를 불러오는 중입니다."):
            try:
                st.session_state[f"blog:{name}"] = cached_blog(name)
            except (WebDriverException, RuntimeError):
                st.session_state[f"blog:{name}"] = []
    posts = st.session_state.get(f"blog:{name}")
    if posts == []:
        st.warning("블로그 결과를 읽지 못했습니다. 아래 버튼에서 검색 결과를 확인할 수 있습니다.")
    if posts:
        items = [
            f'<li><a href="{escape(link, quote=True)}" target="_blank" rel="noopener noreferrer">'
            f'{escape(title)}</a></li>'
            for title, link in posts
        ]
        st.html("<ol>" + "".join(items) + "</ol>")
    st.link_button("네이버 블로그 검색 열기", search_url)
