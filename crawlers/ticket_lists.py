import logging
import os
import shutil
import sys
from contextlib import contextmanager
from urllib.parse import urlsplit

from selenium.common.exceptions import ElementClickInterceptedException, ElementNotInteractableException, WebDriverException
from selenium.webdriver.common.by import By

from crawlers.browser import check_access, chrome, wait_for, web_url
from crawlers.crawl_control import check_cancelled, crawl_sleep

LOG = logging.getLogger(__name__)


@contextmanager
def ticket_browser(headless=True, diagnostics=False):
    check_cancelled()
    driver_path = os.getenv("CHROMEDRIVER_PATH")
    if not driver_path and sys.platform.startswith("linux"):
        driver_path = shutil.which("chromedriver")
    if not driver_path:
        try:
            from webdriver_manager.chrome import ChromeDriverManager
            driver_path = ChromeDriverManager().install()
        except (ImportError, OSError, ValueError):
            LOG.info("Selenium Manager에서 Chrome 드라이버를 찾습니다.")
    with chrome(headless=headless, diagnostics=diagnostics, window_size="1920,1080",
                incognito=True, load_strategy="normal", driver_path=driver_path) as driver:
        yield driver


def click_visible(driver, xpath, step, *, scroll_pause=0.2, poll_frequency=0.3):
    def click(d):
        for item in d.find_elements(By.XPATH, xpath):
            if item.is_displayed():
                d.execute_script("arguments[0].scrollIntoView({block: 'center'});", item)
                crawl_sleep(scroll_pause)
                try:
                    item.click()
                except (ElementClickInterceptedException, ElementNotInteractableException):
                    d.execute_script("arguments[0].click();", item)
                return True
        return False

    try:
        wait_for(driver, step, click, timeout=10, poll_frequency=poll_frequency)
    except RuntimeError:
        check_access(driver)
        raise


def scroll_to_bottom(driver, pause_time=1.5, max_retries=2, *, retry_pause=1.0):
    last_height = driver.execute_script("return document.body.scrollHeight")
    retry_count = 0
    for _ in range(120):
        check_cancelled()
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        crawl_sleep(pause_time)
        new_height = driver.execute_script("return document.body.scrollHeight")
        if new_height == last_height:
            retry_count += 1
            if retry_count >= max_retries:
                return
            driver.execute_script("window.scrollBy(0, -300);")
            crawl_sleep(retry_pause)
        else:
            last_height = new_height
            retry_count = 0
    LOG.warning("스크롤 한도에 도달해 현재 목록을 읽습니다.")


def ticket_link(value, base):
    url = web_url(value, base, {urlsplit(base).hostname})
    return urlsplit(url)._replace(query="", fragment="").geturl() if url else ""


def fill_details(driver, rows, read, progress, source):
    failed = 0
    for index, item in enumerate(rows, 1):
        check_cancelled()
        progress(f"{source} 상세 정보 수집 · {index}/{len(rows)} · {item['title']}")
        try:
            item.update(read(driver, item["link"]))
        except WebDriverException as error:
            failed += 1
            LOG.warning("%s 상세 정보 조회 실패 | %s", source, type(error).__name__)
    return failed
