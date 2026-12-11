import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

SEOUL = ZoneInfo("Asia/Seoul")
DATE_RE = re.compile(r"(?<!\d)(\d{4}|\d{2})\s*[./년-]\s*(\d{1,2})\s*[./월-]\s*(\d{1,2})(?!\d)")


@dataclass
class Show:
    title: str
    venue: str
    period: str
    poster: str
    links: dict[str, str]
    prices: list[tuple[str, int]] = field(default_factory=list)
    address: str = ""
    duration: str = ""
    grade: str = ""
    prices_by_offer: dict[str, list[tuple[str, int]]] = field(default_factory=dict)

    @property
    def area(self):
        if "대학로" in self.address and "종로구" in self.address:
            return "대학로"
        if re.search(r"잠실(?:본|[2-9])?동|올림픽로\s+(?:240|300)\b", self.address):
            return "잠실"
        district = re.search(r"(?:서울특별시|서울시|서울)\s*([가-힣]+구)", self.address)
        if not district:
            return ""
        return "중구" if district[1] == "중구" else district[1][:-1]

    @property
    def dates(self):
        found = []
        for year, month, day in DATE_RE.findall(self.period):
            try:
                found.append(date(int(year) + (2000 if len(year) == 2 else 0), int(month), int(day)))
            except ValueError:
                return None
        if len(found) == 1 and not re.search(r"[~～〜]", self.period):
            return found[0], found[0]
        if len(found) == 2 and found[0] <= found[1]:
            return tuple(found)
        return None


def today_seoul():
    return datetime.now(SEOUL).date()


def normalized(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def status(show, today):
    if not show.dates:
        return "기간 미확인"
    start, end = show.dates
    if today < start:
        return "공연예정"
    return "현재 공연중" if today <= end else "공연 종료"


def filter_shows(shows, today, phase, visit, budget, keyword):
    result = []
    query = normalized(keyword)
    for show in shows:
        if phase != "전체" and status(show, today) != phase:
            continue
        if visit and (not show.dates or not show.dates[0] <= visit <= show.dates[1]):
            continue
        if budget and not any(budget[0] <= amount <= budget[1] for _, amount in show.prices):
            continue
        if query and query not in normalized(show.title) and query not in normalized(show.venue):
            continue
        result.append(show)
    return result


def price_range(show):
    amounts = [amount for _, amount in show.prices]
    if not amounts:
        return "가격 미확인"
    low, high = min(amounts), max(amounts)
    return f"{low:,}원" if low == high else f"{low:,}원 ~ {high:,}원"


def price_details(show):
    return ", ".join(f"{seat} {amount:,}원" for seat, amount in show.prices)


def catalog_csv(shows):
    def safe_cell(value):
        # 스프레드시트에서 외부 텍스트를 수식으로 해석하지 않게 합니다.
        return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value

    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["공연명", "공연장", "지역", "주소", "공연기간", "가격대",
                     "좌석별 가격", "NOL", "예스24", "특별 티켓 링크", "관람시간", "관람등급", "포스터"])
    for show in shows:
        writer.writerow(map(safe_cell, [
            show.title, show.venue, show.area, show.address, show.period,
            price_range(show), price_details(show), show.links.get("NOL", ""),
            show.links.get("예스24", ""),
            " | ".join(f"{label} {url}" for label, url in show.links.items() if label not in {"NOL", "예스24"}),
            show.duration, show.grade, show.poster,
        ]))
    return out.getvalue().encode("utf-8-sig")


