from html import escape
from itertools import groupby

from services.catalog import normalized

TERMS = {
    "관극": "극장에서 공연을 보는 일입니다. ‘오늘 관극’은 오늘 공연을 본다는 뜻입니다.",
    "넘버": "뮤지컬에 나오는 개별 곡입니다. 같은 곡이 다른 장면에서 다시 나오면 리프라이즈라고 부릅니다.",
    "인터미션": "막과 막 사이의 휴식 시간입니다. 인터미션 없이 이어지는 작품도 있습니다.",
    "커튼콜": "공연이 끝난 뒤 출연진이 관객에게 인사하는 순서입니다. 촬영 허용 여부는 공연마다 다릅니다.",
    "회전문": "같은 작품을 여러 번 보러 가는 것을 뜻하는 관객 은어입니다.",
    "본진": "가장 애정하고 꾸준히 챙겨 보는 배우를 가리키는 팬덤 표현입니다.",
    "취켓팅": "다른 관객이 취소해 예매처에 다시 풀리는 좌석을 예매하는 일입니다.",
    "종일반": "같은 날 낮과 저녁 등 여러 회차를 연달아 보는 것을 뜻하는 관객 은어입니다.",
    "마티네 할인": "지정된 낮 공연에 적용되는 할인입니다. 요일, 회차, 예매 조건은 공지를 확인하세요.",
    "오글(오페라글래스)": "무대 위 배우의 표정이나 소품을 확대해 보는 소형 쌍안경입니다. 공연장에 따라 대여할 수 있습니다.",
    "실황 중계": "공연을 영상으로 촬영해 온라인, 영화관 등에서 중계하는 방식입니다. 생중계와 녹화 상영은 안내에서 구분합니다.",
    "러닝타임": "공연의 전체 소요 시간입니다. 인터미션 포함 여부는 작품 안내를 확인하세요.",
    "캐보(캐스팅 보드)": "공연장에 비치된 안내판으로, 해당 회차에 출연하는 배우와 맡은 배역을 확인할 수 있습니다.",
}

TYPES = [
    ("제작 방식", [
        ("오리지널 투어(내한 공연)", "해외 투어 프로덕션이 국내에서 공연합니다. 공연 언어와 자막은 작품별로 확인하세요.", "〈캣츠〉 내한 투어"),
        ("라이선스 뮤지컬", "기존 작품의 공연권을 얻어 국내에서 제작합니다. 한국어 번역과 국내 배우의 공연이 흔합니다.", "〈위키드〉 한국어 공연"),
        ("창작 뮤지컬", "제작진이 대본과 음악을 새로 개발합니다. 소설·영화·역사 등 기존 소재에서 출발할 수도 있습니다.", "〈빨래〉"),
    ]),
    ("극장 규모", [
        ("대극장 뮤지컬", "객석과 무대가 큰 극장에서 공연합니다. 대규모 군무, 장치와 조명의 변화를 관찰하기 좋습니다.", "〈위키드〉 블루스퀘어 공연"),
        ("중소극장 뮤지컬", "무대와 객석 거리가 비교적 가까운 극장에서 공연합니다. 배우의 표정과 세밀한 연기를 관찰하기 좋습니다.", "〈빨래〉 대학로 공연"),
    ]),
    ("노래와 대사 구성", [
        ("노래와 대사가 섞인 뮤지컬", "말로 하는 대사와 노래가 번갈아 나오며 이야기를 진행합니다.", "〈위키드〉"),
        ("송스루 뮤지컬", "대부분의 이야기를 노래와 음악으로 전달합니다. 짧은 대사가 섞인 작품도 있습니다.", "〈레미제라블〉"),
    ]),
    ("음악 구성", [
        ("주크박스 뮤지컬", "이미 발표된 대중음악을 중심으로 장면과 이야기를 구성합니다.", "〈맘마미아!〉의 ABBA 노래"),
        ("오리지널 스코어", "작품을 위해 새로 작곡한 음악을 중심으로 구성합니다.", "〈위키드〉의 ‘Defying Gravity’"),
    ]),
]

SEATS = [
    ("1층", "배우와 가깝습니다. 앞줄은 표정이 잘 보이지만 고개를 들어야 하거나 높은 무대 때문에 바닥 쪽 장면이 가릴 수 있습니다."),
    ("2층", "군무와 조명, 무대 전체 구도를 보기 좋습니다. 앞줄은 난간, 뒤쪽은 거리를 확인하세요."),
    ("3층", "무대 전체를 내려다보는 구도입니다. 경사가 가파르거나 배우 표정이 멀 수 있어 오페라글래스가 도움이 됩니다."),
    ("중블", "중앙 블록의 줄임말입니다. 무대 좌우 구도와 배우 동선을 균형 있게 보기 좋은 경우가 많습니다."),
    ("사블", "사이드 블록의 줄임말입니다. 한쪽 동선을 가까이 볼 수 있지만, 극장에 따라 측면 세트가 시야를 가릴 수 있습니다."),
    ("왼블·오블", "왼쪽 블록과 오른쪽 블록입니다. 예매처 좌석 배치도에서 방향을 확인하세요."),
    ("통로석", "세로 통로 바로 옆 좌석입니다. 접근과 이동이 편합니다. 통로에 배우가 등장하거나 관객 이동이 있는 작품이라면 느끼는 장단점이 달라집니다."),
    ("고속도로", "객석을 가로지르는 폭이 넓은 통로를 가리키는 관객 은어입니다. 이 통로 바로 뒤 열은 앞쪽 공간이 넓게 느껴질 수 있습니다."),
]

