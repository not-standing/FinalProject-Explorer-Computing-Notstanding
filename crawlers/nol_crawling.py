
from bs4 import BeautifulSoup

from crawlers.browser import check_access, open_catalog, web_url
from crawlers.crawl_control import check_cancelled, crawl_sleep
from crawlers.ticket_details import nol_address
from crawlers.ticket_lists import click_visible, scroll_to_bottom, ticket_link

NOL_URL = "https://nol.yanolja.com/ticket/genre/musical"
NOL_RANGE = '//*[@id="YDM__NOL_MULTIPLE_FILTERED_ENTERTAINMENT_LIST__V1"]/section/div[4]/div[1]/div[2]/div[1]/div[1]'
NOL_REGION = '//button[normalize-space()="지역 전체"]'
NOL_SEOUL = '//button[normalize-space()="서울"]'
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

    return {
        "price": price_list,
        "duration": duration_tag.get_text(strip=True) if duration_tag else "",
        "grade": grade_tag.get_text(strip=True) if grade_tag else "",
        "address": nol_address(soup),
    }


def read_nol_details(driver, link):
    check_cancelled()
    driver.get(link)
    crawl_sleep(1.5)
    check_access(driver)
    return parse_nol_details(BeautifulSoup(driver.page_source, "html.parser"))
