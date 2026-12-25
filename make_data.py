"""예제 자료 만들기 — lab/data/questions.csv · usage_sample.csv (가상의 회사 「늘봄상사」, 학습용으로 지어낸 자료)
같은 씨앗으로 만들어 언제 돌려도 같은 파일이 나온다. 교시 코드는 이 파일을 읽기만 한다."""
import csv, random
from pathlib import Path

here = Path(__file__).parent / 'data'
rnd = random.Random(20261225)

EASY = [
    ('배송', '배송비는 얼마인가요'), ('배송', '오늘 주문하면 언제 출고되나요'), ('배송', '섬 지역은 며칠이 더 걸리나요'),
    ('결제', '어떤 결제 수단을 쓸 수 있나요'), ('결제', '계좌 이체는 며칠 안에 입금해야 하나요'), ('결제', '세금계산서는 언제까지 신청하나요'),
    ('반품', '반품은 며칠 안에 신청해야 하나요'), ('반품', '단순 변심 반품의 배송비는 얼마인가요'), ('반품', '먹는 상품도 반품이 되나요'),
    ('환불', '환불은 며칠이 걸리나요'), ('환불', '적립금으로 결제한 금액은 어떻게 돌려받나요'),
    ('회원', '적립금은 언제부터 쓸 수 있나요'), ('회원', '회원 등급은 몇 가지인가요'), ('회원', '적립금의 사용 기한은 얼마인가요'),
    ('수리', '무상 수리 기간은 얼마인가요'), ('수리', '수리는 며칠이 걸리나요'),
    ('고객센터', '고객센터 전화는 몇 시까지 받나요'), ('고객센터', '주말에도 전화를 받나요'), ('고객센터', '문의 게시판은 언제 답해 주나요'),
    ('개인정보', '제 정보는 얼마 동안 보관하나요'),
]
HARD = [
    ('반품', '선물로 받은 전자 제품을 20일 만에 열어 보니 화면에 흠이 있습니다. 포장은 이미 뜯었는데 반품할 수 있나요. 배송비는 누가 내나요'),
    ('환불', '쿠폰과 적립금을 함께 써서 세 개를 샀는데 그 가운데 하나만 반품하려 합니다. 쿠폰과 적립금은 각각 어떻게 되나요'),
    ('배송', '금요일 오후 3시에 4만 8천 원어치를 주문했고 배송지가 섬입니다. 배송비와 도착 예상일을 알려 주세요'),
    ('회원', '지난달에 탈퇴했다가 다시 가입하려 합니다. 예전 적립금을 되살릴 수 있나요. 같은 전자우편 주소를 쓸 수 있나요'),
    ('수리', '산 지 13개월 된 제품이 고장 났는데 부품이 없다고 합니다. 저는 어떤 선택을 할 수 있나요'),
    ('결제', '계좌 이체로 주문하고 나흘째에 입금했습니다. 주문은 어떻게 되었나요. 다시 주문해야 하나요'),
    ('반품', '주문 제작 상품이 설명과 다른 색으로 왔습니다. 주문 제작 상품은 반품이 안 된다고 들었는데 어떻게 해야 하나요'),
    ('개인정보', '3년 전에 주문한 기록을 지워 달라고 하면 며칠 안에 처리되나요. 어떤 확인을 거치나요'),
    ('환불', '카드로 결제한 주문을 반품했고 창고에 도착한 지 닷새가 지났는데 취소 내역이 안 보입니다. 정상인가요'),
    ('배송', '출고된 뒤에 배송지를 바꾸고 싶습니다. 받는 사람이 없어 돌아오면 비용이 얼마나 드나요'),
]
rows = []
for i in range(60):
    hard = rnd.random() < 0.25
    cat, text = rnd.choice(HARD if hard else EASY)
    rows.append({'id': f'q{i + 1:03d}', 'category': cat, 'level': 'hard' if hard else 'easy', 'question': text + '?'})
with (here / 'questions.csv').open('w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'category', 'level', 'question'])
    w.writeheader(); w.writerows(rows)

# 한 달(2026-11) 사용량 기록 — 업무 다섯 가지. 연습 단가로 계산한 usd 를 함께 적는다.
PRICE = {'practice-small': (1.0, 5.0, 0.1, 1.25), 'practice-mid': (3.0, 15.0, 0.3, 3.75), 'practice-large': (15.0, 75.0, 1.5, 18.75)}
JOBS = [   # 이름표, 모델, 하루 호출 수, 고정 앞부분, 바뀌는 입력, 출력, 캐시 사용
    ('고객문의 답변', 'practice-mid', 40, 3200, 180, 220, True),
    ('회의록 요약', 'practice-mid', 6, 300, 5200, 600, False),
    ('상품 설명 쓰기', 'practice-large', 10, 900, 250, 700, False),
    ('문의 분류', 'practice-large', 60, 600, 120, 15, False),
    ('주간 보고 초안', 'practice-large', 1, 500, 9000, 1800, False),
]
out = []
for day in range(1, 31):
    weekend = (day % 7) in (0, 1)          # 2026-11-01 은 일요일
    for tag, model, per_day, fixed, var, outp, cache in JOBS:
        n = round(per_day * (0.25 if weekend else 1.0) * rnd.uniform(0.8, 1.2))
        if tag == '문의 분류' and day in (18, 19):
            n *= 6                          # 이틀 동안 같은 문의를 되풀이해 분류한 사고(4부 3교시가 찾는다)
        for k in range(n):
            hh = rnd.randint(9, 17); mm = rnd.randint(0, 59); ss = rnd.randint(0, 59)
            v = max(20, round(var * rnd.uniform(0.6, 1.5))); o = max(5, round(outp * rnd.uniform(0.6, 1.4)))
            if cache:
                hit = k > 0 and rnd.random() < 0.8
                u = {'input': v, 'cache_write': 0 if hit else fixed, 'cache_read': fixed if hit else 0, 'output': o}
            else:
                u = {'input': fixed + v, 'cache_write': 0, 'cache_read': 0, 'output': o}
            p = PRICE[model]
            usd = (u['input'] * p[0] + u['output'] * p[1] + u['cache_read'] * p[2] + u['cache_write'] * p[3]) / 1_000_000
            out.append({'time': f'2026-11-{day:02d} {hh:02d}:{mm:02d}:{ss:02d}', 'tag': tag, 'model': model, **u, 'usd': round(usd, 8), 'simulated': True})
out.sort(key=lambda r: r['time'])
with (here / 'usage_sample.csv').open('w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['time', 'tag', 'model', 'input', 'cache_write', 'cache_read', 'output', 'usd', 'simulated'])
    w.writeheader(); w.writerows(out)
print('questions', len(rows), '· usage rows', len(out), '· 한 달 합계 $', round(sum(r['usd'] for r in out), 2))
