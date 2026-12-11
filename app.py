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
PAGES = ["홈", "뮤지컬 목록", "뮤지컬 공연장 정보", "뮤지컬 알쓸신잡"]


def go_to(page):
    st.session_state.page = page


def home():
    st.title("뮤지컬 입문자를 위한 가이드")
    st.subheader("서울 공연을 고르고, 예매처까지 한 번에")
    st.write(
        "뮤지컬을 처음 고를 때는 낯선 용어와 여러 예매처에 흩어진 정보 때문에 "
        "공연을 비교하기 어렵습니다. 이 앱은 서울에서 열리는 뮤지컬의 기간, "
        "공연장, 좌석별 가격과 예매 링크를 모아 보여줍니다."
    )
    left, right = st.columns(2)
    with left:
        st.button("뮤지컬 목록 열기", on_click=go_to, args=("뮤지컬 목록",), type="primary")
    with right:
        st.button("뮤지컬 기본 용어 보기", on_click=go_to, args=("뮤지컬 알쓸신잡",))
    st.subheader("사용 방법")
    st.markdown(
        "1. **뮤지컬 목록**에서 ‘공연 목록 불러오기’를 누릅니다.\n"
        "2. **공연 상태·관람일·지역·예산**으로 후보를 좁힙니다. 각 카드에서 좌석별 가격과 ‘NOL’, ‘예스24’ 링크를 확인합니다.\n"
        "3. **뮤지컬 공연장 정보**에서 주소와 지도, 공연장 주변의 네이버 블로그 글을 확인합니다."
    )
    st.subheader("활용 포인트")
    st.write(
        "공연을 처음 보는 날이라면 ‘뮤지컬 알쓸신잡’에서 좌석과 예매 용어를 살펴보세요. "
        "친구와 후보를 비교할 때는 제목이나 공연장으로 검색하고, 필터링한 목록을 CSV로 내려받을 수 있습니다."
    )


def main():
    page = st.sidebar.radio("메뉴", PAGES, key="page")
    if page != "뮤지컬 목록":
        cancel_catalog_job()
    if page == "홈":
        home()
    elif page == "뮤지컬 목록":
        musical_list()
    elif page == "뮤지컬 공연장 정보":
        venue_page()
    else:
        guide_page()


if __name__ == "__main__":
    main()
