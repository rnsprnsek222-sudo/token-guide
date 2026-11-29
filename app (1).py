"""토큰 길잡이: 동네 가게의 자금조달 방법을 대화로 찾아보는 학습용 챗봇"""
import csv
import io
import re

import streamlit as st

PASSWORD = "pnumis"
BASE_DATE = "2026-11-29"
NOTICE = ("한국예탁결제원 등 어떤 기관과도 관계없는 비공식 학습용 프로젝트입니다. "
          "법률·투자 자문이나 대출·보증·발행 가능 여부 판정이 아닙니다. "
          f"내용은 {BASE_DATE}에 확인한 자료(입법예고안·보도 포함) 기준이라 바뀔 수 있습니다.")


# ================= 1. 질문 =================
def won_in_man(text):
    """'1억 5천', '3000만원' 같은 말을 만원 단위 숫자로 바꾼다. 모르면 None."""
    t = text.replace(",", "")
    total, found = 0.0, False
    if m := re.search(r"(\d+(?:\.\d+)?)\s*억", t):
        total += float(m.group(1)) * 10000
        t, found = t[m.end():], True
    units = ((r"(\d+)\s*천", 1000), (r"(\d+)\s*백", 100))
    matched_unit = False
    for pattern, size in units:
        if m := re.search(pattern, t):
            total += int(m.group(1)) * size
            found = matched_unit = True
    if not matched_unit and (m := re.search(r"(\d+)\s*만", t)):
        total += int(m.group(1))
        found = True
    return total if found else None


def nudge(t, n):
    """'안 됐어요', '넘었어요' 같은 말은 경계값을 살짝 옮긴다."""
    if any(w in t for w in ("안 됐", "안됐", "안 돼", "미만")):
        return n - 0.5
    if any(w in t for w in ("넘", "초과", "이후")):
        return n + 0.5
    return n


def read_years(t):
    if m := re.search(r"(\d+)\s*년", t):
        n = int(m.group(1))
        if n >= 1900:
            n = 2026 - n
        n = nudge(t, n)
        return "y0" if n < 1 else "y1" if n < 3 else "y3" if n <= 7 else "y7"
    if m := re.search(r"(\d+)\s*개월", t):
        n = nudge(t, int(m.group(1)))
        return "y0" if n < 12 else "y1" if n < 36 else "y3" if n <= 84 else "y7"
    return None


def read_staff(t):
    if "혼자" in t:
        return "s"
    if m := re.search(r"(\d+)\s*명", t):
        n = int(m.group(1))
        return "s" if n < 5 else "m" if n < 10 else "l"
    return None


def read_sales(t):
    value = won_in_man(t)
    if value is None:
        return None
    return "r1" if value < 10000 else "r2" if value <= 100000 else "r3"


def read_amount(t):
    value = won_in_man(t)
    if value is None:
        return None
    return "a1" if value <= 3000 else "a2" if value <= 10000 else "a3" if value <= 300000 else "a4"


def read_timing(t):
    if "급하지" in t:
        return "later"
    if "여유 없" in t or "여유가 없" in t:
        return "m1"
    if m := re.search(r"(\d+)\s*(개월|달)", t):
        n = nudge(t, int(m.group(1)))
        return "m1" if n <= 1 else "m6" if n <= 6 else "later"
    if re.search(r"\d+\s*주", t):
        return "m1"
    return None


def question(qid, stage, title, text, why, options, reader=None, priority=()):
    """options: (저장값, 버튼 글자, 입력에서 알아듣는 말)"""
    return {"id": qid, "stage": stage, "title": title, "text": text, "why": why,
            "options": options, "reader": reader, "priority": priority}


def grade(qid, title, text, why, yes, part, no):
    options = [("ok", yes, ["있", "네", "가능", "했", "돼", "됩"]),
               ("part", part, ["일부", "조금", "부분", "어느 정도", "는데", "지만"]),
               ("no", no, ["없", "못", "안 ", "안했", "안함", "않", "아직", "아니", "어려", "불가"])]
    return question(qid, 3, title, text, why, options, priority=("part", "no", "ok"))


STAGES = {1: "가게 정보", 2: "자금 계획", 3: "준비 상태"}

