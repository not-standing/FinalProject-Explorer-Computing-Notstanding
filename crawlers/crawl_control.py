"""수집 스레드의 취소 요청을 브라우저와 HTTP 수집에 전달합니다."""

from contextlib import contextmanager
from contextvars import ContextVar
from threading import Event
from time import sleep

_cancel_event: ContextVar[Event | None] = ContextVar("crawl_cancel_event", default=None)


class CrawlCancelled(Exception):
    pass


@contextmanager
def cancel_scope(event):
    token = _cancel_event.set(event)
    try:
        yield
    finally:
        _cancel_event.reset(token)


def check_cancelled():
    event = _cancel_event.get()
    if event is not None and event.is_set():
        raise CrawlCancelled()


def crawl_sleep(seconds):
    event = _cancel_event.get()
    if event is None:
        sleep(seconds)
    elif event.wait(seconds):
        raise CrawlCancelled()
