import streamlit as st

from services.catalog import TICKET_TYPE_LABELS, catalog_csv, filter_shows, today_seoul
from services.catalog_cache import catalog_from_cache, read_cache, save_successes
from services.catalog_job import CatalogJob
from services.crawl_adapter import SOURCE_LABELS
from ui.show_cards import show_card, list_page_number, page_buttons
from crawlers.nol_crawling import NOL_URL
from crawlers.yes_crawling import YES_URL

COLLECTION_OPTIONS = {
    "NOL·YES24 모두 수집": ("nol", "yes24"),
    "NOL 공연만 수집": ("nol",),
    "YES24 공연만 수집": ("yes24",),
}


def cancel_catalog_job():
    job = st.session_state.get("catalog_job")
    if job is not None and not job.finished.is_set():
        job.cancel.set()


def start_catalog_job(sources):
    job = CatalogJob(sources)
    st.session_state.catalog_job = job
    job.thread.start()


def finish_catalog_job(job):
    for source in job.restricted:
        st.session_state[f"{source}_restricted"] = True
    if job.cancel.is_set():
        st.session_state.catalog_notice = ["페이지를 이동해 공연 목록 수집을 취소했습니다."]
        st.session_state.catalog_notes = []
        return

    warnings = list(job.warnings)
    if job.listings:
        try:
            snapshot = save_successes(job.listings)
        except OSError:
            warnings.append("새 공연 목록을 저장하지 못해 이전 목록을 표시합니다.")
        else:
            st.session_state.catalog_snapshot = catalog_from_cache(snapshot)
            st.session_state.catalog_page_number = 1
    st.session_state.catalog_notice = warnings
    st.session_state.catalog_notes = job.notes


@st.fragment(run_every=1)
def display_catalog_job():
    job = st.session_state.get("catalog_job")
    if job is None:
        return
    if job.finished.is_set():
        finish_catalog_job(job)
        del st.session_state.catalog_job
        st.rerun()
    if job.cancel.is_set():
        st.info("수집을 취소하고 브라우저를 정리하고 있습니다.")
    else:
        st.info(job.message)


def active_shows():
    if "catalog_snapshot" not in st.session_state:
        st.session_state.catalog_snapshot = catalog_from_cache(read_cache())
    return st.session_state.catalog_snapshot[0]


def sort_shows(shows, order, today):
    if order == "종료임박순":
        return sorted(shows, key=lambda s: (s.dates is None, s.dates[1] if s.dates else today, s.title))
    if order == "최저가순":
        return sorted(
            shows,
            key=lambda s: (not s.prices, min((amt for _, amt in s.prices), default=10**9), s.title),
        )
    if order == "제목순":
        return sorted(shows, key=lambda s: s.title)
    return sorted(shows, key=lambda s: (s.dates is None, s.dates or (today, today), s.title))


