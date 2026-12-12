import re

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from crawlers.browser import visible_text

SEOUL_ADDRESS = re.compile(r"^서울(?:특별시|시)?\s+[가-힣]+구\s+\S+.*?\d")


def nol_address(soup):
    return next((item.get_text(" ", strip=True) for item in soup.select("span")
                 if not item.find(True) and SEOUL_ADDRESS.match(item.get_text(" ", strip=True))), "")


def yes_address(driver):
    link = visible_text(driver, "button, a", {"공연장 정보", "공연장정보", "공연장 위치"})
    if not link:
        return ""
    original = driver.current_window_handle
    windows = set(driver.window_handles)
    link.click()
    wait = WebDriverWait(driver, 4)
    try:
        wait.until(lambda d: set(d.window_handles) != windows or d.find_elements(By.ID, "TheaterAddress"))
        new = set(driver.window_handles) - windows
        if new:
            driver.switch_to.window(next(iter(new)))
        address = wait.until(lambda d: d.find_elements(By.ID, "TheaterAddress"))
        return address[0].get_attribute("textContent").strip()
    finally:
        if driver.current_window_handle != original:
            driver.close()
            driver.switch_to.window(original)

