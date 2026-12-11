import logging
import os
import re
import shutil
import sys
from contextlib import contextmanager
from urllib.parse import urljoin, urlsplit

from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException, StaleElementReferenceException, TimeoutException, WebDriverException,
)
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from crawlers.crawl_control import check_cancelled

LOG = logging.getLogger(__name__)


class AccessRestricted(RuntimeError):
    pass


ACCESS_MESSAGE = re.compile(
    r"too many requests|access denied|403 forbidden|captcha|비정상(?:적인|적)?\s*(?:접근|접속)|"
    r"접근이 제한|자동입력 방지|요청이 차단", re.I,
)


def can_show_browser():
    """현재 OS/서버 환경에서 GUI 브라우저 창을 띄울 수 있는지 확인합니다."""
    if sys.platform.startswith("linux"):
        return bool(os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY"))
    return True


def _resolve_chrome_binary():
    if binary := os.getenv("CHROME_BINARY"):
        return binary
    if sys.platform.startswith("linux"):
        for candidate in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
            if found := shutil.which(candidate):
                return found
    return None


def _resolve_chromedriver_path(driver_path=None):
    if driver_path:
        return driver_path
    if env_path := os.getenv("CHROMEDRIVER_PATH"):
        return env_path
    if sys.platform.startswith("linux"):
        for candidate in ("chromedriver", "/usr/bin/chromedriver"):
            if found := shutil.which(candidate):
                return found
    return None


def _has_ticket_content(driver):
    return bool(driver.execute_script("""
        return Boolean(
            document.querySelector('#divPrice, .rn-product-area1, #TheaterAddress, a[onclick*="jsf_base_GoToPerfDetail"]') ||
            document.querySelector('[data-testid="product-title"], dd[aria-labelledby="duration-label"]')
        );
    """))


def check_access(driver):
    title = driver.execute_script("return document.title || '';")
    body = driver.execute_script("return document.body?.innerText.slice(0, 1200) || '';")
    if match := ACCESS_MESSAGE.search(title):
        LOG.warning("접근 제한 감지(제목) | matched=%r | title=%r", match.group(0), title)
        raise AccessRestricted("예매처에서 접근 제한 또는 확인 화면을 표시했습니다.")
    if _has_ticket_content(driver):
        return
    if match := ACCESS_MESSAGE.search(body):
        LOG.warning("접근 제한 감지(본문) | matched=%r | title=%r | body=%r", match.group(0), title, body[:200])
        raise AccessRestricted("예매처에서 접근 제한 또는 확인 화면을 표시했습니다.")


@contextmanager
def chrome(headless=None, diagnostics=False, *, window_size="1440,1000",
           incognito=False, load_strategy="eager", driver_path=None):
    check_cancelled()
    options = webdriver.ChromeOptions()
    if headless is None:
        headless = os.getenv("MUSICAL_SHOW_BROWSER") != "1"
    if not can_show_browser():
        headless = True
    if headless:
        options.add_argument("--headless=new")
    if sys.platform.startswith("linux"):
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--renderer-process-limit=1")
        options.add_argument("--disable-extensions")
        options.add_argument("--disable-background-networking")
    options.add_argument(f"--window-size={window_size}")
    if incognito:
        options.add_argument("--incognito")
    options.add_argument("--lang=ko-KR")
    options.add_argument(
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    options.page_load_strategy = load_strategy
    if diagnostics:
        options.set_capability("goog:loggingPrefs", {"performance": "ALL"})
    if binary := _resolve_chrome_binary():
        options.binary_location = binary
    resolved_driver = _resolve_chromedriver_path(driver_path)
    service = Service(executable_path=resolved_driver) if resolved_driver else Service()
    browser = webdriver.Chrome(service=service, options=options)
    try:
        check_cancelled()
        try:
            browser.execute_cdp_cmd(
                "Page.addScriptToEvaluateOnNewDocument",
                {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"},
            )
        except WebDriverException:
            LOG.debug("webdriver 속성 마스킹 스크립트 등록을 건너뜁니다.")
        browser.set_page_load_timeout(25)
        yield browser
    finally:
        try:
            browser.quit()
        except WebDriverException:
            LOG.warning("Chrome 세션 종료 중 브라우저 연결이 끊겼습니다.")


def wait_for(driver, step, condition, timeout=18, poll_frequency=0.3):
    LOG.info("시작 | %s (최대 %s초)", step, timeout)

    def check(d):
        check_cancelled()
        return condition(d)

    try:
        result = WebDriverWait(
            driver, timeout, poll_frequency=poll_frequency,
            ignored_exceptions=(StaleElementReferenceException, ElementClickInterceptedException),
        ).until(check)
    except TimeoutException as error:
        LOG.warning("시간 초과 | %s", step)
        raise RuntimeError(f"{step} 단계에서 시간 초과") from error
    LOG.info("완료 | %s", step)
    return result


def open_catalog(driver, url):
    check_cancelled()
    LOG.info("페이지 이동 | %s", url)
    try:
        driver.get(url)
    except TimeoutException as error:
        if urlsplit(driver.current_url).hostname != urlsplit(url).hostname:
            raise RuntimeError("예매처 첫 페이지를 여는 중 시간 초과") from error
        LOG.warning("페이지 로딩 제한 시간 초과 | 현재 문서에서 목록 확인을 계속합니다.")
    wait_for(driver, "페이지 본문 표시", lambda d: d.find_elements(By.TAG_NAME, "body"))
    check_access(driver)
    LOG.info("도착 페이지 | %s", urlsplit(driver.current_url).path)


def clickable(selector):
    def find(d):
        return next((
            item for item in d.find_elements(By.CSS_SELECTOR, selector)
            if item.is_displayed() and item.is_enabled()
        ), False)

    return find


def visible_text(driver, selector, labels):
    for item in driver.find_elements(By.CSS_SELECTOR, selector):
        if item.is_displayed() and " ".join(item.text.split()) in labels:
            return item
    return False


def label_text(node, selector):
    item = node.select_one(selector)
    return item.get_text(" ", strip=True) if item else ""


def web_url(value, base, hosts=None):
    value = (value or "").strip()
    if not value:
        return ""
    url = urljoin(base, value)
    host = urlsplit(url)
    if host.scheme not in ("https", "http") or not host.hostname:
        return ""
    if hosts and host.hostname not in hosts:
        return ""
    return url
