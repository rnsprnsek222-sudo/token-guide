"""토큰 길잡이: 동네 가게에서 전자등록까지 (학습용 챗봇)"""
import csv
import io

import streamlit as st

PASSWORD = "pnumis"
NOTICE = ("학습용 안내이며 법률·투자 자문이나 발행 가능 여부 판정이 아닙니다. "
          "제도 내용은 2026-11-29에 확인한 자료(입법예고안 포함) 기준이라 바뀔 수 있습니다.")

# ---------------- 메뉴 A: 질문과 판정 ----------------
def yes_no(yes, part, no):
    """선택지: (버튼 글자, 판정값, 입력에서 알아듣는 말)"""
    return [(yes, "ok", ["있", "네", "가능", "했", "돼", "됩"]),
            (part, "part", ["일부", "조금", "부분", "어느 정도", "는데", "지만"]),
            (no, "no", ["없", "못", "안 ", "안했", "안함", "않", "아직", "아니", "어려", "불가"])]

# (항목, 질문, 선택지, 보완 안내)
QUESTIONS = [
    ("자금 용도", "자금을 어디에 쓰려고 하세요?",
     [("새 사업·프로젝트", "ok", ["새로", "새 ", "신제품", "신메뉴", "프로젝트", "확장"]),
      ("운영비(월세·인건비 등)", "no", ["운영", "월세", "임대", "인건", "급여", "재료"])],
     "운영비는 대출·보증·정책자금을 먼저 비교하세요."),
    ("필요 시점", "자금은 언제 필요하세요?",
     [("6개월 이상 여유", "ok", ["여유", "천천히", "내년", "급하지"]),
      ("6개월 안에 급함", "no", ["여유 없", "여유가 없", "당장", "바로", "급해", "급합", "급하게", "이번 달", "곧"])],
     "개정법 시행일은 2027년 2월 4일이고 준비 기간도 필요합니다. 다른 방법을 비교하세요."),
    ("사업 구분", "수익이 생기는 사업을 따로 구분해 계산할 수 있나요?",
     yes_no("가능해요", "일부만 가능", "어려워요"),
     "투자 대상 사업의 매출·비용·권리를 가게 전체와 나눠 정리하세요."),
    ("매출·비용 기록", "매출과 비용 기록이 있나요?",
     yes_no("둘 다 있어요", "일부만 있어요", "없어요"),
     "비용 장부, 카드·현금 매출, 정산 자료를 정리하세요."),
    ("정보 공개", "투자자에게 사업 정보를 계속 알려줄 수 있나요?",
     yes_no("가능해요", "일부만 가능", "어려워요"),
     "무엇을 얼마나 자주 공개할지 정하고 공시 의무를 확인하세요."),
    ("위험 고지", "손실 가능성을 알릴 내용을 정리했나요?",
     yes_no("정리했어요", "일부만 했어요", "아직이에요"),
     "원금 손실, 매출 감소, 팔기 어려움 등의 위험을 적어 보세요."),
    ("협력 금융회사", "협력할 금융회사를 알아봤나요?",
     yes_no("알아봤어요", "조금 알아봤어요", "아직이에요"),
     "계좌관리를 맡을 증권사 등과의 협력 방법을 알아보세요."),
]

ALTERNATIVES = [
    {"방법": "은행 대출", "특징": "원금과 이자 상환, 신용 심사", "확인할 것": "금리, 상환 기간"},
    {"방법": "보증부 대출", "특징": "보증서를 바탕으로 대출", "확인할 것": "보증 대상, 보증료"},
    {"방법": "정책자금", "특징": "정부·지자체의 지원 자금", "확인할 것": "자격, 예산, 접수 기간"},
    {"방법": "크라우드펀딩", "특징": "다수에게서 자금 모집", "확인할 것": "유형, 수수료, 목표 미달"},
]


