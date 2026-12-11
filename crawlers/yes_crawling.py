import re
from functools import partial

from bs4 import BeautifulSoup
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    ElementNotInteractableException,
    WebDriverException,
)
from selenium.webdriver.common.by import By

from crawlers.browser import check_access, label_text, open_catalog, wait_for, web_url
from crawlers.crawl_control import check_cancelled, crawl_sleep
from crawlers.ticket_details import yes_address
from crawlers.ticket_lists import click_visible, scroll_to_bottom

YES_MAIN_URL = "https://ticket.yes24.com/"
YES_URL = "https://ticket.yes24.com/Area"
YES_SEOUL = '/html/body/div[5]/div[2]/a[2]'
YES_DETAIL = '/html/body/div[5]/div[3]/div[1]/a'
YES_MUSICAL = '/html/body/div[5]/div[3]/div[2]/div[1]/dl[1]/dd/div[2]'
YES_APPLY = '/html/body/div[5]/div[3]/div[2]/div[2]/a[2]'
YES_CARD = 'a[onclick*="jsf_base_GoToPerfDetail"]'
SEOUL_TAB_XPATHS = (
    '/html/body/div[5]/div[2]//a[normalize-space()="서울"]',
    YES_SEOUL,
    '//a[normalize-space()="서울" and not(ancestor::header) and not(ancestor::footer)]',
)


def _find_seoul_tab(driver):
    for xpath in SEOUL_TAB_XPATHS:
        for item in driver.find_elements(By.XPATH, xpath):
            if item.is_displayed():
                text = " ".join(item.text.split())
                if not text or text == "서울":
                    return item
    return None


def _is_seoul_active(driver):
    tab = _find_seoul_tab(driver)
    if tab is None:
        return False
    return bool(driver.execute_script("""
        const el = arguments[0];
        if (!el || !el.isConnected) return false;
        const targets = [el, el.parentElement].filter(Boolean);
        return targets.some(node => {
            const cls = (node.className || '').toLowerCase();
            return /\\b(on|active|sel|selected|current)\\b/.test(cls)
                || node.getAttribute('aria-selected') === 'true'
                || node.getAttribute('aria-current') === 'true';
        });
    """, tab))


def _select_seoul_tab(driver):
    wait_for(driver, "예스24 서울 탭 표시", lambda d: _find_seoul_tab(d) is not None, timeout=12, poll_frequency=0.4)
    for _ in range(3):
        check_cancelled()
        tab = _find_seoul_tab(driver)
        if tab is None:
            break
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", tab)
        crawl_sleep(0.4)
        try:
            tab.click()
        except (ElementClickInterceptedException, ElementNotInteractableException):
            driver.execute_script("arguments[0].click();", tab)
        crawl_sleep(1.2)
        if _is_seoul_active(driver):
            return
    click_visible(driver, YES_SEOUL, "예스24 서울 선택", scroll_pause=0.5, poll_frequency=0.5)
    crawl_sleep(1.5)


def parse_yes_list(html):
    soup = BeautifulSoup(html, "html.parser")
    subject_list = soup.find_all("a", onclick=re.compile(r"jsf_base_GoToPerfDetail"))
    rows = {}
    for each in subject_list:
        match = re.search(r"jsf_base_GoToPerfDetail\(\s*['\"]?(\d+)['\"]?\s*\)", each.get("onclick", ""))
        if not match:
            continue
        link = f"https://ticket.yes24.com/Perf/{match[1]}"
        title_tag = each.find("p", class_="list-b-tit1")
        sub_tags = each.find_all("p", class_="list-b-tit2")
        title = title_tag.get_text(strip=True) if title_tag else each.get("title")
        if not title:
            continue
        img_tag = each.find("img")
        rows.setdefault(link, {
            "title": title,
            "date": sub_tags[0].get_text(strip=True) if sub_tags else "",
            "place": sub_tags[1].get_text(strip=True) if len(sub_tags) > 1 else "",
            "link": link,
            "poster": web_url(img_tag.get("src") or img_tag.get("data-src"), YES_URL) if img_tag else "",
        })
    return list(rows.values())


def yes_catalog(driver):
    open_catalog(driver, YES_MAIN_URL)
    crawl_sleep(1.0)
    open_catalog(driver, YES_URL)
    crawl_sleep(0.8)
    _select_seoul_tab(driver)
    click = partial(click_visible, driver, scroll_pause=0.5, poll_frequency=0.5)
    click(YES_DETAIL, "예스24 상세검색 열기")
    crawl_sleep(0.5)
    click(YES_MUSICAL, "예스24 뮤지컬 선택")
    crawl_sleep(0.5)
    click(YES_APPLY, "예스24 적용")
    crawl_sleep(1.5)
    if not _is_seoul_active(driver):
        _select_seoul_tab(driver)
    scroll_to_bottom(driver, pause_time=1.5, retry_pause=1.5)
    return parse_yes_list(driver.page_source)


def parse_yes_details(soup):
    duration = grade = ""
    for dt in soup.find_all("dt"):
        dd = dt.find_next_sibling("dd")
        if dd and dt.get_text(strip=True) == "관람시간":
            duration = dd.get_text(strip=True)
        if dd and dt.get_text(strip=True) in {"등급", "관람등급"}:
            grade = dd.get_text(strip=True)

    price_list = []
    price_box = soup.find(id="divPrice")
    for li in price_box.select("ul.rn-product-price1 li") if price_box else []:
        price_span = li.find("span", class_="rn-red")
        if price_span and "원" in li.get_text():
            seat = li.find(string=True, recursive=False)
            price = price_span.get_text(strip=True).removesuffix("원").strip()
            price_list.append(f"{seat.strip() if seat else ''} {price}원".strip())

    return {"price": list(dict.fromkeys(price_list)), "duration": duration,
            "grade": grade, "address": label_text(soup, "#TheaterAddress")}


def read_yes_details(driver, link):
    check_cancelled()
    driver.get(link)
    crawl_sleep(1.0)
    check_access(driver)
    result = parse_yes_details(BeautifulSoup(driver.page_source, "html.parser"))
    if not result["address"]:
        try:
            result["address"] = yes_address(driver)
        except WebDriverException:
            pass
    return result