def musical_list():
    today = today_seoul()
    st.title("뮤지컬 모아보기")
    st.write("""
        **대표 뮤지컬 예매처인 NOL과 예스24티켓의 공연을 한곳에서 볼 수 있습니다.**
        \n 📌 최신 정보가 필요하면 **다시 수집**을 눌러 주세요. 선택한 예매처의 목록을 새로 불러옵니다.
        """)
    st.caption(
        "- NOL과 예스24티켓에서 공연 정보를 직접 불러옵니다. "
        "\n- 실행 환경에 따라 목록 수집 중 브라우저 창이 열릴 수 있으며, 상세 정보는 백그라운드에서 수집합니다. "
        "\n- **수집 도중 다른 메뉴로 이동하면 작업이 자동으로 취소됩니다.**"
        "\n- 오픈 예정인 공연은 가격 정보가 제대로 표시되지 않을 수 있습니다. 예매 상세 페이지에서 확인해주세요."
        "\n- 수집 설정에서 수집 대상을 선택할 수 있습니다."
    )
    job = st.session_state.get("catalog_job")
    nol_restricted = st.session_state.get("nol_restricted", False)
    yes24_restricted = st.session_state.get("yes24_restricted", False)
    with st.expander("수집 설정"):
        selection = st.radio("수집 대상", tuple(COLLECTION_OPTIONS), disabled=job is not None)
        if nol_restricted:
            st.caption("NOL의 접근 제한이 감지되어 이 세션에서 NOL 수집을 중단했습니다.")
        if yes24_restricted:
            st.caption("예스24티켓의 접근 제한이 감지되어 이 세션에서 예스24 수집을 중단했습니다.")

    sources = tuple(
        source for source in COLLECTION_OPTIONS[selection]
        if not st.session_state.get(f"{source}_restricted", False)
    )

    disabled = job is not None or not sources
    shows = active_shows()
    has_shows = bool(shows)
    with st.container(horizontal=True, gap="small"):
        load = st.button("공연 목록 불러오기", type="primary", disabled=disabled or has_shows)
        refresh = st.button("다시 수집", disabled=disabled or not has_shows)
        st.link_button("NOL 사이트 바로가기", NOL_URL)
        st.link_button("예스24티켓 사이트 바로가기", YES_URL)
    if load or refresh:
        start_catalog_job(sources)
        st.rerun()
    if job is not None:
        display_catalog_job()

    for warning in st.session_state.get("catalog_notice", []):
        st.warning(warning)
    for note in st.session_state.get("catalog_notes", []):
        st.caption(note)
    dates = st.session_state.catalog_snapshot[1]
    if dates:
        st.caption("마지막 수집 성공일 · " + " / ".join(
            f"{label} {dates[source]:%Y.%m.%d}" if source in dates else f"{label} 저장 기록 없음"
            for source, label in SOURCE_LABELS.items()
        ))
    if not shows:
        st.write("공연 목록을 불러오면 여기에서 좌석별 가격과 예매처를 확인할 수 있습니다.")
        return

    phase = st.radio("공연 상태", ["전체", "현재 공연중", "공연예정"], horizontal=True)
    ticket_types = st.multiselect(
        "특별 할인 티켓(비지정석, 로터리 티켓 등)", tuple(TICKET_TYPE_LABELS), format_func=TICKET_TYPE_LABELS.__getitem__,
        placeholder="선택하지 않으면 전체 표시",
        help="여러 종류를 고르면 그중 하나 이상에 해당하는 공연을 표시합니다.",
    )
    areas = ["전체", *sorted({show.area for show in shows if show.area})]
    date_col, area_col, sort_col, keyword_col = st.columns([1.1, 1, 1, 1.4])
    visit = date_col.date_input(
        "관람일", value=None, min_value=today.replace(year=today.year - 5, day=1),
        max_value=today.replace(year=today.year + 5, day=1), format="YYYY.MM.DD",
        help="선택한 날짜가 공연 시작일과 종료일 사이에 있는 공연을 보여줍니다.",
    )
    selected_area = area_col.selectbox("지역", areas)
    sort_order = sort_col.selectbox("정렬", ["개막일순", "종료임박순", "최저가순", "제목순"])
    keyword = keyword_col.text_input("제목·공연장 검색")
    budget = None
    if st.checkbox("가격대 선택"):
        highest = max((amount for show in shows for _, amount in show.prices), default=200000)
        limit = max(5000, ((highest + 4999) // 5000) * 5000)
        budget = st.slider("좌석 가격 (원)", 0, limit, (0, limit), step=1000)
        st.caption("선택한 가격 범위에 해당하는 좌석이 하나 이상 있는 공연을 표시합니다.")
    if visit:
        st.caption("공연기간 기준으로 찾았습니다. 선택한 날의 휴연 여부·공연 회차·잔여석은 예매처에서 확인하세요.")
    filtered = filter_shows(shows, today, phase, visit, budget, keyword, ticket_types)
    if selected_area != "전체":
        filtered = [show for show in filtered if show.area == selected_area]
    filtered = sort_shows(filtered, sort_order, today)
    st.write(f"**{len(filtered)}개 공연**")
    if not filtered:
        st.info("선택한 조건에 해당하는 공연이 없습니다.")
        return
    st.download_button("검색 결과 CSV 내려받기", catalog_csv(filtered),
                       "seoul_musicals.csv", "text/csv")
    page_size = 12
    pages = (len(filtered) - 1) // page_size + 1
    page = list_page_number(pages, (phase, visit, selected_area, sort_order, budget, keyword, tuple(ticket_types)))
    start = (page - 1) * page_size
    cards = filtered[start:start + page_size]
    for offset in range(0, len(cards), 2):
        columns = st.columns(2, gap="medium")
        for column, index in zip(columns, range(offset, min(offset + 2, len(cards)))):
            with column:
                show_card(cards[index], today, start + index)
    page_buttons(page, pages)
