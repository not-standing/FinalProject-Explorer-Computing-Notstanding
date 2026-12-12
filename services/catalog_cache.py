"""예매처별 공연 목록과 수집 성공 시각을 저장합니다."""

import json
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from services.catalog import SEOUL, Show
from services.crawl_adapter import SOURCE_LABELS, adapt_row
from services.merge import merge_musical_lists

CACHE_PATH = Path(__file__).resolve().parent.parent / "catalog_cache.json"
_CACHE_LOCK = Lock()
_SOURCE_KEYS = {label: source for source, label in SOURCE_LABELS.items()}


def read_cache():
    try:
        payload = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _legacy_sources(payload):
    collected_at = payload.get("collected_at")
    if not collected_at:
        return {}

    sources = {}
    for show in payload.get("shows", []):
        for label, link in show["links"].items():
            special_type, _, name = label.rpartition(" · ")
            source = _SOURCE_KEYS.get(name)
            if not source:
                continue
            prices = show.get("prices_by_offer", {}).get(label, [])
            if not prices and len(show["links"]) == 1:
                prices = show.get("prices", [])
            source_data = sources.setdefault(source, {"collected_at": collected_at, "rows": []})
            source_data["rows"].append({
                "title": show["title"], "place": show["venue"],
                "date": show.get("periods_by_offer", {}).get(label, show["period"]),
                "poster": show["poster"], "link": link, "price": prices,
                "address": show.get("address", ""), "duration": show.get("duration", ""),
                "grade": show.get("grade", ""), "special_type": special_type,
            })
    return sources


def _timestamp(value):
    timestamp = datetime.fromisoformat(value)
    return timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=SEOUL)


def catalog_from_cache(payload):
    if "sources" in payload:
        sources = payload["sources"]
        nol_rows = sources.get("nol", {}).get("rows", [])
        yes_rows = sources.get("yes24", {}).get("rows", [])
        shows = [adapt_row(row) for row in merge_musical_lists(nol_rows, yes_rows)]
    else:
        sources = _legacy_sources(payload)
        shows = [Show(**item) for item in payload.get("shows", [])]
    dates = {source: _timestamp(batch["collected_at"]).astimezone(SEOUL)
             for source, batch in sources.items()}
    return shows, dates


def save_successes(listings):
    """공용 파일에서 최신 상태를 다시 읽고, 더 최근에 끝난 수집만 합칩니다."""
    with _CACHE_LOCK:
        payload = read_cache()
        sources = payload["sources"] if "sources" in payload else _legacy_sources(payload)
        for source, (rows, completed_at) in listings.items():
            previous = sources.get(source)
            if previous is None or completed_at > _timestamp(previous["collected_at"]):
                sources[source] = {"collected_at": completed_at.isoformat(), "rows": rows}
        payload = {"sources": sources}
        temporary = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=CACHE_PATH.parent,
                                    prefix=".catalog-", suffix=".tmp", delete=False) as handle:
                temporary = Path(handle.name)
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            temporary.replace(CACHE_PATH)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return payload