def parse(text, options):
    """번호·버튼 글자·단어를 선택지 위치로 바꾼다. 모르면 None."""
    t = text.strip().lower()
    for i, (label, _, _) in enumerate(options):
        if t in (str(i + 1), f"{i + 1}번", label.lower()):
            return i
    found = [i for i, (_, _, words) in enumerate(options) if any(w in t for w in words)]
    if not found:
        return None
    priority = {"part": 0, "no": 1, "ok": 2}
    return min(found, key=lambda i: priority[options[i][1]])


def judge(codes):
    """위에서부터 처음 맞는 규칙을 적용한다. (결과, 이유)"""
    if "no" in codes[:2]:
        return "다른 방법 먼저 비교", "운영비 목적이거나 6개월 안에 필요한 자금입니다."
    if "no" in codes[2:5]:
        return "준비 보완 필요", "사업 구분·기록·정보 공개 중 준비되지 않은 항목이 있습니다."
    if any(code != "ok" for code in codes[2:]):
        return "준비 보완 필요", "일부만 준비됐거나 위험 고지·협력처가 정해지지 않았습니다."
    return "전문기관 상담 준비", "점검 항목을 모두 충족했습니다. 발행 가능하다는 뜻은 아닙니다."


# ---------------- 메뉴 B: 발행 흐름과 퀴즈 ----------------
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


# ---------------- 화면에서 쓰는 동작 ----------------
def init():
    defaults = {"answers": [], "pending": None, "retry": False, "step": 1,
                "quiz": [], "scores": [], "bal": {"A": 6000, "B": 4000}, "log": []}
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def say(role, text):
    st.chat_message(role).markdown(text)


def record(index):
    st.session_state.answers.append(index)
    st.session_state.pending = None
    st.session_state.retry = False


def cancel():
    st.session_state.pending = None


def undo():
    if st.session_state.answers:
        st.session_state.answers.pop()
    cancel()


def restart():
    st.session_state.update(answers=[], pending=None, retry=False)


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


def add_log(action, result):
    bal = st.session_state.bal
    st.session_state.log.append({"순번": len(st.session_state.log) + 1, "시도": action, "처리": result,
                                 "A": bal["A"], "B": bal["B"], "총량 점검": status()})


def transfer():
    src, dst = st.session_state.direction.split(" → ")
    qty = int(st.session_state.qty)
    bal = st.session_state.bal
    if status() != "일치":
        result = "거절: 총량 불일치"
    elif qty <= 0:
        result = "거절: 수량은 1 이상"
    elif qty > bal[src]:
        result = "거절: 보유량 초과"
    else:
        bal[src] -= qty
        bal[dst] += qty
        result = "완료"
    add_log(f"{src} → {dst} {qty:,}주", result)


def make_error(account, amount):
    bal = st.session_state.bal
    bal[account] = max(0, bal[account] + amount)
    add_log(f"오류 가정: {account}기관 {amount:+,}주", "기록 변경")


def reset_ledger():
    st.session_state.update(bal={"A": 6000, "B": 4000}, log=[])


# ---------------- 화면 ----------------
def login_page():
    st.title("🪙 토큰 길잡이")
    with st.form("login_form"):
        password = st.text_input("비밀번호", type="password")
        submitted = st.form_submit_button("로그인")
    if submitted:
        if password == PASSWORD:
            st.session_state.login = True
            st.rerun()
        st.error("비밀번호가 올바르지 않습니다.")


