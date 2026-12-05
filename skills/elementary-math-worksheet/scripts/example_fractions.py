"""견본: 분수의 덧셈과 뺄셈 + 직사각형 넓이 10문제 시험지.

실행: python example_fractions.py  → output/견본_분수와넓이.pdf (시험지 2쪽 + 정답과 풀이 1쪽)

새 시험지를 만들 때 이 파일을 복사해 문제 함수만 바꾼다.
규칙: 문제마다 정답을 코드로 다시 계산해 assert로 확인한다. assert를 통과해야 PDF가 만들어진다.
"""
import os
import sys
from fractions import Fraction as Fr
from math import gcd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from worksheet import F, M, T, EX, BOX, test_html2, write_pdf  # noqa: E402
from geo import Fig, area, perim, dims  # noqa: E402


def frac(x):
    """Fraction → 시험지 표기(자연수·진분수·대분수)."""
    x = Fr(x)
    if x.denominator == 1:
        return str(x.numerator)
    w, r = divmod(x.numerator, x.denominator)
    return M(w, r, x.denominator) if w else F(r, x.denominator)


def lcm(a, b):
    return a * b // gcd(a, b)


qs = []

# 1. 분모가 다른 진분수의 덧셈
a, b = Fr(2, 3), Fr(1, 4)
ans = a + b
assert ans == Fr(11, 12)
qs.append((f"계산해 보세요.{EX(f'{frac(a)} + {frac(b)} = □')}",
           f"분모 3과 4의 최소공배수 12로 통분합니다. {F(8, 12)} + {F(3, 12)} = <b>{frac(ans)}</b>"))

# 2. 받아올림이 있는 대분수의 덧셈
a, b = Fr(17, 6), Fr(13, 4)   # 2 5/6 + 3 1/4
ans = a + b
assert ans == Fr(73, 12)
qs.append((f"계산해 보세요.{EX(f'{frac(a)} + {frac(b)} = □')}",
           f"통분하면 {M(2, 10, 12)} + {M(3, 3, 12)}. 자연수끼리 5, 분수끼리 {F(13, 12)} = {M(1, 1, 12)}. 합은 <b>{frac(ans)}</b>"))

# 3. 받아내림이 있는 대분수의 뺄셈
a, b = Fr(13, 3), Fr(7, 4)    # 4 1/3 - 1 3/4
ans = a - b
assert ans == Fr(31, 12)
qs.append((f"계산해 보세요.{EX(f'{frac(a)} − {frac(b)} = □')}",
           f"통분하면 {M(4, 4, 12)} − {M(1, 9, 12)}. {F(4, 12)}에서 {F(9, 12)}를 뺄 수 없으니 1을 받아내려 {M(3, 16, 12)} − {M(1, 9, 12)} = <b>{frac(ans)}</b>"))

# 4. 오류 찾기 (개념 질문)
a, b = Fr(1, 2), Fr(1, 3)
wrong = Fr(a.numerator + b.numerator, a.denominator + b.denominator)
assert wrong == Fr(2, 5) and a + b == Fr(5, 6) and wrong != a + b
qs.append((f"민수는(은) {F(1, 2)} + {F(1, 3)} = {F(2, 5)}라고 계산했습니다. 잘못된 까닭을 쓰고 바르게 계산해 보세요.",
           f"분자끼리, 분모끼리 더하면 안 됩니다. 크기가 다른 조각이므로 6으로 통분해 {F(3, 6)} + {F(2, 6)} = <b>{F(5, 6)}</b>. "
           f"({F(2, 5)}는 {F(1, 2)}보다 작아서 더한 값이 될 수 없습니다.)"))