QUESTIONS = [
    question("region", 1, "지역", "사업장은 어느 지역에 있나요?",
             "지역마다 보증기관과 지원사업이 다릅니다.",
             [("daegu", "대구", ["대구", "달서", "수성", "달성", "군위"]),
              ("gyeongbuk", "경북", ["경북", "경상북", "포항", "구미", "경주", "경산"]),
              ("capital", "서울·경기", ["서울", "경기", "수원", "성남", "고양"]),
              ("other", "그 밖의 지역", ["부산", "인천", "광주", "대전", "울산", "세종", "강원", "충남",
                                   "충북", "전남", "전북", "경남", "제주", "그 밖", "기타", "다른"])]),
    question("industry", 1, "업종", "어떤 업종인가요?",
             "업종에 따라 소상공인 인원 기준과 지원 제외 여부가 달라집니다.",
             [("food", "음식점·카페", ["음식", "식당", "카페", "커피", "빵", "베이커리", "분식", "치킨"]),
              ("retail", "도매·소매", ["도매", "소매", "쇼핑몰", "편의점", "마트", "옷가게", "판매"]),
              ("service", "생활 서비스(미용·학원 등)", ["미용", "세탁", "학원", "서비스", "네일", "헬스", "수리"]),
              ("manu", "제조·광업", ["제조", "공장", "만드", "광업"]),
              ("build", "건설", ["건설", "시공", "인테리어"]),
              ("trans", "운수", ["운수", "운송", "배송", "화물", "택시"]),
              ("limited", "유흥·사행성·금융·부동산", ["유흥", "단란", "사행", "도박", "금융", "보험", "대부", "부동산"]),
              ("etc", "그 밖의 업종", ["그 밖", "기타", "숙박"])]),
    question("form", 1, "사업 형태", "사업 형태는 무엇인가요?",
             "증권을 발행하는 방식은 법인인지에 따라 달라질 수 있습니다.",
             [("sole", "개인사업자", ["개인"]),
              ("corp", "법인(주식회사 등)", ["법인", "주식회사"]),
              ("pre", "사업자등록 전", ["준비", "등록 전", "예비", "아직"])]),
    question("years", 1, "업력", "사업을 시작한 지 얼마나 됐나요?",
             "증권형 크라우드펀딩은 창업 7년 이내인지가 기준 중 하나입니다.",
             [("y0", "1년 미만", ["얼마 안", "신규", "막 시작"]), ("y1", "1년 이상 3년 미만", []),
              ("y3", "3년 이상 7년 이하", []), ("y7", "7년 초과", ["오래"])],
             reader=read_years),
    question("staff", 1, "상시근로자", "상시근로자는 몇 명인가요?",
             "소상공인은 광업·제조·건설·운수업 10명 미만, 그 밖의 업종 5명 미만입니다. 계산 방법은 확인이 필요합니다.",
             [("s", "0명에서 4명", []), ("m", "5명에서 9명", []), ("l", "10명 이상", [])],
             reader=read_staff),
    question("sales", 1, "연매출", "지난 1년 매출은 어느 구간인가요? (정확한 금액은 필요 없어요)",
             "소기업 매출 기준은 업종마다 달라 큰 매출은 따로 확인해야 합니다.",
             [("r0", "아직 매출 없음", ["매출 없", "없어", "없음"]), ("r1", "1억 원 미만", []),
              ("r2", "1억 원 이상 10억 원 이하", []), ("r3", "10억 원 초과", [])],
             reader=read_sales),
    question("use", 2, "자금 용도", "자금을 주로 어디에 쓰려고 하세요?",
             "용도에 따라 맞는 자금이 다릅니다.",
             [("new", "새 사업·프로젝트", ["새 ", "새로", "신제품", "신메뉴", "프로젝트", "확장", "2호점"]),
              ("equip", "시설·장비 구입", ["시설", "장비", "기계", "설비", "리모델링"]),
              ("run", "운영비(월세·인건비·재료비)", ["운영", "월세", "임대료", "인건", "급여", "재료"]),
              ("debt", "기존 빚 갚기", ["빚", "대환", "갚", "상환"])]),
    question("amount", 2, "필요 금액", "얼마가 필요하세요?",
             "금액이 크면 자금별 한도를 확인해야 합니다.",
             [("a1", "3천만 원 이하", []), ("a2", "3천만 원 초과 1억 원 이하", []),
              ("a3", "1억 원 초과 30억 원 이하", []), ("a4", "30억 원 초과", [])],
             reader=read_amount),
    question("timing", 2, "필요 시점", "언제까지 필요하세요?",
             "토큰증권 관련 개정법은 2027년 2월 4일에 시행됩니다.",
             [("m1", "1개월 안", ["당장", "급해", "급합", "급하게", "이번 달", "바로"]),
              ("m6", "1개월 뒤에서 6개월 안", []),
              ("later", "6개월 이후", ["여유", "천천히", "내년 하반기"])],
             reader=read_timing),
    question("repay", 2, "돌려주는 방식", "받은 돈은 어떤 방식으로 돌려주고 싶으세요?",
             "빌리는 돈과 투자받는 돈은 책임과 조건이 다릅니다.",
             [("loan", "원금과 이자로 갚기", ["이자", "대출", "빌"]),
              ("share", "수익이 나면 나누기", ["나눠", "나누", "배분", "투자"]),
              ("unsure", "아직 모르겠어요", ["모르", "고민", "아직"])],
             priority=("unsure", "share", "loan")),
    question("tax", 3, "세금 체납", "지금 밀린 국세·지방세가 있나요?",
             "세금 체납은 정책자금 제외 사유입니다.",
             [("none", "없어요", ["없", "완납", "안 밀"]),
              ("yes", "있어요", ["있", "밀렸", "밀려", "못 냈"]),
              ("plan", "분할납부·유예 중", ["분할", "분납", "유예"])],
             priority=("plan",)),
    question("overdue", 3, "대출 연체", "대출 연체나 신용정보에 등록된 문제가 있나요?",
             "연체 등록 정보가 있으면 정책자금과 보증이 제한될 수 있습니다.",
             [("none", "없어요", ["없", "아니"]), ("yes", "있어요", ["있", "연체 중", "밀렸"]),
              ("unknown", "잘 모르겠어요", ["모르", "글쎄"])],
             priority=("unknown",)),
    grade("records", "매출·비용 기록", "매출과 비용 기록이 있나요?",
          "심사와 투자 설명의 근거가 됩니다.", "둘 다 있어요", "일부만 있어요", "없어요"),
    grade("separate", "사업 구분", "투자받을 사업의 수익을 따로 구분해 계산할 수 있나요?",
          "수익을 나누려면 어느 사업의 수익인지 구분돼야 합니다.", "가능해요", "일부만 가능", "어려워요"),
    grade("disclose", "정보 공개", "투자자에게 사업 정보를 계속 알려줄 수 있나요?",
          "여러 사람의 돈을 받으면 정보 공개가 필요합니다.", "가능해요", "일부만 가능", "어려워요"),
    grade("risk", "위험 정리", "손실이 날 수 있는 이유를 글로 정리했나요?",
          "투자자는 위험을 알고 결정해야 합니다.", "정리했어요", "일부만 했어요", "아직이에요"),
]

SAMPLES = {
    "예시 1: 대구 카페 (개인사업자)": {
        "region": "daegu", "industry": "food", "form": "sole", "years": "y1", "staff": "s",
        "sales": "r2", "use": "run", "amount": "a1", "timing": "m6", "repay": "loan",
        "tax": "none", "overdue": "none", "records": "ok", "separate": "part",
        "disclose": "part", "risk": "no"},
    "예시 2: 대구 식품 제조 법인 (새 제품)": {
        "region": "daegu", "industry": "manu", "form": "corp", "years": "y3", "staff": "m",
        "sales": "r2", "use": "new", "amount": "a3", "timing": "later", "repay": "share",
        "tax": "none", "overdue": "none", "records": "ok", "separate": "ok",
        "disclose": "ok", "risk": "ok"},
}


