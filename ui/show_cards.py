from html import escape

import streamlit as st

from services.catalog import price_details, price_range, status


def open_venue(venue):
    st.session_state.venue_from_card = venue
    st.session_state.page = "뮤지컬 공연장 정보"


def field(label, value=""):
    st.html(f"<strong>{label}:</strong> {escape(value or '미확인')}", width="content")


def format_offer_prices(show):
    if len(show.prices_by_offer) > 1:
        return "\n".join(
            f"[{offer}] " + ", ".join(f"{seat} {amount:,}원" for seat, amount in items)
            for offer, items in show.prices_by_offer.items()
        )
    return price_details(show)


def show_card(show, today, index):
    with st.container(border=True):
        poster, body = st.columns([1, 3], gap="small", vertical_alignment="top")
        with poster:
            if show.poster:
                st.image(show.poster, width=105)
            else:
                st.caption("포스터 미확인")
        with body:
            with st.container(gap="small"):
                field("공연명", show.title)
                with st.container(horizontal=True, vertical_alignment="center", gap="small"):
                    venue = f"{show.venue} ({show.area})" if show.area else show.venue
                    field("공연장", venue)
                    if show.venue:
                        st.button("공연장 위치 보기", key=f"venue_{index}",
                                  on_click=open_venue, args=(show.venue,))
                period = show.period or "미확인"
                if show.dates:
                    period += f" ({status(show, today)})"
                field("공연기간", period)
                field("가격", price_range(show) if show.prices else "")
                field("관람등급", show.grade)
                field("관람시간", show.duration)
                with st.container(horizontal=True, vertical_alignment="center", gap="small"):
                    if show.links:
                        st.html("<strong>예매하기:</strong>", width="content")
                        for label, url in show.links.items():
                            st.link_button(label.replace("예스24", "YES24"), url)
                    else:
                        field("예매하기")
            if show.prices:
                with st.expander("좌석별 가격"):
                    st.text(format_offer_prices(show))


def list_page_number(total, filters):
    if st.session_state.get("catalog_page_filters") != filters:
        st.session_state.catalog_page_filters = filters
        st.session_state.catalog_page_number = 1
    return min(st.session_state.get("catalog_page_number", 1), total)


def select_page(page):
    st.session_state.catalog_page_number = page


def page_buttons(current, total):
    if total <= 1:
        return
    first = max(1, min(current - 2, total - 4))
    last = min(total, first + 4)
    with st.container(horizontal=True, horizontal_alignment="center", gap="small"):
        if first > 1:
            st.button("이전", key="catalog_prev", on_click=select_page, args=(first - 1,))
        for page in range(first, last + 1):
            st.button(str(page), key=f"catalog_number_{page}", help=f"{page}페이지",
                      type="primary" if page == current else "secondary",
                      on_click=select_page, args=(page,))
        if last < total:
            st.button("다음", key="catalog_next", on_click=select_page, args=(last + 1,))
