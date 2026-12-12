"""수집 요청을 Streamlit 화면과 별도로 실행합니다."""

import logging
from datetime import datetime
from threading import Event, Thread

from selenium.common.exceptions import WebDriverException

from crawlers.browser import AccessRestricted
from crawlers.crawl_control import CrawlCancelled, cancel_scope, check_cancelled
from services.catalog import SEOUL
from services.crawlers import SOURCES, collect_source

LOG = logging.getLogger(__name__)


class CatalogJob:
    def __init__(self, sources):
        self.sources = tuple(sources)
        self.cancel = Event()
        self.finished = Event()
        self.message = "공연 목록 수집을 시작합니다."
        self.listings = {}
        self.warnings = []
        self.notes = []
        self.restricted = set()
        self.thread = Thread(target=self.run, daemon=True)

    def report(self, message):
        check_cancelled()
        self.message = message

    def run(self):
        try:
            with cancel_scope(self.cancel):
                for source in self.sources:
                    check_cancelled()
                    label = SOURCES[source][0]
                    try:
                        result = collect_source(source, self.report)
                        if result.restricted:
                            self.restricted.add(source)
                        if result.incomplete:
                            self.warnings.append(
                                f"{result.messages[0]} 기존에 저장된 목록이 있으면 그대로 표시합니다."
                            )
                            self.notes.extend(result.messages[1:])
                        else:
                            self.listings[source] = (result.rows, datetime.now(SEOUL))
                            self.notes.extend(result.messages)
                    except AccessRestricted as error:
                        self.restricted.add(source)
                        self.warnings.append(f"{label} 목록 수집 중단 · {error} 저장된 기존 목록을 유지합니다.")
                    except (WebDriverException, RuntimeError) as error:
                        message = str(error) if isinstance(error, RuntimeError) else type(error).__name__
                        self.warnings.append(f"{label} 목록 수집 중단 · {message}. 저장된 기존 목록을 유지합니다.")
        except CrawlCancelled:
            pass
        except Exception:
            LOG.exception("공연 수집 중 예기치 않은 오류")
            self.warnings.append("공연 수집 중 오류가 발생했습니다. 터미널 로그를 확인해 주세요.")
        finally:
            self.finished.set()
