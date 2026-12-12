import re
from difflib import SequenceMatcher

from services.catalog import parse_period
from services.venues import matches_address

# 본 공연 티켓이 아닌 부가 상품만 제외
EXCLUDE_KEYWORDS = ['자막 안경', '오페라글라스', '공연예매권']
NUMBERED_HALL = re.compile(r'(?<!\d)(\d+)\s*(?:관|홀|극장|씨어터|theater|theatre)', re.I)
HALL_SIZE = re.compile(r'[대중소]\s*극장')
VENUE_COMPLEX = re.compile(
    r'(.*?(?:아트센터|아트홀|문화회관|예술의전당|유니플렉스|스테이지|아트원|스콘|블루스퀘어|문화예술회관))(.*)'
)


def is_valid_show(title: str) -> bool:
    return bool(title) and not any(kw in title for kw in EXCLUDE_KEYWORDS)


def get_special_type(title: str):
    """특별 티켓 유형 판별 (해당 없으면 None)"""
    if '비지정' in title:
        return '비지정석'
    if '로터리' in title:
        return '로터리 티켓'
    if '슈가데이' in title:
        return '슈가데이'
    return None


def normalize_title(title: str) -> str:
    t = re.sub(r'^[\[\［](?:비지정|로터리|슈가데이)[^\]\］]*[\]\］]\s*', '', title)
    t = re.sub(r'\s*(?:비지정(?:석)?(?:\s*특가)?|로터리\s*티켓|슈가데이(?:\s*#\d+)?)\s*$', '', t)
    t = re.sub(r'\([^)]*\)', '', t)
    t = re.sub(r'[〈〉<>《》\[\]［］]', ' ', t)
    t = re.sub(r'\b(202\d|뮤지컬|프랑스|창작|쇼|라이브|가족|내한공연|한국\s*초연|월드\s*프리미어)\b', ' ', t)
    return re.sub(r'[^가-힣a-zA-Z0-9]', '', t).lower()


def normalize_place(place: str) -> str:
    p = re.sub(r'\([^)]*\)', '', place)
    p = re.sub(r'^(서울|대학로)\s*', '', p.strip())
    return re.sub(r'[^가-힣a-zA-Z0-9]', '', p).lower()


def different_halls(place_a, place_b):
    for pattern in (NUMBERED_HALL, HALL_SIZE):
        halls_a = {part.replace(' ', '') for part in pattern.findall(place_a)}
        halls_b = {part.replace(' ', '') for part in pattern.findall(place_b)}
        if halls_a and halls_b and halls_a != halls_b:
            return True

    # 한 공연장 건물 안에서 홀 이름이 명시된 경우에도 구분합니다.
    a, b = (VENUE_COMPLEX.fullmatch(normalize_place(place)) for place in (place_a, place_b))
    if a and b and a[1] == b[1] and a[2] and b[2]:
        return a[2] not in b[2] and b[2] not in a[2]
    return False


def periods_overlap(date_a, date_b):
    a, b = parse_period(date_a), parse_period(date_b)
    return bool(a and b and max(a[0], b[0]) <= min(a[1], b[1]))


def match_rank(show, item):
    place_a, place_b = (row.get('place') or '' for row in (show, item))
    if different_halls(place_a, place_b):
        return ()
    t1, t2 = (normalize_title(row['title']) for row in (show, item))
    p1, p2 = normalize_place(place_a), normalize_place(place_b)
    if not all((t1, t2, p1, p2)):
        return ()

    place_matches = p1 == p2 or p1 in p2 or p2 in p1 or SequenceMatcher(None, p1, p2).ratio() >= 0.75
    if not place_matches:
        return ()
    overlaps = any(periods_overlap(period, item.get('date')) for period in show['periods_by_offer'].values())
    same_venue = p1 == p2 or matches_address(show.get('address') or '', item.get('address') or '')
    if t1 == t2 and (same_venue or overlaps):
        return (2, same_venue, overlaps)
    if overlaps and ((len(t1) >= 2 and (t1 in t2 or t2 in t1)) or SequenceMatcher(None, t1, t2).ratio() >= 0.8):
        return (1, same_venue, overlaps)
    return ()


def matching_show(merged, item, label):
    matches = [(rank, show) for show in merged
               if label not in show['links'] and (rank := match_rank(show, item))]
    best = max((rank for rank, _ in matches), default=())
    best_shows = [show for rank, show in matches if rank == best]
    return best_shows[0] if len(best_shows) == 1 else None


def add_offer(merged, item, label):
    show = matching_show(merged, item, label)
    if show is None:
        show = {key: item.get(key) for key in ('title', 'place', 'date', 'poster', 'duration', 'grade', 'address')}
        show.update(links={}, prices_by_offer={}, periods_by_offer={})
        merged.append(show)
    show['links'][label] = item['link']
    show['prices_by_offer'][label] = list(item.get('price') or [])
    show['periods_by_offer'][label] = item.get('date') or ''
    for key in ('address', 'poster', 'duration', 'grade'):
        show[key] = show[key] or item.get(key)


def merge_musical_lists(nol_list: list, yes_list: list) -> list:
    merged = []
    special_items = []
    for source, rows in (('nol', nol_list), ('yes24', yes_list)):
        for item in rows:
            if not is_valid_show(item.get('title')) or not item.get('link'):
                continue
            special_type = item.get('special_type', get_special_type(item['title']))
            if special_type:
                special_items.append((source, special_type, item))
            else:
                add_offer(merged, item, source)

    # 특별 티켓은 일반 예매 카드를 찾은 뒤 같은 공연에 연결합니다.
    for source, special_type, item in special_items:
        add_offer(merged, item, f'{special_type} · {source}')
    return merged
