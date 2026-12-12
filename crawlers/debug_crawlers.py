"""Streamlit 없이 서울 뮤지컬 목록 크롤러를 실행하고 진단 결과를 저장합니다."""

import argparse
import json
import logging
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
from urllib.parse import urlsplit

from selenium.common.exceptions import WebDriverException

from services.catalog import catalog_csv, today_seoul
from services.crawl_adapter import adapt_row
from crawlers.ticket_lists import ticket_browser
from crawlers.nol_crawling import NOL_CARD, NOL_RANGE, NOL_REGION, NOL_SEOUL, nol_catalog
from crawlers.yes_crawling import YES_APPLY, YES_CARD, YES_DETAIL, YES_MUSICAL, YES_SEOUL, yes_catalog

LOG = logging.getLogger(__name__)
SITES = {"nol": ("NOL", nol_catalog), "yes24": ("예스24", yes_catalog)}


def safe_url(value):
    url = urlsplit(value)
    return f"{url.scheme}://{url.netloc}{url.path}"


def save_page(driver, folder):
    try:
        driver.switch_to.default_content()
        state = driver.execute_script("""
            const [nolRange, nolRegion, nolSeoul, nolCard, yesSeoul, yesDetail, yesMusical, yesApply, yesCard] = arguments;
            const count = xpath => document.evaluate('count(' + xpath + ')', document, null,
                XPathResult.NUMBER_TYPE, null).numberValue;
            return {
                readyState: document.readyState,
                title: document.title,
                nolRange: count(nolRange),
                nolRegion: count(nolRegion),
                nolSeoul: count(nolSeoul),
                nolCards: document.querySelectorAll(nolCard).length,
                yesSeoul: count(yesSeoul),
                yesDetail: count(yesDetail),
                yesMusical: count(yesMusical),
                yesApply: count(yesApply),
                yesCards: document.querySelectorAll(yesCard).length,
                iframes: Array.from(document.querySelectorAll('iframe')).map(el => el.id || el.title)
            };
        """, NOL_RANGE, NOL_REGION, NOL_SEOUL, NOL_CARD, YES_SEOUL, YES_DETAIL, YES_MUSICAL, YES_APPLY, YES_CARD)
        state["url"] = safe_url(driver.current_url)
        state["document_responses"] = []
        try:
            performance = driver.get_log("performance")
        except WebDriverException:
            LOG.warning("Chrome의 문서 응답 로그를 읽지 못했습니다.")
            performance = []
        for entry in performance:
            event = json.loads(entry["message"])["message"]
            params = event.get("params", {})
            if event["method"] == "Network.responseReceived" and params.get("type") == "Document":
                response = params["response"]
                state["document_responses"].append({
                    "url": safe_url(response["url"]), "status": response["status"],
                })
        (folder / "page_state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except WebDriverException as error:
        LOG.warning("화면 상태를 저장하지 못했습니다 (%s)", type(error).__name__)

    try:
        (folder / "page.html").write_text(driver.page_source, encoding="utf-8")
        if not driver.save_screenshot(str(folder / "page.png")):
            LOG.warning("화면 캡처 파일을 만들지 못했습니다.")
    except WebDriverException as error:
        LOG.warning("화면을 저장하지 못했습니다 (%s)", type(error).__name__)


def run_site(site, root, headless):
    label, read = SITES[site]
    folder = root / site
    folder.mkdir(parents=True, exist_ok=True)
    LOG.info("%s 목록 수집 시작", label)
    try:
        with ticket_browser(headless=bool(headless), diagnostics=True) as driver:
            try:
                rows = read(driver)
                if not rows:
                    raise RuntimeError("필터 결과에서 공연 정보를 찾지 못했습니다.")
            finally:
                save_page(driver, folder)
    except (WebDriverException, RuntimeError):
        LOG.exception("%s 목록 수집 실패", label)
        return False

    shows = [adapt_row({**item, "links": {site: item["link"]}}) for item in rows]
    (folder / "list.csv").write_bytes(catalog_csv(shows))
    LOG.info("%s 공연 %s건 | %s", label, len(shows), folder / "list.csv")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", choices=("all", *SITES), default="nol")
    display = parser.add_mutually_exclusive_group()
    display.add_argument("--headless", dest="headless", action="store_true", help="Chrome 창을 숨겨 실행")
    display.add_argument("--show-browser", dest="headless", action="store_false", help="Chrome 창을 띄워 진단")
    parser.set_defaults(headless=None)
    parser.add_argument("--output", type=Path, default=Path("crawl_debug"), help="결과 폴더")
    args = parser.parse_args()

    base = args.output.resolve()
    base.mkdir(parents=True, exist_ok=True)
    folder = base / today_seoul().isoformat()
    index = 1
    while folder.exists():
        folder = base / f"{today_seoul().isoformat()}-{index}"
        index += 1
    folder.mkdir()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(folder / "steps.log", encoding="utf-8")],
    )
    LOG.info("진단 파일 위치 | %s", folder)
    selected = SITES if args.site == "all" else (args.site,)
    outcomes = [run_site(site, folder, args.headless) for site in selected]
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
