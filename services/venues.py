from services.catalog import normalized

KNOWN_VENUE_COORDS = {
    "샤롯데씨어터": (37.5111, 127.0994),
    "블루스퀘어": (37.5407, 127.0026),
    "예술의전당": (37.4785, 127.0118),
    "충무아트센터": (37.5659, 127.0149),
    "lg아트센터서울": (37.5663, 126.8289),
    "디큐브링크아트센터": (37.5085, 126.8888),
    "세종문화회관": (37.5726, 126.9756),
    "국립극장": (37.5523, 127.0056),
    "우리금융아트홀": (37.5186, 127.1246),
    "광림아트센터": (37.5236, 127.0258),
    "유니버설아트센터": (37.5504, 127.0879),
    "한전아트센터": (37.4856, 127.0289),
    "coex아티움": (37.5125, 127.0592),
    "코엑스아티움": (37.5125, 127.0592),
    "인터파크유니플렉스": (37.5819, 127.0033),
    "링크아트센터": (37.5829, 127.0024),
    "두산아트센터": (37.5720, 127.0012),
    "홍익대대학로아트센터": (37.5764, 127.0016),
}


def ticket_venue_address(query, shows):
    key = normalized(query)
    if not key:
        return ""
    addresses = {
        show.address for show in shows
        if normalized(show.venue) == key and show.address
    }
    return next(iter(addresses)) if len(addresses) == 1 else ""


def valid_seoul_point(latitude, longitude):
    try:
        y, x = float(latitude), float(longitude)
    except (TypeError, ValueError):
        return None
    return (y, x) if 37.40 <= y <= 37.75 and 126.75 <= x <= 127.20 else None


def known_venue_point(venue_name):
    key = normalized(venue_name)
    if not key:
        return None
    for known_name, coords in KNOWN_VENUE_COORDS.items():
        if known_name in key or key in known_name:
            return valid_seoul_point(*coords)
    return None
