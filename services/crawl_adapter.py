import re

from services.catalog import Show

SOURCE_LABELS = {"nol": "NOL", "yes24": "예스24"}
PRICE_RE = re.compile(r"^(.*?)\s*(?<![\d,])(\d[\d,]*)\s*(?:원)+$")
TIMED_PRICE_RE = re.compile(r"^(.+?)\s+(\d[\d,]*)\s*원\s*\(([^()]+?)\s+(\d[\d,]*)\s*원\)$")


def _apply_prefix(raw_seat: str, prefix: str) -> str:
    seat = raw_seat.strip(" :-")
    if not prefix:
        return seat or "전석"
    if not seat:
        return prefix
    return seat if seat.startswith(prefix) else f"{prefix} {seat}"


def parse_prices(values, prefix=""):
    prices = []
    for value in values or []:
        if isinstance(value, (list, tuple)):
            seat, amount = value
            prices.append((_apply_prefix(seat, prefix), int(amount)))
            continue
        text = " ".join(str(value or "").split()).strip()
        if not text:
            continue

        # 기간 한정 할인가 포함 형태 예: "슈가데이 R석 52,800원(12.10~12.15 예매 시까지 44,000원)"
        if timed := TIMED_PRICE_RE.match(text):
            seat = _apply_prefix(timed[1], prefix)
            base_amount = int(timed[2].replace(",", ""))
            note = timed[3].strip()
            sale_amount = int(timed[4].replace(",", ""))
            prices.append((seat, base_amount))
            prices.append((f"{seat}|{note}", sale_amount))
            continue

        # 일반 가격 형태 예: "비지정석 R석 42,000원"
        if match := PRICE_RE.fullmatch(text):
            seat = _apply_prefix(match[1], prefix)
            prices.append((seat, int(match[2].replace(",", ""))))

    return list(dict.fromkeys(prices))


def display_offer(label: str) -> str:
    name, delimiter, source = label.rpartition(" · ")
    return name + delimiter + SOURCE_LABELS.get(source, source)


def adapt_row(row: dict) -> Show:
    offers = {display_offer(label): url for label, url in row.get("links", {}).items()}
    prices_by_offer = {}
    for label, raw_prices in row.get("prices_by_offer", {}).items():
        offer_prefix, _, _ = label.rpartition(" · ")
        if converted := parse_prices(raw_prices, prefix=offer_prefix):
            prices_by_offer[display_offer(label)] = converted

    flat_prices = list(dict.fromkeys(price for values in prices_by_offer.values() for price in values))
    return Show(
        title=row.get("title", "").strip(),
        venue=(row.get("place") or "").strip(),
        period=(row.get("date") or "").strip(),
        poster=(row.get("poster") or "").strip(),
        links=offers,
        prices=flat_prices or parse_prices(row.get("price", [])),
        duration=(row.get("duration") or "").strip(),
        grade=(row.get("grade") or "").strip(),
        address=(row.get("address") or "").strip(),
        prices_by_offer=prices_by_offer,
        periods_by_offer={display_offer(label): period.strip()
                          for label, period in row.get("periods_by_offer", {}).items()},
    )
