import re
from difflib import SequenceMatcher

# 본 공연 티켓이 아닌 부가 상품만 제외
EXCLUDE_KEYWORDS = ['자막 안경', '오페라글라스', '공연예매권']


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


def prefix_special_prices(special_type: str, prices: list[str]) -> list[str]:
    """가격 문자열 앞에 특별 티켓 유형(비지정석 등)을 중복 없이 붙입니다."""
    prefixed = []
    for p in prices:
        text = p.strip()
        if not text:
            continue
        prefixed.append(text if text.startswith(special_type) else f"{special_type} {text}")
    return prefixed


def normalize_title(title: str) -> str:
    t = re.sub(r'^[\[\［][^\]\］]+[\]\］]\s*', '', title)
    t = re.sub(r'비지정\s*특가$', '', t)
    t = re.sub(r'\([^)]*\)', '', t)
    t = re.sub(r'[〈〉<>《》\[\]［］]', ' ', t)
    t = re.sub(r'\b(202\d|뮤지컬|프랑스|창작|쇼|라이브|가족|내한공연|한국\s*초연|월드\s*프리미어)\b', ' ', t)
    return re.sub(r'[^가-힣a-zA-Z0-9]', '', t).lower()


def normalize_place(place: str) -> str:
    p = re.sub(r'\([^)]*\)', '', place)
    p = re.sub(r'^(서울|대학로)\s*', '', p.strip())
    return re.sub(r'[^가-힣a-zA-Z0-9]', '', p).lower()


def is_same_show(item_a: dict, item_b: dict) -> bool:
    t1, t2 = normalize_title(item_a['title']), normalize_title(item_b['title'])
    p1, p2 = normalize_place(item_a.get('place') or ''), normalize_place(item_b.get('place') or '')
    if not all((t1, t2, p1, p2)):
        return False

    place_match = (p1 == p2) or (p1 in p2) or (p2 in p1) or (SequenceMatcher(None, p1, p2).ratio() >= 0.75)
    if not place_match:
        return False

    if t1 == t2 or (len(t1) >= 2 and (t1 in t2 or t2 in t1)):
        return True
    return SequenceMatcher(None, t1, t2).ratio() >= 0.8


def merge_musical_lists(nol_list: list, yes_list: list) -> list:
    merged = []
    special_items = []

    all_raw = [('nol', item) for item in nol_list] + [('yes24', item) for item in yes_list]

    # [1단계] 일반 본 공연 먼저 통합
    for source, item in all_raw:
        if not is_valid_show(item.get('title')) or not item.get('link'):
            continue

        special_type = get_special_type(item['title'])
        if special_type:
            special_items.append((source, special_type, item))
            continue

        existing = next((m for m in merged if source not in m['links'] and is_same_show(m, item)), None)
        if existing:
            existing['links'][source] = item['link']
            existing['prices_by_offer'][source] = list(item.get('price', []))
            existing['address'] = existing['address'] or item.get('address', '')
            existing['poster'] = existing['poster'] or item.get('poster', '')
            if not existing['price'] and item.get('price'):
                existing['price'] = list(item['price'])
            if not existing['duration'] and item.get('duration'):
                existing['duration'] = item['duration']
            if not existing['grade'] and item.get('grade'):
                existing['grade'] = item['grade']
        else:
            merged.append({
                'title': item['title'],
                'place': item['place'],
                'date': item['date'],
                'poster': item['poster'],
                'price': list(item.get('price', [])),
                'duration': item.get('duration'),
                'grade': item.get('grade'),
                'address': item.get('address', ''),
                'prices_by_offer': {source: list(item.get('price', []))},
                'links': {source: item['link']}
            })

    # [2단계] 비지정석 / 로터리 티켓 / 슈가데이를 본 공연에 병합
    for source, special_type, item in special_items:
        label = f'{special_type} · {source}'
        tagged_prices = prefix_special_prices(special_type, item.get('price', []))
        existing = next((m for m in merged if label not in m['links'] and is_same_show(m, item)), None)
        if existing:
            existing['links'][label] = item['link']
            existing['prices_by_offer'][label] = list(tagged_prices)
            existing['address'] = existing['address'] or item.get('address', '')
            if not existing['grade'] and item.get('grade'):
                existing['grade'] = item.get('grade')

            for formatted_price in tagged_prices:
                if formatted_price not in existing['price']:
                    existing['price'].append(formatted_price)
        else:
            merged.append({
                'title': item['title'],
                'place': item['place'],
                'date': item['date'],
                'poster': item['poster'],
                'price': list(tagged_prices),
                'duration': item.get('duration'),
                'grade': item.get('grade'),
                'address': item.get('address', ''),
                'prices_by_offer': {label: list(tagged_prices)},
                'links': {label: item['link']}
            })

    return merged
