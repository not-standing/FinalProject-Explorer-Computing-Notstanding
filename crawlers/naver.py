import re
from urllib.parse import urlencode, urlsplit

from bs4 import BeautifulSoup
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from crawlers.browser import chrome, web_url

BLOG_HOME = "https://section.blog.naver.com/BlogHome.naver?directoryNo=0&currentPage=1&groupId=0"
SEARCH_BASE = "https://search.naver.com/search.naver"


def search_url(term):
    return SEARCH_BASE + "?" + urlencode({"query": f"뮤지컬 {term} 뜻"})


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