def parse(text, q):
    """입력 글을 선택지 위치로 바꾼다. 애매하거나 모르면 None."""
    t = text.strip().lower()
    options = q["options"]
    for i, (_, label, _) in enumerate(options):
        if t in (str(i + 1), f"{i + 1}번", label.lower()):
            return i
    keys = [key for key, _, _ in options]
    if q["reader"] and (key := q["reader"](t)):
        return keys.index(key)
    found = [i for i, (_, _, words) in enumerate(options) if any(w in t for w in words)]
    for key in q["priority"]:
        if keys.index(key) in found:
            return keys.index(key)
    return found[0] if len(found) == 1 else None


# ================= 2. 진단 규칙 =================
FIRST, CHECK, HARD = "먼저 확인", "조건 확인", "지금은 어려움"
METHODS = {"policy": "소상공인 정책자금", "guarantee": "보증부 대출",
           "crowd": "증권형 크라우드펀딩", "token": "토큰증권"}
SUMMARY = {"policy": "정부 자금을 빌리고 갚는 방식", "guarantee": "보증서를 받아 은행에서 빌리는 방식",
           "crowd": "온라인에서 여러 사람에게 증권을 팔아 모으는 방식",
           "token": "분산원장에 전자등록하는 증권을 발행하는 방식"}


def is_small(p):
    """소상공인 상시근로자 기준 충족 여부"""
    if p["industry"] in ("manu", "build", "trans"):
        return p["staff"] in ("s", "m")
    return p["staff"] == "s"


def result(blocks, checks, todos):
    if blocks:
        return {"status": HARD, "why": blocks, "todo": todos}
    if checks:
        return {"status": CHECK, "why": checks, "todo": todos}
    return {"status": FIRST, "why": ["입력한 답에서는 걸리는 항목이 없어요."], "todo": todos}


def check_policy(p):
    blocks, checks = [], []
    todos = ["소상공인 정책자금 누리집에서 올해 공고·접수 기간·남은 예산 확인",
             "문의: 중소기업통합콜센터 1357, 소상공인 통합콜센터 1533-0100"]
    if p["form"] == "pre":
        blocks.append("사업자등록 전이에요. 창업 지원사업을 먼저 찾아보세요.")
    if p["industry"] == "limited":
        blocks.append("융자 제외 업종에 해당할 수 있어요. 업종코드를 확인하세요.")
    if not is_small(p):
        blocks.append("상시근로자 수가 소상공인 기준을 넘어요. 중소기업 지원사업을 찾아보세요.")
    if p["tax"] == "yes":
        blocks.append("세금 체납은 융자 제외 사유예요.")
    if p["overdue"] == "yes":
        blocks.append("연체·신용정보 등록은 융자 제외 사유가 될 수 있어요.")
    if p["tax"] == "plan":
        checks.append("압류·매각 유예를 받은 경우 직접대출만 예외가 될 수 있어요.")
    if p["overdue"] == "unknown":
        checks.append("신용정보 등록 여부를 먼저 조회하세요.")
    if p["sales"] == "r3":
        checks.append("업종별 소기업 매출 기준을 넘는지 확인하세요.")
    if p["amount"] in ("a3", "a4"):
        checks.append("1억 원이 넘는 금액은 자금별 한도를 확인하세요.")
    if p["timing"] == "m1":
        checks.append("접수와 심사에 시간이 걸릴 수 있어 일정을 확인하세요.")
    if p["use"] == "debt":
        checks.append("빚을 갚는 용도는 대환 성격의 자금이 있는지 따로 확인하세요.")
    return result(blocks, checks, todos)


def check_guarantee(p):
    blocks, checks = [], []
    todos = {"daegu": ["대구신용보증재단 상담 예약 또는 보증드림에서 신청 가능 상품 확인",
                       "사업장이 있는 구·군의 특례보증 공고와 남은 예산 확인"],
             "gyeongbuk": ["보증드림에서 경북신용보증재단을 선택해 상품 확인",
                           "사업장이 있는 시·군의 특례보증 공고 확인"],
             "capital": ["신용보증재단중앙회에서 관할 지역재단 찾기 (서울·경기는 보증드림 대상이 아닌 것으로 확인)"],
             "other": ["보증드림에서 관할 지역재단 참여 여부와 보증상품 확인"]}[p["region"]]
    if p["form"] == "pre":
        blocks.append("사업자등록 전에는 사업자 보증을 받기 어려워요.")
    if p["industry"] == "limited":
        blocks.append("보증 제한 업종에 해당할 수 있어요.")
    if p["tax"] == "yes":
        blocks.append("체납을 먼저 해결해야 상담이 수월해요. 재단에 제한 여부를 확인하세요.")
    if p["overdue"] == "yes":
        blocks.append("연체·신용정보 문제는 보증 제한 사유가 될 수 있어요.")
    if p["tax"] == "plan":
        checks.append("분할납부·유예 상태에서 보증이 가능한지 재단에 확인하세요.")
    if p["overdue"] == "unknown":
        checks.append("신용정보 등록 여부를 먼저 조회하세요.")
    if not is_small(p):
        checks.append("소상공인 기준을 넘어 이용 가능한 보증상품이 달라질 수 있어요.")
    if p["amount"] in ("a3", "a4"):
        checks.append("1억 원이 넘으면 보증 한도와 심사 조건을 확인하세요.")
    if p["timing"] == "m1":
        checks.append("보증심사 기간을 확인하세요.")
    return result(blocks, checks, todos)


