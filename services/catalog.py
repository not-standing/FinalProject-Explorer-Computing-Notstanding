import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

SEOUL = ZoneInfo("Asia/Seoul")
DATE_RE = re.compile(r"(?<!\d)(\d{4}|\d{2})\s*[./년-]\s*(\d{1,2})\s*[./월-]\s*(\d{1,2})(?!\d)")
TICKET_TYPE_LABELS = {"비지정석": "비지정석", "로터리 티켓": "로터리", "슈가데이": "슈가데이"}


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
    periods_by_offer: dict[str, str] = field(default_factory=dict)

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
        windows = [window for period in (self.periods_by_offer.values() or [self.period])
                   if (window := parse_period(period))]
        if windows:
            return min(start for start, _ in windows), max(end for _, end in windows)
        return None


def parse_period(period):
    found = []
    for year, month, day in DATE_RE.findall(period or ""):
        try:
            found.append(date(int(year) + (2000 if len(year) == 2 else 0), int(month), int(day)))
        except ValueError:
            return None
    if len(found) == 1 and not re.search(r"[~～〜]", period):
        return found[0], found[0]
    if len(found) == 2 and found[0] <= found[1]:
        return tuple(found)
    return None


def today_seoul():
    return datetime.now(SEOUL).date()


def normalized(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def period_status(dates, today):
    if not dates:
        return "기간 미확인"
    start, end = dates
    if today < start:
        return "공연예정"
    return "현재 공연중" if today <= end else "공연 종료"


def display_periods(show):
    periods = show.periods_by_offer
    if not periods or len({parse_period(period) or period.strip() for period in periods.values()}) == 1:
        return [("", show.period or next(iter(periods.values()), ""))]
    return [(label.replace(" · ", " "), period) for label, period in periods.items()]


def offer_matches(show, label, today, phase, visit, budget, ticket_types):
    if ticket_types and label.partition(" · ")[0] not in ticket_types:
        return False
    dates = parse_period(show.periods_by_offer.get(label, show.period))
    if phase != "전체" and period_status(dates, today) != phase:
        return False
    if visit and (not dates or not dates[0] <= visit <= dates[1]):
        return False
    prices = show.prices_by_offer.get(label, []) if show.prices_by_offer else show.prices
    return not budget or any(budget[0] <= amount <= budget[1] for _, amount in prices)


def filter_shows(shows, today, phase, visit, budget, keyword, ticket_types=()):
    result = []
    query = normalized(keyword)
    for show in shows:
        if query and query not in normalized(show.title) and query not in normalized(show.venue):
            continue
        if any(offer_matches(show, label, today, phase, visit, budget, ticket_types)
               for label in (show.links or ("",))):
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
        period_text = "\n".join(f"{label}: {period or '미확인'}" if label else period
                                for label, period in display_periods(show))
        writer.writerow(map(safe_cell, [
            show.title, show.venue, show.area, show.address, period_text,
            price_range(show), price_details(show), show.links.get("NOL", ""),
            show.links.get("예스24", ""),
            " | ".join(f"{label} {url}" for label, url in show.links.items() if label not in {"NOL", "예스24"}),
            show.duration, show.grade, show.poster,
        ]))
    return out.getvalue().encode("utf-8-sig")


