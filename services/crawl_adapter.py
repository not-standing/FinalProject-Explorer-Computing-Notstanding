import re

from services.catalog import Show

SOURCE_LABELS = {"nol": "NOL", "yes24": "예스24"}


def parse_prices(values, prefix=""):
    prices = []
    for value in values:
        match = re.fullmatch(r"(.*?)\s*(?<![\d,])(\d[\d,]*)\s*(?:원)+", value.strip())
        if match:
            raw_seat = match[1].strip(" :-")
            if prefix:
                if not raw_seat:
                    seat = prefix
                elif raw_seat.startswith(prefix):
                    seat = raw_seat
                else:
                    seat = f"{prefix} {raw_seat}"
            else:
                seat = raw_seat or "전석"
            prices.append((seat, int(match[2].replace(",", ""))))
    return list(dict.fromkeys(prices))


def display_offer(label):
    name, delimiter, source = label.rpartition(" · ")
    return name + delimiter + SOURCE_LABELS.get(source, source)


def adapt_row(row):
    offers = {display_offer(label): url for label, url in row["links"].items()}
    prices_by_offer = {}
    for label, prices in row.get("prices_by_offer", {}).items():
        offer_prefix, _, _ = label.rpartition(" · ")
        if converted := parse_prices(prices, prefix=offer_prefix):
            prices_by_offer[display_offer(label)] = converted
    prices = list(dict.fromkeys(price for values in prices_by_offer.values() for price in values))
    return Show(
        title=row["title"], venue=row.get("place") or "", period=row.get("date") or "",
        poster=row.get("poster") or "", links=offers,
        prices=prices or parse_prices(row.get("price", [])),
        duration=row.get("duration") or "", grade=row.get("grade") or "",
        address=row.get("address") or "", prices_by_offer=prices_by_offer,
    )
