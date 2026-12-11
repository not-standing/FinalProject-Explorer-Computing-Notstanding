"""예매처별 목록과 상세 페이지를 독립적인 세션에서 수집합니다."""

from dataclasses import dataclass, field

from selenium.common.exceptions import WebDriverException

from crawlers.browser import AccessRestricted, can_show_browser
from crawlers.crawl_control import check_cancelled
from crawlers.nol_crawling import nol_catalog, read_nol_details
from crawlers.ticket_lists import fill_details, ticket_browser
from crawlers.yes_crawling import read_yes_details, yes_catalog
from services.crawl_adapter import adapt_row
from services.merge import merge_musical_lists

SOURCES = {
    "nol": ("NOL", nol_catalog, read_nol_details),
    "yes24": ("예스24", yes_catalog, read_yes_details),
}


@dataclass
class DetailBatch:
    rows: list
    messages: list[str] = field(default_factory=list)
    restricted: bool = False


def collect_source(source, progress):
    label, read_list, read_details = SOURCES[source]
    use_gui = can_show_browser()
    mode_label = "Chrome 창" if use_gui else "백그라운드"
    progress(f"{label} 서울 공연 목록 수집 중 · {mode_label}")
    with ticket_browser(headless=not use_gui) as driver:
        rows = read_list(driver)
    check_cancelled()
    if not rows:
        raise RuntimeError("필터 결과에서 공연 정보를 찾지 못했습니다.")

    progress(f"{label} 상세 정보 수집 준비 중 · 백그라운드")
    result = DetailBatch(rows)
    try:
        with ticket_browser(headless=True) as driver:
            fill_details(driver, rows, read_details, progress, label)
    except AccessRestricted as error:
        result.restricted = True
        result.messages.append(f"{label} 상세 수집 중단 · {error}")
    except WebDriverException as error:
        result.messages.append(f"{label} 상세 브라우저 오류 · {type(error).__name__}")

    missing = sum(not item.get("price") for item in rows)
    if missing:
        result.messages.append(f"{label} {missing}개 공연의 좌석 가격이 미확인 상태입니다.")
    return result


def combine_sources(listings):
    merged = merge_musical_lists(listings.get("nol", []), listings.get("yes24", []))
    return [adapt_row(row) for row in merged]