def check_crowd(p):
    blocks, checks = [], []
    todos = ["크라우드넷에서 제도와 발행한도(연간 30억 원) 확인",
             "온라인소액투자중개업자에게 업종·기업 요건 상담"]
    if p["form"] == "pre":
        blocks.append("증권을 발행할 회사가 아직 없어요.")
    if p["form"] == "sole":
        blocks.append("증권형은 주식회사 같은 법인이 증권을 발행하는 구조예요. 후원형 펀딩은 따로 알아보세요.")
    if p["industry"] == "limited":
        blocks.append("금융·보험, 부동산, 유흥 관련 업종 등은 제외돼요.")
    if p["amount"] == "a4":
        blocks.append("발행한도인 연간 30억 원을 넘어요.")
    if p["timing"] == "m1":
        blocks.append("청약 기간만 10일 이상이라 준비까지 1개월 안에는 빠듯해요.")
    if p["years"] == "y7":
        checks.append("창업 7년이 넘으면 벤처·이노비즈 등 인증이나 프로젝트 사업 요건을 확인해야 해요.")
    if p["repay"] != "share":
        checks.append("투자 방식(주식·채권)과 갚을 의무를 먼저 정하세요.")
    if p["use"] in ("run", "debt"):
        checks.append("운영비·빚 상환 목적은 투자자를 설득하기 어려울 수 있어요. (이 앱의 기준)")
    if p["tax"] != "none" or p["overdue"] != "none":
        checks.append("체납·연체 상태를 정리하고 중개업자에게 알려야 해요.")
    weak = [name for key, name in (("records", "기록"), ("separate", "사업 구분"),
                                   ("disclose", "정보 공개"), ("risk", "위험 정리")) if p[key] != "ok"]
    if weak:
        checks.append(f"보완할 준비: {', '.join(weak)}")
    return result(blocks, checks, todos)


def check_token(p):
    blocks = []
    checks = ["개정법 시행(2027년 2월 4일) 전이에요.", "이 앱은 발행 가능 여부를 판정하지 않아요."]
    todos = ["시행령·하위규정 확정 내용 확인", "증권사 등 전문기관에 어떤 권리를 증권으로 만들 수 있는지 상담"]
    if p["form"] == "pre":
        blocks.append("사업자등록과 실제 사업 실적이 먼저예요. (이 앱의 기준)")
    if p["timing"] != "later":
        blocks.append("6개월 안에 필요한 돈은 시행일과 준비 기간을 맞추기 어려워요. (이 앱의 기준)")
    if p["use"] in ("run", "debt"):
        blocks.append("운영비·빚 상환은 수익을 나눌 사업을 설명하기 어려워요. (이 앱의 기준)")
    if "no" in (p["records"], p["separate"], p["disclose"]):
        blocks.append("기록·사업 구분·정보 공개 중 준비가 안 된 항목이 있어요.")
    if p["tax"] == "yes" or p["overdue"] == "yes":
        blocks.append("체납·연체를 먼저 해결하세요. (이 앱의 기준)")
    if p["industry"] == "limited":
        checks.append("업종에 따른 제한을 확인하세요.")
    if p["repay"] == "loan":
        checks.append("원금과 이자로 갚을 생각이라면 대출을 먼저 비교하세요.")
    return {"status": HARD if blocks else CHECK, "why": blocks or checks, "todo": todos}


def evaluate(p):
    return {"policy": check_policy(p), "guarantee": check_guarantee(p),
            "crowd": check_crowd(p), "token": check_token(p)}


def headline(p, results):
    """맨 위에 보여줄 쉬운 말 결론 (제목, 설명)"""
    first = [k for k, r in results.items() if r["status"] == FIRST]
    check = [k for k, r in results.items() if r["status"] == CHECK]
    if p["form"] == "pre":
        return ("사업자등록과 창업 지원사업부터 확인하세요",
                "지금 고른 답으로는 사업자 대상 자금을 신청하기 전 단계예요.")
    if p["tax"] == "yes" or p["overdue"] == "yes":
        return ("새 자금보다 체납·연체 상담이 먼저예요",
                "해결 방법을 1357 또는 관할 보증재단에 먼저 물어보세요.")
    if first:
        if p["repay"] == "share" and "crowd" in first:
            first.remove("crowd")
            first.insert(0, "crowd")
        names = ", ".join(METHODS[k] for k in first[:2])
        return (f"{names}부터 확인해 보세요", "받을 수 있다는 뜻은 아니며, 아래 할 일을 확인해야 해요.")
    if check:
        names = ", ".join(METHODS[k] for k in check[:2])
        return (f"{names}의 조건을 먼저 따져 보세요", "바로 추천할 방법은 없고, 확인할 조건이 남아 있어요.")
    return ("네 가지 방법 모두 지금은 어려워 보여요",
            "기업마당에서 다른 지원사업을 찾고 1357에 상담해 보세요.")


def weekly_plan(p, results):
    plan = []
    if p["tax"] != "none":
        plan.append("홈택스·위택스에서 체납 내역과 분할납부 상태 확인")
    if p["overdue"] != "none":
        plan.append("본인 신용정보에서 연체·등록 내역 확인")
    if p["records"] != "ok":
        plan.append("최근 매출(카드·현금)과 비용을 월별 표로 정리")
    open_methods = sorted((k for k in METHODS if results[k]["status"] != HARD),
                          key=lambda k: results[k]["status"] != FIRST)
    for rank, key in enumerate(open_methods[:3]):
        plan += results[key]["todo"][:2 if rank < 2 else 1]
    if p["form"] == "pre" or not open_methods:
        plan.append("기업마당에서 지역·업종에 맞는 지원사업 검색")
    if "crowd" in open_methods and p["separate"] != "ok":
        plan.append("새 사업의 예상 매출·비용을 가게 전체와 나눠 적기")
    if "crowd" in open_methods and p["risk"] != "ok":
        plan.append("매출 감소·원금 손실 등 위험을 한 장으로 정리")
    plan.append("준비 서류 체크리스트의 서류 발급·정리")
    return plan


def documents(p):
    if p["form"] == "pre":
        return ["사업계획서", "자금 사용계획서"]
    docs = ["사업자등록증", "국세·지방세 납세증명서", "매출 증빙(부가가치세 과세표준증명 등)",
            "사업장 임대차계약서", "자금 사용계획서"]
    if p["form"] == "corp":
        docs += ["법인등기사항증명서", "재무제표", "주주명부"]
    return docs


