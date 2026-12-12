from pathlib import Path

import streamlit as st

from services.guide import SEATS, TYPES, glossary_html, search_terms
from crawlers.naver import search_url


def reset_glossary_search():
    st.session_state.glossary_query = ""


def glossary_page():
    query = st.text_input("뮤지컬 용어 검색", placeholder="예: 넘버, 송스루, 통로석",
                          max_chars=80, key="glossary_query").strip()
    if not query:
        html = glossary_html()
        if hasattr(st, "iframe"):
            st.iframe(html, height=500)
        else:
            import streamlit.components.v1 as components
            components.html(html, height=500)
        return

    st.button("전체 목록 보기", on_click=reset_glossary_search)
    matches = search_terms(query)
    if matches:
        for term, definition in matches:
            st.markdown(f"**{term}**")
            st.write(definition)
        return

    st.info("용어 목록에서 일치하는 항목을 찾지 못했습니다.")
    st.link_button("네이버에서 검색하기", search_url(query))


def guide_page():
    topic = st.sidebar.radio("뮤지컬 알쓸신잡", ["용어", "종류", "자리 설명"], key="guide_topic")
    st.title("뮤지컬 알쓸신잡")
    st.subheader(topic)
    if topic == "용어":
        glossary_page()
    elif topic == "종류":
        st.write("아래를 클릭해 뮤지컬의 여러 종류를 확인해보세요.")
        for category, columns in TYPES:
            headers, definitions, examples = zip(*columns)
            table = (
                ("구분", *headers),
                ("---",) * (len(headers) + 1),
                ("설명", *definitions),
                ("예시", *examples),
            )
            with st.expander(category):
                st.markdown("\n".join("| " + " | ".join(row) + " |" for row in table))
    else:
        st.write("💡**자리 고르기 Tip!** ")
        st.info(
            "\n- 배우의 표정이 중요하면 1층 중앙부터, 군무와 무대 전체가 중요하면 2층 중앙부터 살펴보세요."
            "\n- 1열은 목이 아플 수 있으니 배우들과 눈높이가 맞는 자리를 원하신다면 4~7열 정도의 중간 자리를 추천합니다."
            "\n- 대극장의 경우, 1층 12열 뒤나 2층 이상부터는 오페라글래스가 없으면 배우 표정이 거의 안 보일 수 있습니다."
            "\n- 중소극장은 10열 이내면 대부분 잘 보입니다.")
        st.write("🔍**자리 후기 보러가기**")
        st.link_button("공연장별 좌석 후기 사이트 바로가기", "https://musicalseeya.com/")
        st.html('<p style="text-align:left; font-size:0.9rem;">사이트에서 극이나 극장을 검색하면 관객이 남긴 좌석별 후기를 볼 수 있습니다.</p>')
        
        floors, chart, blocks = st.columns([1, 1.65, 1.15], gap="medium")
        with floors:
            st.markdown("### 층별 특징")
            for name, description in SEATS[:3]:
                st.markdown(f"**{name}**")
                st.write(description)
        with chart:
            st.markdown("### 좌석 배치도")
            st.image(str(Path(__file__).resolve().parent.parent / "assets" / "seating_chart.png"),
                     caption="좌석 구역과 통로를 설명하기 위한 예시 배치도입니다.")
        with blocks:
            st.markdown("### 블록과 통로")
            for name, description in SEATS[3:]:
                st.markdown(f"**{name}**")
                st.write(description)