TERMS.update({
    "초연": "작품이나 프로덕션을 처음 무대에 올리는 시즌입니다.",
    "재연": "작품이나 프로덕션을 두 번째로 무대에 올리는 시즌입니다.",
    "삼연": "작품이나 프로덕션을 세 번째로 무대에 올리는 시즌입니다.",
    "왼블": "객석에서 무대를 바라볼 때 왼쪽 좌석 블록을 가리키는 줄임말입니다.",
    "오블": "객석에서 무대를 바라볼 때 오른쪽 좌석 블록을 가리키는 줄임말입니다.",
    "시제석(시야제한석)": "난간, 기둥, 음향 장비, 무대 장치 등으로 일부 장면이 가릴 수 있는 좌석입니다.",
    "갈라 콘서트": "한 작품 또는 여러 작품에서 고른 대표 넘버를 모아 들려주는 공연입니다.",
    "객석 오픈": "공연 시작 전에 관객이 객석에 들어갈 수 있도록 입장을 시작하는 시간입니다.",
    "관크": "공연 도중 대화하거나 휴대전화를 보는 등 다른 관객의 관람을 방해하는 행동입니다.",
    "더블 캐스팅": "같은 배역을 두 배우가 맡아 회차별로 번갈아 출연하는 방식입니다.",
    "드레스 리허설": "공연에 사용할 의상과 분장으로 조명, 음향, 무대 전환까지 맞추는 전체 연습입니다.",
    "막공": "공연 시즌이나 특정 배우가 무대에 서는 마지막 회차입니다. 전체 시즌의 마지막 회차는 ‘총막공’이라고도 합니다.",
    "매진": "해당 공연이나 회차에 판매 가능한 티켓이 모두 예매된 상태입니다.",
    "무대인사": "공연 전후에 출연진이 무대에 나와 관객에게 직접 인사하거나 소감을 전하는 순서입니다.",
    "무인": "‘무대인사’의 줄임말입니다. 출연진이 공연 전후에 관객에게 직접 인사하거나 소감을 이야기하는 행사입니다.",
    "미결제표": "예매한 사람이 정해진 시간 안에 결제를 완료하지 않아 다시 판매될 수 있는 표입니다.",
    "박제": "공연 실황이나 특정 넘버를 영상 또는 음원으로 남기는 일을 뜻하는 관객 표현입니다.",
    "불판": "특정 회차를 본 관객들이 온라인에서 한 공연의 소감과 관람 후기를 나누는 게시글입니다.",
    "비지정석": "예매 시 좌석을 지정할 수 없습니다. 공연장에서 티켓을 수령할 때 좌석을 확인할 수 있습니다.",
    "로터리 티켓": "남은 좌석을 무작위 추첨으로 저렴하게 구매할 수 있는 티켓 제도입니다.",
    "선예매": "일반 예매가 시작되기 전에 회원이나 특정 조건을 충족한 관객에게 예매 기회를 주는 방식입니다.",
    "세미막공": "마지막 공연 바로 앞 회차를 뜻하는 관객 표현입니다. 배우별 일정에 쓰이면 해당 배우의 마지막 출연 바로 앞 회차를 가리킵니다.",
    "스콜(스페셜 커튼콜)": "공연 후 인사에 별도의 넘버나 특별한 무대가 더해지는 커튼콜입니다. 진행 회차는 작품별 공지에서 확인할 수 있습니다.",
    "스윙": "여러 배역이나 앙상블 동선을 익혀 두고, 필요할 때 해당 자리에 투입되는 배우입니다.",
    "암전": "무대 조명이 꺼져 무대가 어두워지는 순간입니다. 장면을 전환하거나 극적인 효과를 줄 때 사용합니다.",
    "앙상블": "군무, 합창, 여러 인물의 연기 등을 맡아 무대 장면을 구성하는 배우들입니다.",
    "언더스터디": "특정 배역을 미리 준비해 두고, 해당 역할의 배우가 출연하기 어려울 때 대신 무대에 서는 배우입니다.",
    "예매대기": "매진된 회차에 취소표가 생기면 예매 기회를 받도록 신청하는 서비스입니다. 운영 방식은 예매처별로 다릅니다.",
    "용병": "예매 경쟁이 치열할 때 티켓팅을 도와주는 사람을 뜻하는 관객 표현입니다.",
    "원캐스트": "한 배역을 한 명의 배우가 맡아 공연하는 방식입니다.",
    "전관": "단체나 기업이 특정 회차의 객석 전체를 확보하는 방식입니다.",
    "조기예매 할인": "정해진 기간에 미리 예매할 때 적용하는 할인입니다.",
    "총막공": "해당 공연 시즌의 마지막 회차입니다.",
    "캐스팅 변경": "예고된 회차의 출연 배우가 바뀌는 일입니다. 예매처 공지에서 변경된 배우와 환불 기준을 확인할 수 있습니다.",
    "트리플 캐스팅": "같은 배역을 세 배우가 맡아 회차별로 번갈아 출연하는 방식입니다.",
    "티켓 오픈": "예매처에서 특정 공연 또는 회차의 표 판매를 시작하는 일입니다.",
    "티켓팅": "예매처에서 공연을 골라 표를 확보하는 일입니다. 특히 예매 시작 시각에 맞춰 표를 잡는 일을 가리킬 때 자주 씁니다.",
    "포도알": "예매 화면의 좌석 배치도에서 좌석을 표시하는 작은 점을 가리키는 관객 표현입니다.",
    "프레스콜": "언론에 작품을 소개하는 행사입니다. 주요 장면이나 넘버를 공개하고 인터뷰를 진행하기도 합니다.",
    "플뷰": "‘프리뷰’의 줄임말입니다. 정식 개막 전에 관객을 받아 작품을 선보이는 사전 공연으로, 제작진이 관객 반응을 참고해 작품을 다듬을 수 있습니다.",
    "피켓팅": "인기 공연이나 특정 회차에서 예매 경쟁이 매우 치열한 상황을 가리키는 관객 표현입니다.",

})
TERMS.update(
    (name, definition)
    for _, columns in TYPES
    for name, definition, _ in columns
    if name != "노래와 대사가 섞인 뮤지컬"
)
TERMS.update((name, definition) for name, definition in SEATS[3:] if name != "왼블·오블")
INITIALS = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
ALIASES = {"중블": "중앙 블록", "사블": "사이드 블록", "왼블": "왼쪽 블록",
           "오블": "오른쪽 블록", "오리지널 투어(내한 공연)": "해외 투어", "플뷰": "프리뷰"}