# ================= 3. 공식 사이트와 실제 사례 =================
LINKS = {
    "ols": ("소상공인 정책자금 누리집", "https://ols.semas.or.kr"),
    "bizinfo": ("기업마당 지원사업 검색", "https://www.bizinfo.go.kr"),
    "dream": ("보증드림 비대면 보증", "https://untact.koreg.or.kr"),
    "koreg": ("신용보증재단중앙회", "https://www.koreg.or.kr"),
    "daegu": ("대구신용보증재단", "https://www.dgsinbo.or.kr"),
    "crowd": ("크라우드넷 (예탁결제원 운영)", "https://www.crowdnet.or.kr"),
    "limit": ("크라우드펀딩 발행한도 조회", "https://www.crowdnet.or.kr/ceiling_check/issue_limit.jsp"),
    "law": ("토큰증권 하위법령 입법예고 보도", "https://www.lawtimes.co.kr/news/articleView.html?idxno=227967"),
    "ksd": ("한국예탁결제원", "https://www.ksd.or.kr"),
}


def method_links(method, p):
    if method == "policy":
        return ["ols", "bizinfo"]
    if method == "guarantee":
        return {"daegu": ["daegu", "dream"], "capital": ["koreg"]}.get(p["region"], ["dream", "koreg"])
    if method == "crowd":
        return ["crowd", "limit"]
    return ["law", "ksd"]


CASES = [
    {"kind": "토큰·조각투자", "title": "백년가게 매출 기반 투자계약증권 유통", "when": "2025년 5월 보도",
     "what": "한국ST거래의 장외 유통 플랫폼이 혁신금융서비스로 지정됐다는 보도입니다. 실제 상품 출시 여부는 확인하지 못했습니다.",
     "lesson": "가게의 매출을 기초로 한 증권이 실제로 시도되고 있습니다.",
     "url": "https://marketin.edaily.co.kr/News/Read?newsId=04349286642164984",
     "for": ("food", "retail", "service")},
    {"kind": "토큰·조각투자", "title": "한우 조각투자 공모 (뱅카우)", "when": "2026년 2월 보도",
     "what": "최소 2만 원, 상품별 3억 7천만 원 규모의 투자계약증권 공모를 예고했습니다.",
     "lesson": "사육·판매처럼 수익이 나는 과정을 구분할 수 있는 사업이 대상이 됐습니다.",
     "url": "https://www.mt.co.kr/article/2026021114223455661", "for": ("food", "manu")},
    {"kind": "토큰·조각투자", "title": "한돈 조각투자 공모 (핀돈·하나증권)", "when": "2026년 1월 보도",
     "what": "단위당 2만 원, 총 2억 1,624만 원 규모의 공모입니다.",
     "lesson": "금융회사와 협력해 소액 공모를 진행한 사례입니다.",
     "url": "https://www.hankyung.com/article/2026012900696", "for": ("food", "manu")},
    {"kind": "시장 현실", "title": "조각투자 발행 감소", "when": "2026년 9월 2일 보도",
     "what": "발행이 2024년 60건·272억 2천만 원에서 2026년(9월 2일 기준) 14건·48억 7천만 원으로 줄었습니다.",
     "lesson": "발행한다고 투자금이 모이는 것은 아닙니다.",
     "url": "https://www.fnnews.com/news/202609021808148949", "for": ()},
    {"kind": "보증·지역", "title": "대구 달서구 96억 원 특례보증", "when": "2026년 2월 협약",
     "what": "달서구청과 iM뱅크가 4억 원씩 출연하고 대구신용보증재단이 96억 원 규모로 보증했습니다.",
     "lesson": "지자체·은행·보증재단이 함께 만든 소상공인 자금입니다.",
     "url": "https://kbmaeil.com/article/20260218500290", "for": ("daegu",)},
    {"kind": "보증·지역", "title": "대구 구·군 자금의 조기 소진", "when": "2026년 9월 보도",
     "what": "달서구 96억 원은 8월 말 사실상 모두 쓰였고, 구·군마다 한도와 신청 시기가 달랐습니다.",
     "lesson": "공고가 있었더라도 남은 예산을 꼭 확인해야 합니다.",
     "url": "https://kbmaeil.com/article/20260908500480", "for": ("daegu",)},
    {"kind": "보증·지역", "title": "iM뱅크 대구·경북 상생금융", "when": "2026년 2월 발표",
     "what": "대구·경북신용보증재단에 142억 원을 특별출연해 2,600억 원 규모를 공급한다고 발표했습니다.",
     "lesson": "지역 은행의 출연이 보증 공급의 재원이 됩니다.",
     "url": "https://futurechosun.com/archives/144004", "for": ("daegu", "gyeongbuk")},
]


def related_cases(p):
    """지역·업종이 맞는 사례와 시장 현실 사례를 고른다."""
    picked = [c for c in CASES if p["region"] in c["for"]][:3]
    picked += [c for c in CASES if p["industry"] in c["for"]][:1]
    picked.append(next(c for c in CASES if c["kind"] == "시장 현실"))
    return picked


# ================= 4. 발행 흐름·퀴즈·총량 =================
STEPS = [
    ("발행 검토", "어떤 사업의 어떤 권리를 증권으로 만들지 정하고, 공시 등 투자자 보호 의무를 확인합니다."),
    ("전자등록 심사", "전자등록기관인 한국예탁결제원이 전자등록에 적합한지 심사합니다."),
    ("분산원장 기록", "여러 참여자가 함께 기록합니다. 입법예고안은 예탁결제원과 계좌관리기관 2곳 이상의 참여를 요구합니다."),
    ("계좌·총량 관리", ("계좌관리기관은 투자자 계좌를, 예탁결제원은 발행·유통 총량을 관리합니다. "
                  "발행인이 직접 계좌를 관리하려면 등록 요건(입법예고안: 자기자본 40억 원)이 있습니다.")),
    ("유통", "인가받은 범위의 증권사 등을 통해 거래합니다. 입법예고안은 투자계약증권의 장외거래소 거래를 우선 제외합니다."),
]

QUIZ = [
    ("토큰증권은 원금이 보장된다.", "X", "증권 투자는 원금을 잃을 수 있습니다."),
    ("토큰증권은 언제든 원하는 가격에 팔 수 있다.", "X", "사려는 사람이 없으면 팔기 어렵습니다."),
    ("토큰증권은 새로운 종류의 증권이라기보다 증권을 발행·유통하는 새로운 형태다.", "O",
     "분산원장을 이용해 전자등록하는 증권입니다."),
    ("블록체인만 있으면 심사 없이 누구나 토큰증권을 발행할 수 있다.", "X", "법에 정한 절차와 전자등록 심사가 필요합니다."),
    ("투자한 사업이 부진하면 투자자가 손실을 볼 수 있다.", "O", "사업 성과에 따른 위험을 확인해야 합니다."),
]

