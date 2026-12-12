"""네이버 지도의 바로 열린 장소와 검색 목록을 구분합니다."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from selenium.common.exceptions import NoSuchFrameException, StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from crawlers.browser import chrome, wait_for
from crawlers.naver_place import MAP_HOSTS, MapMatch, map_url, naver_map_link, parse_map_detail, place_id_from_link
from services.catalog import normalized

MAP_PLACE_LINK = '.ouxiq .DPldi a[role="button"], .ouxiq a[role="button"]:has(.YwYLL), a.U70Fj:has(.YwYLL)'
DISTRICT = re.compile(r"(?:서울특별시|서울시|서울)\s+([가-힣]+구)")


@dataclass(frozen=True)
class MapCandidate:
    name: str
    area: str = ""
    place_id: str = ""


@dataclass
class MapChoices:
    candidates: tuple[MapCandidate, ...]


def enter_map_context(driver, frame):
    driver.switch_to.default_content()
    if frame is None:
        return True
    try:
        frame_elements = driver.find_elements(By.CSS_SELECTOR, f"iframe#{frame}, iframe[name='{frame}']")
        if frame_elements and not any(element.is_displayed() for element in frame_elements):
            return False
        driver.switch_to.frame(frame)
    except (NoSuchFrameException, StaleElementReferenceException):
        return False
    return True


def read_map_detail(driver, fallback_name):
    # 장소 상세가 별도 iframe, 브라우저 본문, 검색 iframe에 표시되는 경우를 확인합니다.
    main_place_id = place_id_from_link(driver.current_url)
    partial = None
    for frame in ("entryIframe", None, "searchIframe"):
        if not enter_map_context(driver, frame):
            continue
        url = driver.execute_script("return window.location.href")
        if urlsplit(url).netloc.lower() not in MAP_HOSTS:
            continue
        frame_place_id = place_id_from_link(url)
        if main_place_id and frame_place_id and main_place_id != frame_place_id:
            continue
        if frame != "entryIframe" and not frame_place_id and any(
            link.is_displayed() for link in driver.find_elements(By.CSS_SELECTOR, MAP_PLACE_LINK)
        ):
            continue
        match = parse_map_detail(driver.page_source, detail_frame=frame == "entryIframe",
                                 place_id=frame_place_id or main_place_id, fallback_name=fallback_name)
        if match and match.address:
            return match
        if match and (partial is None or match.point):
            partial = match
    return partial or (MapMatch(fallback_name, "", False, place_id=main_place_id) if main_place_id else None)


def map_candidates(driver):
    for frame in ("searchIframe", None):
        if not enter_map_context(driver, frame):
            continue
        if urlsplit(driver.execute_script("return window.location.href")).netloc.lower() not in MAP_HOSTS:
            continue
        entries = []
        for link in driver.find_elements(By.CSS_SELECTOR, MAP_PLACE_LINK):
            if not link.is_displayed():
                continue
            titles = link.find_elements(By.CSS_SELECTOR, ".YwYLL")
            name = (titles[0].text if titles else link.text.split("\n", 1)[0]).strip()
            if not name:
                continue
            cards = link.find_elements(
                By.XPATH, "ancestor::div[contains(concat(' ', normalize-space(@class), ' '), ' ouxiq ')][1]"
            )
            areas = cards[0].find_elements(By.CSS_SELECTOR, ".suKMR") if cards else []
            href = link.get_attribute("href") or ""
            place = MapCandidate(name, areas[0].text.strip() if areas else "", place_id_from_link(href))
            entries.append((place, link))
        if entries:
            return entries
    return []


def selected_detail(detail, selected):
    if not detail:
        return False
    if selected.place_id:
        return detail.place_id == selected.place_id
    if normalized(detail.name) != normalized(selected.name):
        return False
    selected_district = DISTRICT.search(selected.area)
    detail_district = DISTRICT.search(detail.address)
    return not (selected_district and detail_district and selected_district[1] != detail_district[1])


def complete_details(driver, match):
    if match.address and match.point:
        return match

    def refreshed(d):
        detail = read_map_detail(d, match.name)
        if not detail:
            return False
        same_place = (detail.place_id == match.place_id if match.place_id
                      else normalized(detail.name) == normalized(match.name))
        if not same_place or not detail.address or (match.address and not detail.point):
            return False
        return detail

    try:
        return WebDriverWait(driver, 4 if match.address else 8,
                             ignored_exceptions=(StaleElementReferenceException,)).until(refreshed)
    except TimeoutException:
        return match


def search_venue(query, selection=None):
    fallback = selection.name if selection else ("" if naver_map_link(query) else query)
    with chrome() as driver:
        try:
            driver.get(map_url(query))
        except TimeoutException:
            # 로딩 시간이 지나도 상세 패널이 이미 열린 경우가 있습니다.
            pass

        previous_place_id = ""

        def result_or_choices(d):
            nonlocal previous_place_id
            # 장소 상세를 먼저 읽어, 상세 옆에 남아 있는 검색 목록과 혼동하지 않습니다.
            detail = read_map_detail(d, fallback)
            if detail and selection is None:
                return detail
            entries = map_candidates(d)
            if not entries:
                return detail if selection and selected_detail(detail, selection) else False
            choices = MapChoices(tuple(dict.fromkeys(candidate for candidate, _ in entries)))
            if selection is None:
                return choices

            matching = [link for candidate, link in entries if candidate == selection]
            if len(matching) != 1:
                return choices
            previous_place_id = detail.place_id if detail else ""
            matching[0].click()
            return selection

        outcome = wait_for(driver, "네이버 지도 검색결과 확인", result_or_choices, timeout=22)
        if isinstance(outcome, MapChoices):
            return outcome
        if isinstance(outcome, MapCandidate):
            def after_click(d):
                detail = read_map_detail(d, outcome.name)
                if selected_detail(detail, outcome):
                    return detail
                # 클릭한 뒤 새로 열린 상세에 장소 번호가 있으면 그 장소가 선택 결과입니다.
                if (detail and detail.place_id and detail.place_id != previous_place_id
                        and not outcome.place_id):
                    return detail
                return False

            outcome = wait_for(driver, "선택한 장소 상세 확인", after_click, timeout=18)
        return complete_details(driver, outcome)