# 5. 크기 비교 (계산 없이)
x, y = Fr(5, 8), Fr(7, 12)
assert x > y
qs.append((f"두 분수 중 더 큰 것을 고르고, 1에서 얼마나 모자라는지로 설명해 보세요.{EX(f'{frac(x)} &nbsp;&nbsp; {frac(y)}')}",
           f"{F(5, 8)}은 1보다 {F(3, 8)}, {F(7, 12)}는 1보다 {F(5, 12)} 모자랍니다. 통분하면 {F(9, 24)} < {F(10, 24)}이므로 덜 모자라는 <b>{frac(x)}가</b> 더 큽니다."))

# 6. 문장제: 남은 양
total, used1, used2 = Fr(3), Fr(5, 4), Fr(2, 3)
left = total - used1 - used2
assert left == Fr(13, 12)
qs.append((f"리본 3m 중에서 {M(1, 1, 4)}m로 상자를 묶고, {F(2, 3)}m로 꽃을 만들었습니다. 남은 리본은 몇 m인가요?",
           f"3 − {M(1, 1, 4)} − {F(2, 3)} = {M(1, 9, 12)} − {F(8, 12)} = <b>{frac(left)}m</b>"))

# 7. 표 읽기
days = [("월", Fr(3, 4)), ("화", Fr(5, 6)), ("수", Fr(2, 3))]
s = sum(v for _, v in days)
assert s == Fr(9, 4)
qs.append(("요일별 달린 거리입니다. 사흘 동안 달린 거리는 모두 몇 km인가요?"
           + T([["요일"] + [d for d, _ in days], ["거리(km)"] + [frac(v) for _, v in days]]),
           f"12로 통분하면 {F(9, 12)} + {F(10, 12)} + {F(8, 12)} = {F(27, 12)} = <b>{frac(s)}km</b>"))

# 8. 어떤 수 구하기
known, result = Fr(5, 6), Fr(19, 8)   # □ + 5/6 = 2 3/8
box = result - known
assert box + known == result and box == Fr(37, 24)
qs.append((f"□에 알맞은 수를 구해 보세요.{EX(f'□ + {frac(known)} = {frac(result)}')}",
           f"□ = {frac(result)} − {frac(known)} = {M(2, 9, 24)} − {F(20, 24)}. {F(9, 24)}에서 {F(20, 24)}를 뺄 수 없으니 1을 받아내려 {M(1, 33, 24)} − {F(20, 24)} = <b>{frac(box)}</b>"))

# 9. 직사각형 넓이 (그림)
w, h = 9, 5
pts = [(0, 0), (w, 0), (w, h), (0, h)]
assert area(pts) == 45 and perim(pts) == 28
fig = Fig(w, h, sc=12)
fig.poly(pts)
dims(fig, pts, [0, 1])
qs.append((f"직사각형의 넓이와 둘레를 구해 보세요.{fig.svg()}",
           f"넓이 = 가로 × 세로 = 9 × 5 = <b>45cm²</b>, 둘레 = (9 + 5) × 2 = <b>28cm</b>"))

# 10. 둘레가 같은 직사각형 중 넓이가 가장 큰 것 (전수 탐색으로 확인)
P = 20
cands = [(a, P // 2 - a) for a in range(1, P // 2)]
best = max(cands, key=lambda c: c[0] * c[1])
assert best == (5, 5) and best[0] * best[1] == 25
qs.append(("둘레가 20cm인 직사각형을 만들려고 합니다. 가로와 세로가 자연수(cm)일 때, 넓이가 가장 큰 직사각형의 넓이는 몇 cm²인가요?",
           "가로 + 세로 = 10. (1,9) 9, (2,8) 16, (3,7) 21, (4,6) 24, (5,5) 25 → 가로와 세로가 같을수록 넓어집니다. <b>25cm²</b>"))

assert len(qs) == 10

if __name__ == "__main__":
    html = test_html2("견본 · 분수의 덧셈과 뺄셈과 넓이", qs, key_pages=1, name_line="5학년 ___반 ___번 &nbsp;이름 __________")
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "output")
    print(write_pdf("견본_분수와넓이", html, out))
