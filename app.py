from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from ui.catalog_page import cancel_catalog_job, musical_list
from ui.guide_page import guide_page
from ui.venue_page import venue_page

st.set_page_config(page_title="뮤지컬 가이드", page_icon="🎭", layout="wide")
PAGES = ["홈", "뮤지컬 모아보기", "뮤지컬 공연장 정보", "뮤지컬 알쓸신잡"]


def go_to(page):
    st.session_state.page = page


def home():
    st.title("📜 뮤지컬 입문자를 위한 가이드")
    st.subheader("""_"뮤지컬 공연을 고르고, 예매처까지 한 번에"_""")
    st.write("""
             뮤지컬을 처음 고를 때는 낯선 용어와 여러 예매처에 흩어진 정보 때문에 공연을 비교하기 어렵습니다.
             이 웹앱은 뮤지컬 입문자들을 위해 아래와 같은 기능을 담았습니다.""")
    st.info("""
        - **뮤지컬 모아보기**에서는 **서울**에서 열리는 뮤지컬의 기간, 공연장, 좌석별 가격과 예매 링크 등의 정보를 모아 보여줍니다.
        - **공연장 정보**에서는 공연장의 위치와 근처 맛집에 대한 검색 결과를 확인할 수 있습니다.
        - **알쓸신잡**에서는 뮤지컬 관련 여러 용어의 의미, 뮤지컬의 종류, 좌석 고르는 tip을 확인할 수 있습니다.
        """)
    st.subheader("사용 방법")
    st.markdown(
        "1. **뮤지컬 모아보기**에서 NOL과 예스24에서 판매하는 공연 목록을 모아볼 수 있습니다.\n"
        "2. **관람일·지역·예산·특별 티켓**으로 후보를 좁힙니다. 각 카드에서 공연기간, 좌석별 가격과 예매 링크를 확인합니다.\n"
        "3. **뮤지컬 공연장 정보**에서 주소와 지도, 공연장 주변 맛집 관련 네이버 블로그 글을 확인합니다.\n"
        "4. **뮤지컬 알쓸신잡**에서 궁금한 용어의 뜻, 종류와 자리 설명을 확인합니다. **자리 설명 페이지를 미리 보고 예매하는 것을 추천드립니다.**"
    )
    st.subheader("주요 기능 바로가기")
    st.button("뮤지컬 모아보기 열기", on_click=go_to, args=("뮤지컬 모아보기",), type="primary")
    st.button("뮤지컬 용어 검색", on_click=go_to, args=("뮤지컬 알쓸신잡",), type="primary")

def main():
    page = st.sidebar.radio("메뉴", PAGES, key="page")
    if page != "뮤지컬 모아보기":
        cancel_catalog_job()
    if page == "홈":
        home()
    elif page == "뮤지컬 모아보기":
        musical_list()
    elif page == "뮤지컬 공연장 정보":
        venue_page()
    else:
        guide_page()


if __name__ == "__main__":
    main()