def check_page():
    st.subheader("사장님 준비 점검")
    answers = st.session_state.answers
    say("assistant", "7가지를 여쭤볼게요. 버튼을 누르거나 말로 답하세요. 개인정보와 실제 매출액은 입력하지 마세요.")
    for q, a in zip(QUESTIONS, answers):
        say("assistant", q[1])
        say("user", q[2][a][0])

    if len(answers) < len(QUESTIONS):
        number = len(answers)
        _, question, options, _ = QUESTIONS[number]
        pending = st.session_state.pending
        with st.chat_message("assistant"):
            st.markdown(f"**{number + 1}/7. {question}**")
            if pending is None:
                for i, (label, _, _) in enumerate(options):
                    st.button(f"{i + 1}\\. {label}", key=f"q{number}_{i}", on_click=record, args=(i,))
            else:
                st.markdown(f"**'{options[pending][0]}'**(으)로 기록할까요?")
                st.button("네, 맞아요", on_click=record, args=(pending,))
                st.button("아니요, 다시 고를게요", on_click=cancel)
        if st.session_state.retry:
            st.warning("어느 답인지 알기 어려워요. 버튼이나 번호로 골라 주세요.")
        st.button("이전 답 고치기", on_click=undo, disabled=not answers)
        if text := st.chat_input("답을 입력하세요", max_chars=100):
            st.session_state.pending = parse(text, options)
            st.session_state.retry = st.session_state.pending is None
            st.rerun()
        return

    codes = [q[2][a][1] for q, a in zip(QUESTIONS, answers)]
    result, reason = judge(codes)
    todo = [f"{q[0]}: {q[3]}" for q, code in zip(QUESTIONS, codes) if code != "ok"]
    with st.chat_message("assistant"):
        st.markdown(f"### 점검 결과: {result}\n**이유:** {reason}")
        st.markdown("\n".join(f"- {item}" for item in todo) or "- 보완 항목 없음")
    st.markdown("**다른 자금조달 방법도 비교해 보세요**")
    st.table(ALTERNATIVES)
    lines = ["[토큰 길잡이 점검 결과]", result, reason, "", "[보완 항목]", *(todo or ["없음"]), "", "[나의 답]"]
    lines += [f"{q[0]}: {q[2][a][0]}" for q, a in zip(QUESTIONS, answers)] + ["", NOTICE]
    st.download_button("결과 보고서 저장", "\n".join(lines), file_name="check_report.txt")
    st.button("처음부터 다시", on_click=restart)


def flow_page():
    st.subheader("발행 흐름과 위험 OX 퀴즈")
    tab_flow, tab_quiz = st.tabs(["발행 흐름", "OX 퀴즈"])
    with tab_flow:
        step = st.session_state.step
        for i, (title, text) in enumerate(STEPS[:step], 1):
            say("assistant", f"**{i}단계. {title}**\n\n{text}")
        if step < len(STEPS):
            st.button("다음 단계 알려줘", on_click=next_step)
        else:
            st.success("흐름을 모두 확인했어요. OX 퀴즈 탭으로 가 보세요.")
    with tab_quiz:
        st.caption("흐름 설명을 보기 전과 후에 풀면 점수를 비교할 수 있어요.")
        done = st.session_state.quiz
        for (question, correct, why), choice in zip(QUIZ, done):
            say("assistant", question)
            say("user", choice)
            say("assistant", f"{'정답' if choice == correct else '오답'}입니다. 답은 {correct}. {why}")
        if len(done) < len(QUIZ):
            say("assistant", f"**{len(done) + 1}/5. {QUIZ[len(done)][0]}**")
            left, right = st.columns(2)
            left.button("O", key=f"o{len(done)}", on_click=answer_quiz, args=("O",))
            right.button("X", key=f"x{len(done)}", on_click=answer_quiz, args=("X",))
        else:
            history = " → ".join(f"{s}/5" for s in st.session_state.scores)
            st.success(f"회차별 점수: {history}")
            st.button("다시 풀기", on_click=retry_quiz)


def ledger_page():
    st.subheader("총량관리 모의 실습")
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


def main():
    st.set_page_config(page_title="토큰 길잡이", page_icon="🪙")
    if not st.session_state.get("login"):
        login_page()
        return
    init()
    pages = {"A. 사장님 준비 점검": check_page, "B. 발행 흐름·퀴즈": flow_page, "C. 총량관리 모의": ledger_page}
    menu = st.sidebar.radio("메뉴", list(pages))
    if st.sidebar.button("로그아웃"):
        st.session_state.clear()
        st.rerun()
    st.title("🪙 토큰 길잡이")
    st.caption(NOTICE)
    pages[menu]()


main()