TOTAL = 10000


# ================= 5. 화면에서 쓰는 동작 =================
def init():
    defaults = {"answers": [], "pending": None, "retry": False, "step": 1,
                "quiz": [], "scores": [], "bal": {"A": 6000, "B": 4000}, "log": []}
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def record(index):
    st.session_state.answers.append(index)
    st.session_state.pending = None
    st.session_state.retry = False


def cancel():
    st.session_state.pending = None
    st.session_state.retry = False


def undo():
    if st.session_state.answers:
        st.session_state.answers.pop()
    cancel()


def restart():
    st.session_state.update(answers=[], pending=None, retry=False)


def load_sample(name):
    sample = SAMPLES[name]
    answers = [[key for key, _, _ in q["options"]].index(sample[q["id"]]) for q in QUESTIONS]
    st.session_state.update(answers=answers, pending=None, retry=False)


def next_step():
    st.session_state.step += 1


def answer_quiz(choice):
    st.session_state.quiz.append(choice)
    if len(st.session_state.quiz) == len(QUIZ):
        score = sum(c == q[1] for c, q in zip(st.session_state.quiz, QUIZ))
        st.session_state.scores.append(score)


def retry_quiz():
    st.session_state.quiz = []


def status():
    diff = sum(st.session_state.bal.values()) - TOTAL
    if diff > 0:
        return f"{diff:,}주 초과: 이전 중단"
    if diff < 0:
        return f"{-diff:,}주 부족: 원인 확인"
    return "일치"


def add_log(action, outcome):
    bal = st.session_state.bal
    st.session_state.log.append({"순번": len(st.session_state.log) + 1, "시도": action, "처리": outcome,
                                 "A": bal["A"], "B": bal["B"], "총량 점검": status()})


def transfer():
    src, dst = st.session_state.direction.split(" → ")
    qty = int(st.session_state.qty)
    bal = st.session_state.bal
    if status() != "일치":
        outcome = "거절: 총량 불일치"
    elif qty <= 0:
        outcome = "거절: 수량은 1 이상"
    elif qty > bal[src]:
        outcome = "거절: 보유량 초과"
    else:
        bal[src] -= qty
        bal[dst] += qty
        outcome = "완료"
    add_log(f"{src} → {dst} {qty:,}주", outcome)


def make_error(account, amount):
    bal = st.session_state.bal
    bal[account] = max(0, bal[account] + amount)
    add_log(f"오류 가정: {account}기관 {amount:+,}주", "기록 변경")


def reset_ledger():
    st.session_state.update(bal={"A": 6000, "B": 4000}, log=[])


# ================= 6. 디자인 =================
STYLE = """<style>
.hero{background:linear-gradient(120deg,#0a2457 0%,#0f4c9c 70%,#1678c2 100%);border-radius:14px;
padding:22px 26px;margin-bottom:10px}
.hero .tag{display:inline-block;border:1px solid #9fd0ff;color:#d6ebff;border-radius:20px;
padding:2px 10px;font-size:12px;margin-bottom:8px}
.hero .title{color:#fff;font-size:28px;font-weight:800;line-height:1.35}
.hero .sub{color:#d6ebff;font-size:14px;margin-top:6px}
.steps{display:flex;gap:6px;margin:6px 0 4px}
.steps div{flex:1;text-align:center;border-radius:8px;padding:8px 4px;font-size:13px;
background:#e8eef7;color:#51607a}
.steps div.on{background:#0f4c9c;color:#fff;font-weight:700}
.steps div.done{background:#bcd6f5;color:#0a2457}
.card{background:#fff;border:1px solid #d5e0ef;border-top:5px solid #0f4c9c;border-radius:10px;
padding:14px 18px;margin-top:14px;margin-bottom:6px;color:#1b2740}
.card .head{font-size:18px;font-weight:800;color:#0a2457}
.card .desc{font-size:13px;color:#5b6a85;margin-bottom:6px}
.card .label{font-size:13px;font-weight:700;color:#0f4c9c;margin-top:8px}
.card ul{margin:4px 0 0;padding-left:18px}
.card li{font-size:14px;color:#1b2740}
.badge{float:right;border-radius:20px;padding:3px 12px;font-size:13px;font-weight:700}
.b-first{background:#dff3ea;color:#0a6b4c}
.b-check{background:#fff0d1;color:#805200}
.b-hard{background:#fbe5e5;color:#932f2f}
.stButton button,.stDownloadButton button,.stFormSubmitButton button{border:1px solid #0f4c9c;
background:#fff;color:#0a2457;border-radius:8px}
.stButton button:hover,.stDownloadButton button:hover,.stFormSubmitButton button:hover{
background:#0f4c9c;color:#fff;border-color:#0f4c9c}
.stLinkButton a{border:1px solid #0f4c9c;background:#fff;color:#0a2457;border-radius:8px}
.stLinkButton a:hover{background:#e8eef7;color:#0a2457}
.stLinkButton a p{color:inherit}
.stButton button p,.stDownloadButton button p,.stFormSubmitButton button p{color:inherit}
section[data-testid="stSidebar"]{background:#0a2457}
section[data-testid="stSidebar"] p,section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label,section[data-testid="stSidebar"] h3{color:#fff}
section[data-testid="stSidebar"] .stButton button{background:transparent;color:#fff;border-color:#9fd0ff}
</style>"""

BADGES = {FIRST: "b-first", CHECK: "b-check", HARD: "b-hard"}


def hero(title, sub):
    st.markdown(f'<div class="hero"><div class="tag">비공식 학습 프로젝트</div>'
                f'<div class="title">{title}</div><div class="sub">{sub}</div></div>',
                unsafe_allow_html=True)


