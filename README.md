# 뮤지컬 가이드

서울에서 관람할 뮤지컬을 날짜·지역·예산·특별 티켓으로 찾고, NOL·예스24의 공연기간과 예매 링크를 비교하는 Streamlit 웹앱입니다. 공연장 주소와 지도, 주변 맛집 추천, 입문 용어, 좌석 안내도 확인할 수 있습니다.

## 프로젝트 구조

```text
├── app.py                  # Streamlit 메인 진입점
├── requirements.txt        # Python 패키지 의존성
├── packages.txt            # Streamlit Cloud(Linux)용 Chromium 설치 명세
├── .streamlit/config.toml  # 앱 테마 설정
├── assets/                 # 좌석 배치도 등 정적 리소스
├── ui/                     # 화면(Streamlit UI) 계층
│   ├── catalog_page.py     # 뮤지컬 목록·필터·정렬·캐시 관리
│   ├── show_cards.py       # 공연 카드, 예매 상품별 기간 및 가격 표시
│   ├── venue_page.py       # 공연장 검색·지도·근처 맛집 추천
│   └── guide_page.py       # 뮤지컬 알쓸신잡 화면
├── crawlers/               # 웹 수집(Selenium / BeautifulSoup) 계층
│   ├── browser.py          # Chrome/Chromium 드라이버 및 접근 확인
│   ├── crawl_control.py    # 백그라운드 수집 취소 제어
│   ├── ticket_lists.py     # 목록 스크롤·클릭·상세 순회 공통 유틸
│   ├── ticket_details.py   # 예매처별 공연장 주소 추출
│   ├── nol_crawling.py     # NOL 티켓 목록·상세 수집
│   ├── yes_crawling.py     # 예스24 티켓 목록·상세 수집
│   ├── naver.py            # 네이버 블로그 조회 및 용어 검색 링크
│   ├── naver_map.py        # 네이버 지도에서 장소 상세와 검색 목록 구분
│   ├── naver_place.py      # 네이버 지도 상세 주소 및 장소 링크 해석
│   └── debug_crawlers.py   # 크롤러 단독 실행 및 진단 CLI
└── services/               # 데이터 모델·병합·지도·백그라운드 작업 계층
    ├── catalog.py          # Show 데이터 모델, 필터, CSV 생성
    ├── catalog_job.py      # 비동기 수집 스레드 작업 관리
    ├── crawlers.py         # 예매처별 수집 실행 및 통합
    ├── crawl_adapter.py    # 원시 수집 데이터의 Show 변환
    ├── merge.py            # 본공연·특별 티켓(비지정석 등) 병합
    ├── place_coordinates.py# 네이버 지도 좌표 파싱
    ├── venues.py           # 공연장 건물명 정리와 수집 주소 확인
    └── guide.py            # 뮤지컬 용어·종류·좌석 데이터
```

## 로컬 실행 방법 (Windows / macOS)

Python 3.10 이상과 Google Chrome을 설치한 뒤 저장소 루트에서 실행합니다.

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## GitHub & Streamlit Community Cloud 배포 방법

1. 이 폴더의 모든 파일을 GitHub 저장소 루트에 업로드(Push)합니다.
2. [Streamlit Community Cloud](https://share.streamlit.io/)에서 **Create app**을 누르고 저장소와 브랜치를 선택합니다.
3. **Main file path**에 `app.py`를 지정하고 배포합니다. (`packages.txt`의 `chromium`, `chromium-driver`가 자동으로 설치됩니다.)

> **팁:** 로컬 PC에서 공연 목록을 한 번 수집하면 루트에 `catalog_cache.json` 파일이 생성됩니다. 이 파일을 함께 GitHub에 올려두면 클라우드 배포 직후에도 별도 대기 시간 없이 초기 목록이 바로 표시됩니다.

## 크롤링 진단

```powershell
python -m crawlers.debug_crawlers --site nol
```

진단 결과는 `crawl_debug/` 폴더 아래에 날짜별로 저장됩니다.
