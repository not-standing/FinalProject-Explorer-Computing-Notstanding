import re

from bs4 import BeautifulSoup
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By

from crawlers.browser import check_access, open_catalog, web_url
from crawlers.crawl_control import check_cancelled, crawl_sleep
from crawlers.ticket_details import nol_address
from crawlers.ticket_lists import click_visible, scroll_to_bottom, ticket_link

NOL_URL = "https://nol.yanolja.com/ticket/genre/musical"
NOL_RANGE = '//*[@id="YDM__NOL_MULTIPLE_FILTERED_ENTERTAINMENT_LIST__V1"]/section/div[4]/div[1]/div[2]/div[1]/div[1]'
NOL_REGION = '//button[normalize-space()="지역 전체"]'
NOL_SEOUL = '//button[normalize-space()="서울"]'
NOL_PRICE_BUTTON = '//*[@id="prices"]/section/div/button'
NOL_CARD = 'a[href*="/ticket/products/"]:has([data-testid="product-title"])'
NOL_CARD_CLASS = ('d_flex flex-d_row gap_16px md:flex-d_column content-visibility_auto '
                  'contain-intrinsic-size_0_107px md:contain-intrinsic-size_auto_235px md:min-w_0 md:ov_hidden')


def parse_nol_list(html):
    soup = BeautifulSoup(html, "html.parser")
    subject_list = soup.find_all(class_=NOL_CARD_CLASS) or soup.select(NOL_CARD)
    rows = {}
    for each in subject_list:
        title_tag = each.select_one('[data-testid="product-title"]')
        place_tag = each.select_one('[data-testid="location-list"]')
        date_tag = each.select_one('[data-testid="date-info"]')
        img_tag = each.find("img")
        link = ticket_link(each.get("href"), NOL_URL)
        if not link or not title_tag or not title_tag.get_text(strip=True):
            continue
        rows.setdefault(link, {
            "title": title_tag.get_text(strip=True),
            "place": place_tag.get_text(strip=True) if place_tag else "",
            "date": date_tag.get_text(strip=True) if date_tag else "",
            "link": link,
            "poster": web_url(img_tag.get("src") or img_tag.get("data-src"), NOL_URL) if img_tag else "",
        })
    return list(rows.values())


def nol_catalog(driver):
    open_catalog(driver, NOL_URL)
    click_visible(driver, NOL_RANGE, "NOL 둘러보기 전체 선택", poll_frequency=0.5)
    crawl_sleep(0.5)
    click_visible(driver, NOL_REGION, "NOL 지역 전체 선택", poll_frequency=0.5)
    crawl_sleep(0.5)
    click_visible(driver, NOL_SEOUL, "NOL 서울 선택", poll_frequency=0.5)
    crawl_sleep(1.5)
    scroll_to_bottom(driver, pause_time=1.5)
    return parse_nol_list(driver.page_source)


def _normalize_promo_period(text):
    clean = re.sub(r"\b\d{2}\.(?=\d{2}\.\d{2})", "", text or "")
    clean = re.sub(r"\s*~\s*", "~", clean)
    return " ".join(clean.split()).strip()


def parse_nol_price_modal(soup):
    containers = soup.select("div.py-12") or soup.select('[role="dialog"]') or [soup]
    items = []
    for container in containers:
        for section in container.find_all("section"):
            header = section.select_one("header h3")
            dl = section.find("dl")
            if not header or not dl:
                continue
            seat = " ".join(header.get_text(" ", strip=True).split())
            if not seat:
                continue
            base_prices = []
            timed_notes = []
            for row in dl.find_all("div", recursive=False):
                dt = row.find("dt")
                dd = row.find("dd")
                if not dt or not dd:
                    continue
                dd_text = " ".join(dd.get_text(" ", strip=True).split())
                price_match = re.search(r"([\d,]+)\s*원", dd_text)
                if not price_match:
                    continue
                price_str = f"{price_match[1]}원"
                spans = [
                    " ".join(span.get_text(" ", strip=True).split())
                    for span in dt.find_all("span")
                    if span.get_text(strip=True)
                ]
                period_span = next(
                    (s for s in spans[1:] if "~" in s or "예매" in s or "까지" in s),
                    "",
                )
                if period_span:
                    note = _normalize_promo_period(period_span)
                    timed_notes.append((note, price_str))
                else:
                    base_prices.append(price_str)

            if base_prices:
                primary = base_prices[0]
                if timed_notes:
                    joined = ", ".join(f"{note} {p}" for note, p in timed_notes)
                    items.append(f"{seat} {primary}({joined})")
                else:
                    items.append(f"{seat} {primary}")
                for extra_price in base_prices[1:]:
                    items.append(f"{seat} {extra_price}")
            elif timed_notes:
                first_note, first_price = timed_notes[0]
                items.append(f"{seat} {first_price}({first_note})")
                for note, p in timed_notes[1:]:
                    items.append(f"{seat} {p}({note})")
    return list(dict.fromkeys(items))


def parse_nol_details(soup):
    duration_tag = soup.find("dd", attrs={"aria-labelledby": "duration-label"})
    grade_tag = soup.find("dd", attrs={"aria-labelledby": "age-rating-label"})

    price_list = []
    for dt in soup.find_all("dt"):
        dd = dt.find_next_sibling("dd")
        if dd and dd.find("data"):
            seat = dt.get_text(strip=True)
            price = dd.find("data").get_text(strip=True)
            price_list.append(f"{seat} {price}")

    if not price_list:
        price_list = parse_nol_price_modal(soup)

    return {
        "price": list(dict.fromkeys(price_list)),
        "duration": duration_tag.get_text(strip=True) if duration_tag else "",
        "grade": grade_tag.get_text(strip=True) if grade_tag else "",
        "address": nol_address(soup),
    }


def _open_nol_price_modal(driver):
    for button in driver.find_elements(By.XPATH, NOL_PRICE_BUTTON):
        if not button.is_displayed():
            continue
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
        crawl_sleep(0.3)
        try:
            button.click()
        except WebDriverException:
            driver.execute_script("arguments[0].click();", button)
        crawl_sleep(0.9)
        return True
    return False


def read_nol_details(driver, link):
    check_cancelled()
    driver.get(link)
    crawl_sleep(1.5)
    check_access(driver)
    result = parse_nol_details(BeautifulSoup(driver.page_source, "html.parser"))
    if not result["price"]:
        try:
            if _open_nol_price_modal(driver):
                modal_soup = BeautifulSoup(driver.page_source, "html.parser")
                result["price"] = parse_nol_price_modal(modal_soup)
        except WebDriverException:
            pass
    return result