def stage_bar(current):
    boxes = []
    for number, name in {**STAGES, 4: "진단 결과"}.items():
        css = "on" if number == current else "done" if number < current else ""
        boxes.append(f'<div class="{css}">{number}. {name}</div>')
    st.markdown(f'<div class="steps">{"".join(boxes)}</div>', unsafe_allow_html=True)


def method_card(key, r):
    why = "".join(f"<li>{x}</li>" for x in r["why"])
    todo = "".join(f"<li>{x}</li>" for x in r["todo"])
    st.markdown(f'<div class="card"><span class="badge {BADGES[r["status"]]}">{r["status"]}</span>'
                f'<div class="head">{METHODS[key]}</div><div class="desc">{SUMMARY[key]}</div>'
                f'<div class="label">이렇게 본 이유</div><ul>{why}</ul>'
                f'<div class="label">확인할 일</div><ul>{todo}</ul></div>', unsafe_allow_html=True)


def link_row(keys):
    for column, key in zip(st.columns(len(keys)), keys):
        label, url = LINKS[key]
        column.link_button(f"{label} 바로가기", url)


def case_box(case):
    with st.expander(f"[{case['kind']}] {case['title']} · {case['when']}"):
        st.markdown(f"**무슨 일:** {case['what']}\n\n**배울 점:** {case['lesson']}\n\n[기사 원문 보기]({case['url']})")


# ================= 7. 화면 =================
def login_page():
    hero("토큰 길잡이", "우리 가게에 맞는 자금조달 방법을 대화로 찾아보세요.")
    with st.form("login_form"):
        password = st.text_input("비밀번호", type="password")
        submitted = st.form_submit_button("로그인")
    if submitted:
        if password == PASSWORD:
            st.session_state.login = True
            st.rerun()
        st.error("비밀번호가 올바르지 않습니다.")
    st.caption(NOTICE)


def show_history(answers):
    pairs = list(zip(QUESTIONS, answers))
    old, recent = pairs[:-2], pairs[-2:]
    if old:
        with st.expander(f"이전 대화 {len(old)}개 보기"):
            for q, a in old:
                st.markdown(f"**{q['title']}** · {q['options'][a][1]}")
    for q, a in recent:
        st.chat_message("assistant").markdown(q["text"])
        st.chat_message("user").markdown(q["options"][a][1])


def ask_page():
    answers = st.session_state.answers
    number = len(answers)
    q = QUESTIONS[number]
    stage_bar(q["stage"])
    st.progress(number / len(QUESTIONS), text=f"{len(QUESTIONS)}개 중 {number}개 답변")
    if number == 0:
        st.chat_message("assistant").markdown(
            "안녕하세요, 사장님! 가게 정보, 자금 계획, 준비 상태를 차례로 여쭤볼게요. "
            "버튼을 누르거나 말로 답하세요. 이름·사업자번호 같은 개인정보는 입력하지 마세요.")
        st.caption("시간이 없다면 예시로 결과부터 볼 수 있어요.")
        for name in SAMPLES:
            st.button(name, on_click=load_sample, args=(name,))
    show_history(answers)
    pending = st.session_state.pending
    with st.chat_message("assistant"):
        st.markdown(f"**{number + 1}. {q['text']}**")
        st.caption(f"묻는 이유: {q['why']}")
        if pending is None:
            for i, (_, label, _) in enumerate(q["options"]):
                st.button(f"{i + 1}\\. {label}", key=f"q{number}_{i}", on_click=record, args=(i,))
        else:
            st.markdown(f"**'{q['options'][pending][1]}'**(으)로 기록할까요?")
            st.button("네, 맞아요", on_click=record, args=(pending,))
            st.button("아니요, 다시 고를게요", on_click=cancel)
    if st.session_state.retry:
        st.warning("어느 답인지 알기 어려워요. 버튼이나 번호로 골라 주세요.")
    st.button("이전 답 고치기", on_click=undo, disabled=not answers)
    if text := st.chat_input("답을 말로 입력해도 돼요", max_chars=100):
        st.session_state.pending = parse(text, q)
        st.session_state.retry = st.session_state.pending is None
        st.rerun()


def build_report(answers, p, results, title, detail):
    lines = ["[토큰 길잡이 진단 결과]", title, detail, "", "[나의 답]"]
    lines += [f"- {q['title']}: {q['options'][a][1]}" for q, a in zip(QUESTIONS, answers)]
    for key, r in results.items():
        lines += ["", f"[{METHODS[key]}] {r['status']}", "이유:"]
        lines += [f"- {x}" for x in r["why"]] + ["확인할 일:"] + [f"- {x}" for x in r["todo"]]
        lines += [f"{LINKS[k][0]}: {LINKS[k][1]}" for k in method_links(key, p)]
    lines += ["", "[이번 주에 할 일]"] + [f"{i}. {x}" for i, x in enumerate(weekly_plan(p, results), 1)]
    lines += ["", "[준비 서류 예시]"] + [f"- {x}" for x in documents(p)]
    lines += ["", "[관련 사례]"] + [f"- {c['title']} ({c['when']}): {c['url']}" for c in related_cases(p)]
    return "\n".join(lines + ["", NOTICE])


