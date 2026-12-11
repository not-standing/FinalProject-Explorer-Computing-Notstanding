import re
from dataclasses import dataclass
from urllib.parse import quote, urlencode, urlsplit

from bs4 import BeautifulSoup
from selenium.common.exceptions import NoSuchFrameException, StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from crawlers.browser import chrome, clickable, wait_for, web_url
from services.catalog import normalized
from services.place_coordinates import naver_coordinates
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

MAP_HOME = "https://map.naver.com/p"
MAP_PLACE_LINK = '.ouxiq a[role="button"]:has(.YwYLL), a.U70Fj:has(.YwYLL)'
MAP_PLACE_TITLE = '#_title .GHAhO, #_title span, .GHAhO, .Fc1rA'
MAP_PLACE_ADDRESS = 'span.pz7wy'
BLOG_HOME = "https://section.blog.naver.com/BlogHome.naver?directoryNo=0&currentPage=1&groupId=0"
SEARCH_BASE = "https://search.naver.com/search.naver"
ROAD_ADDRESS = re.compile(r"서울(?:특별시|시)?\s+[가-힣]+구\s+(?:[가-힣0-9]+동\s+)?[가-힣0-9·.-]+(?:로|길)\s+\d+(?:-\d+)?")
LOT_ADDRESS = re.compile(r"서울(?:특별시|시)?\s+[가-힣]+구\s+\S+동\s+\d+(?:-\d+)?")


@dataclass
class MapMatch:
    name: str
    address: str
    precise: bool
    point: tuple[float, float] | None = None


def map_url(query):
    return f"{MAP_HOME}/search/{quote(query, safe='')}"


def search_url(term):
    return SEARCH_BASE + "?" + urlencode({"query": f"뮤지컬 {term} 뜻"})


def precise_address(text):
    for pattern in (ROAD_ADDRESS, LOT_ADDRESS):
        if match := pattern.search(text):
            return match[0]
    return ""


def parse_map_detail(html, fallback_name, entry_frame=False, document_path=""):
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one(MAP_PLACE_TITLE)
    address = soup.select_one(MAP_PLACE_ADDRESS)
    if address is None and (entry_frame or title):
        address = soup.select_one(".LDgIH")
    if address is None:
        return None
    shown = address.get_text(" ", strip=True)
    if not shown:
        return None
    name = title.get_text(" ", strip=True) if title else fallback_name
    return MapMatch(name or fallback_name, shown, bool(precise_address(shown)),
                    naver_coordinates(soup, name or fallback_name, document_path))


def enter_map_context(driver, frame):
    driver.switch_to.default_content()
    if frame is None:
        return True
    try:
        driver.switch_to.frame(frame)
    except (NoSuchFrameException, StaleElementReferenceException):
        return False
    return True


def read_map_detail(driver, fallback_name):
    # 같은 지도에서 목록과 상세가 서로 다른 iframe에 표시될 수 있습니다.
    for frame in ("entryIframe", None, "searchIframe"):
        if enter_map_context(driver, frame):
            if frame != "entryIframe" and driver.find_elements(By.CSS_SELECTOR, MAP_PLACE_LINK):
                continue
            document_path = driver.execute_script("return window.location.pathname")
            if match := parse_map_detail(driver.page_source, fallback_name,
                                         entry_frame=frame == "entryIframe", document_path=document_path):
                return match
    return False


def search_venue(query):
    with chrome() as driver:
        driver.get(map_url(query))

        def result_or_first_place(d):
            if detail := read_map_detail(d, query):
                return detail
            for frame in ("searchIframe", None):
                if not enter_map_context(d, frame):
                    continue
                link = clickable(MAP_PLACE_LINK)(d)
                if not link:
                    continue
                titles = link.find_elements(By.CSS_SELECTOR, ".YwYLL")
                name = titles[0].text.strip() if titles else query
                link.click()
                return name or query
            return False

        first = wait_for(driver, "네이버 지도 검색결과 확인", result_or_first_place, timeout=22)
        match = first if isinstance(first, MapMatch) else wait_for(
            driver, "네이버 지도 첫 번째 장소 상세주소 확인", lambda d: read_map_detail(d, first), timeout=18
        )
        if match.point:
            return match

        def same_place_with_point(d):
            updated = read_map_detail(d, match.name)
            if updated and updated.point and normalized(updated.address) == normalized(match.address):
                return updated
            return False

        try:
            return WebDriverWait(driver, 4, ignored_exceptions=(StaleElementReferenceException,)).until(
                same_place_with_point
            )
        except TimeoutException:
            return match


def blog_results(html):
    soup = BeautifulSoup(html, "html.parser")
    results = {}
    for title in soup.select(".title_post"):
        text = title.get_text(" ", strip=True)
        # 제목과 같은 검색 결과 카드 안의 링크를 사용합니다.
        anchor = title.find_parent("a") or title.select_one("a")
        if not anchor:
            card = title.find_parent(class_="info_post")
            anchor = card.select_one("a.desc_inner, a[href], a[ng-href]") if card else None
        if not anchor or not text:
            continue
        for attr in ("href", "ng-href"):
            url = web_url(anchor.get(attr), BLOG_HOME, {"blog.naver.com", "m.blog.naver.com"})
            if url and urlsplit(url).path not in ("", "/"):
                results.setdefault(url.replace("://m.blog.naver.com/", "://blog.naver.com/"), text)
                break
        if len(results) == 5:
            break
    return [(title, url) for url, title in results.items()]


def crawl_blog(venue):
    with chrome() as driver:
        driver.get(BLOG_HOME)
        box = WebDriverWait(driver, 12).until(
            EC.element_to_be_clickable((By.NAME, "sectionBlogQuery"))
        )
        box.clear()
        box.send_keys(f"{venue} 근처 맛집 내돈내산", Keys.RETURN)
        # 첫 결과 화면에서 화면에 표시되는 순서로 상위 글만 읽습니다.
        wait = WebDriverWait(driver, 12)
        try:
            return wait.until(
                lambda d: results if len(results := blog_results(d.page_source)) == 5 else False
            )
        except TimeoutException:
            return blog_results(driver.page_source)
