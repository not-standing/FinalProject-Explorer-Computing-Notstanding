import re

from services.catalog import normalized

ADDRESS_PARTS = re.compile(
    r"(?:서울특별시|서울시|서울)\s+(?P<district>[가-힣]+구)\s+"
    r"(?:[가-힣\d]+(?:동|가|리)\s+)?(?P<road>[가-힣\d·.-]+(?:로|길|동|가|리))\s+"
    r"(?P<number>\d+(?:-\d+)?)(?![\d-])"
)
NUMBERED_HALL_SUFFIX = re.compile(r"\s*[(\[（]?\s*제?\s*\d+\s*관\s*[)\]）]?$")
BUILDING_AND_HALL = re.compile(
    r"^(.*?(?:아트센터(?:\s+서울)?|아트홀|공연예술센터|문화회관|국립극장|예술의전당|"
    r"블루스퀘어|NOL\s*씨어터\s*대학로|한국방송회관))(?:\s+|\s*[(（])"
    r".*(?:홀|극장|씨어터|공연장|관)(?:\s+[^)）]+)?\s*[)）]?$"
)
VENUE_IN_PARENTHESES = re.compile(r"전용관\s*\(([^()]+)\)$")


def venue_building(venue):
    name = venue.strip()
    if match := VENUE_IN_PARENTHESES.search(name):
        return match[1].strip()
    name = NUMBERED_HALL_SUFFIX.sub("", name).strip()
    if match := BUILDING_AND_HALL.fullmatch(name):
        return match[1]
    return name or venue.strip()


def address_search_term(address):
    text = " ".join(re.sub(r"\([^)]*\)", " ", address).split())
    text = re.sub(r"(?<=[로길])\s+(?=\d+\s*(?:번)?길)", "", text)
    # 예매 목록이 서울 공연으로 제한되어 있어, '서초구 ...' 같은 수집 주소도 처리합니다.
    if re.match(r"^[가-힣]+구\s+", text):
        text = "서울 " + text
    if match := ADDRESS_PARTS.search(text):
        return match[0]
    return text


def ticket_venue_address(query, shows):
    key = normalized(query)
    if not key:
        return ""
    addresses = [show.address for show in shows if normalized(show.venue) == key and show.address]
    if not addresses:
        building = normalized(venue_building(query))
        addresses = [show.address for show in shows
                     if show.address and normalized(venue_building(show.venue)) == building]
    # 같은 도로명 주소의 건물명·층수 표기는 달라도 하나의 장소로 취급합니다.
    keys = {normalized(re.sub(r"^서울(?:특별시|시)?\s+", "", address_search_term(address)))
            for address in addresses}
    return addresses[0] if len(keys) == 1 else ""


def matches_address(query, candidate):
    expected = ADDRESS_PARTS.search(address_search_term(query))
    if not expected:
        return False
    observed = ADDRESS_PARTS.search(address_search_term(candidate))
    if observed:
        return observed.groupdict() == expected.groupdict()
    # 반환 주소는 도로명·동 이름과 번지를 다른 순서로 표시할 수 있습니다.
    street = re.escape(expected["road"])
    number = re.escape(expected["number"])
    district = re.escape(expected["district"])
    return bool(
        re.search(rf"(?<![가-힣]){district}(?![가-힣])", candidate) and (
            re.search(rf"(?<![가-힣\d-]){street}[\s,]+{number}(?![\d-])", candidate)
            or re.search(rf"(?<![\d-]){number}[\s,]+{street}(?![가-힣\d·.-])", candidate)
        )
    )


def valid_seoul_point(latitude, longitude):
    try:
        y, x = float(latitude), float(longitude)
    except (TypeError, ValueError):
        return None
    return (y, x) if 37.40 <= y <= 37.75 and 126.75 <= x <= 127.20 else None