def result_page():
    answers = st.session_state.answers
    p = {q["id"]: q["options"][a][0] for q, a in zip(QUESTIONS, answers)}
    labels = {q["id"]: q["options"][a][1] for q, a in zip(QUESTIONS, answers)}
    results = evaluate(p)
    title, detail = headline(p, results)
    stage_bar(4)
    hero(title, detail)
    st.markdown(" · ".join(labels[k] for k in ("region", "industry", "form", "years", "staff")))
    if is_small(p):
        st.success("상시근로자 수는 소상공인 기준 안에 있어요. (매출 등 다른 기준은 별도 확인)")
    else:
        st.warning("상시근로자 수가 소상공인 기준을 넘어요.")
    for column, key in zip(st.columns(len(METHODS)), METHODS):
        column.markdown(f"**{METHODS[key]}**\n\n{results[key]['status']}")

    tab_methods, tab_plan, tab_cases, tab_answers = st.tabs(["방법별 진단", "이번 주 할 일", "관련 사례", "내 답 보기"])
    with tab_methods:
        order = {FIRST: 0, CHECK: 1, HARD: 2}
        for key in sorted(METHODS, key=lambda k: order[results[k]["status"]]):
            method_card(key, results[key])
            link_row(method_links(key, p))
    with tab_plan:
        for i, item in enumerate(weekly_plan(p, results), 1):
            st.markdown(f"**{i}.** {item}")
        st.markdown("#### 준비 서류 체크리스트")
        st.caption("일반적인 예시이며 기관과 상품마다 다릅니다.")
        for i, name in enumerate(documents(p)):
            st.checkbox(name, key=f"doc{i}")
        st.markdown(f"[{LINKS['bizinfo'][0]}]({LINKS['bizinfo'][1]})")
    with tab_cases:
        st.caption("실제 보도된 사례입니다. 지금 신청할 수 있다는 뜻은 아닙니다.")
        for case in related_cases(p):
            case_box(case)
    with tab_answers:
        st.table([{"항목": q["title"], "답": q["options"][a][1]} for q, a in zip(QUESTIONS, answers)])

    st.download_button("결과 보고서 저장", build_report(answers, p, results, title, detail),
                       file_name="check_report.txt")
    left, right = st.columns(2)
    left.button("마지막 답 고치기", on_click=undo)
    right.button("처음부터 다시", on_click=restart)


def check_page():
    if len(st.session_state.answers) < len(QUESTIONS):
        hero("우리 가게 자금 진단", "16개의 질문으로 네 가지 자금조달 방법을 비교합니다.")
        ask_page()
    else:
        result_page()


def flow_page():
    hero("발행 흐름과 위험 OX 퀴즈", "토큰증권이 발행되고 거래되는 과정을 대화로 알아봅니다.")
    tab_flow, tab_quiz = st.tabs(["발행 흐름", "OX 퀴즈"])
    with tab_flow:
        step = st.session_state.step
        for i, (title, text) in enumerate(STEPS[:step], 1):
            st.chat_message("assistant").markdown(f"**{i}단계. {title}**\n\n{text}")
        if step < len(STEPS):
            st.button("다음 단계 알려줘", on_click=next_step)
        else:
            st.success("흐름을 모두 확인했어요. OX 퀴즈 탭으로 가 보세요.")
        link_row(["law", "ksd"])
    with tab_quiz:
        st.caption("흐름 설명을 보기 전과 후에 풀면 점수를 비교할 수 있어요.")
        done = st.session_state.quiz
        for (text, correct, why), choice in zip(QUIZ, done):
            st.chat_message("assistant").markdown(text)
            st.chat_message("user").markdown(choice)
            st.chat_message("assistant").markdown(
                f"{'정답' if choice == correct else '오답'}입니다. 답은 {correct}. {why}")
        if len(done) < len(QUIZ):
            st.chat_message("assistant").markdown(f"**{len(done) + 1}/5. {QUIZ[len(done)][0]}**")
            left, right = st.columns(2)
            left.button("O", key=f"o{len(done)}", on_click=answer_quiz, args=("O",))
            right.button("X", key=f"x{len(done)}", on_click=answer_quiz, args=("X",))
        else:
            history = " → ".join(f"{s}/5" for s in st.session_state.scores)
            st.success(f"회차별 점수: {history}")
            st.button("다시 풀기", on_click=retry_quiz)


def ledger_page():
    hero("총량관리 모의 실습", "발행한 수량과 계좌에 기록된 수량이 맞는지 확인합니다.")
    st.caption("가상 데이터를 사용한 개념 실습이며 실제 예탁결제원 시스템 구조와 다릅니다.")
    bal = st.session_state.bal
    c1, c2, c3 = st.columns(3)
    c1.metric("발행 총량", f"{TOTAL:,}주")
    c2.metric("A기관", f"{bal['A']:,}주")
    c3.metric("B기관", f"{bal['B']:,}주")
    if status() == "일치":
        st.success(f"A + B = {sum(bal.values()):,}주 · 일치")
    else:
        st.error(f"A + B = {sum(bal.values()):,}주 · {status()}")
    st.radio("이전 방향", ["A → B", "B → A"], key="direction", horizontal=True)
    st.number_input("이전 수량(주)", min_value=0, value=500, step=100, key="qty")
    st.button("이전하기", on_click=transfer)
    st.markdown("**오류 상황 만들기**")
    c1, c2, c3 = st.columns(3)
    c1.button("B에 100주 초과 기록", on_click=make_error, args=("B", 100))
    c2.button("A에서 100주 누락", on_click=make_error, args=("A", -100))
    c3.button("초기화", on_click=reset_ledger)
    if st.session_state.log:
        st.table(st.session_state.log)
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(st.session_state.log[0]))
        writer.writeheader()
        writer.writerows(st.session_state.log)
        st.download_button("이력표 저장", buffer.getvalue().encode("utf-8-sig"), file_name="ledger_log.csv")


def library_page():
    hero("실제 사례와 공식 사이트", f"{BASE_DATE}에 확인한 보도와 신청 창구를 모았습니다.")
    kinds = ["전체", *dict.fromkeys(c["kind"] for c in CASES)]
    chosen = st.radio("사례 분류", kinds, horizontal=True)
    for case in CASES:
        if chosen in ("전체", case["kind"]):
            case_box(case)
    st.markdown("#### 공식 사이트")
    keys = [k for k in LINKS if k != "law"]
    for start in range(0, len(keys), 2):
        link_row(keys[start:start + 2])


def main():
    st.set_page_config(page_title="토큰 길잡이", page_icon="🏛️")
    st.markdown(STYLE, unsafe_allow_html=True)
    if not st.session_state.get("login"):
        login_page()
        return
    init()
    pages = {"우리 가게 자금 진단": check_page, "발행 흐름·퀴즈": flow_page,
             "총량관리 모의": ledger_page, "실제 사례·공식 사이트": library_page}
    st.sidebar.markdown("### 🏛️ 토큰 길잡이")
    menu = st.sidebar.radio("메뉴", list(pages))
    if st.sidebar.button("로그아웃"):
        st.session_state.clear()
        st.rerun()
    pages[menu]()
    st.divider()
    st.caption(NOTICE)


main()