def initial(word):
    offset = ord(word[0]) - ord("가")
    return INITIALS[offset // 588] if 0 <= offset <= 11171 else ""


def glossary():
    return sorted(TERMS.items())


def search_terms(query):
    needle = normalized(query)
    entries = glossary()
    return [(term, definition) for term, definition in entries
            if needle and (needle in normalized(term) or needle in normalized(ALIASES.get(term, "")))]


def glossary_html():
    sections, buttons = [], []
    for index, (letter, entries) in enumerate(groupby(glossary(), key=lambda item: initial(item[0]))):
        fragment = f"letter-{index}"
        entries_html = "".join(
            f"<dt>{escape(term)}</dt><dd>{escape(definition)}</dd>" for term, definition in entries
        )
        sections.append(f'<section id="{fragment}"><h2>{letter}</h2><dl>{entries_html}</dl></section>')
        buttons.append(
            f'<button type="button" data-section="{fragment}" '
            f'aria-label="{letter} 용어로 이동">{letter}</button>'
        )
    return """<!doctype html><html lang="ko"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>뮤지컬 용어 목록</title>
    <style>
      * {box-sizing:border-box}
      body {margin:0;background:#fffdf8;color:#28212a;font:16px/1.6 system-ui,sans-serif}
      main {height:100vh;display:grid;grid-template-columns:minmax(0,1fr) 3rem;
            border:1px solid #dbcdd2;border-radius:12px;overflow:hidden}
      article, nav {overflow:auto}
      article {position:relative;padding:0 1.15rem;overscroll-behavior:contain}
      section {border-bottom:1px solid #eee4e7;scroll-margin-top:.75rem}
      h2 {font-size:1.15rem;color:#912146}
      dt {font-weight:730}
      dd {margin:0 0 .9rem;color:#4f4047}
      nav {display:flex;flex-direction:column;background:#f4eaed;padding:.45rem .25rem}
      button {background:transparent;border:0;color:#78203f;border-radius:6px;
              font:inherit;font-weight:700;cursor:pointer;min-height:1.55rem}
      button:hover, button:focus-visible {background:#8f2348;color:white}
    </style>
    <main><article tabindex="0" aria-label="가나다순 용어 목록">""" + "".join(sections) + (
        '</article><nav aria-label="초성으로 이동">' + "".join(buttons) + """</nav></main>
    <script>
      const list = document.querySelector('article');
      document.querySelector('nav').addEventListener('click', (event) => {
        const control = event.target.closest('button[data-section]');
        if (!control) return;
        const section = document.getElementById(control.dataset.section);
        if (!section) return;
        const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
        list.scrollTo({top: Math.max(0, section.offsetTop - 10),
                       behavior: reducedMotion ? 'auto' : 'smooth'});
      });
    </script></html>"""
    )
