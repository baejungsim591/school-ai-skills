"""도형 문제용: 좌표로 도형을 그리는 SVG 도우미 + 둘레·넓이 검산.
좌표는 cm, y는 아래쪽이 +. 그림의 길이 표시는 직접 지정한다."""
import math


def area(pts):
    """신발끈 공식(좌표 → 넓이)."""
    s = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))
    return abs(s) / 2


def perim(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:] + pts[:1]))


def cells_perim(cells):
    """단위 정사각형 칸 집합 {(x,y)}의 둘레(칸 변 개수)와 넓이(칸 수)."""
    e = 0
    for x, y in cells:
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if (x + dx, y + dy) not in cells: e += 1
    return e, len(cells)


class Fig:
    """items를 쌓아 SVG 문자열을 만든다. W,H는 도형 영역(cm), sc는 1cm당 px."""
    def __init__(self, W, H, sc=7, pad=22, padx=44):
        self.W, self.H, self.sc, self.pad, self.padx, self.it = W, H, sc, pad, padx, []

    def _p(self, x, y): return (self.padx + x * self.sc, self.pad + y * self.sc)

    def poly(self, pts, fill="#dbe6f7", stroke="#1a1a1a", w=1.4, dash=None, op=1):
        d = " ".join(f"{self._p(x, y)[0]:.1f},{self._p(x, y)[1]:.1f}" for x, y in pts)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.it.append(f'<polygon points="{d}" fill="{fill}" fill-opacity="{op}" stroke="{stroke}" stroke-width="{w}"{da}/>')
        return self

    def line(self, x1, y1, x2, y2, dash=None, stroke="#1a1a1a", w=1.1):
        a, b = self._p(x1, y1), self._p(x2, y2)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.it.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{stroke}" stroke-width="{w}"{da}/>')
        return self

    def text(self, x, y, s, anchor="middle", size=11, color="#1a1a1a", bold=False):
        a = self._p(x, y)
        fw = ' font-weight="bold"' if bold else ""
        self.it.append(f'<text x="{a[0]:.1f}" y="{a[1]:.1f}" text-anchor="{anchor}" font-size="{size}" fill="{color}"{fw} font-family="Malgun Gothic,sans-serif">{s}</text>')
        return self

    def svg(self):
        w = self.W * self.sc + 2 * self.padx; h = self.H * self.sc + 2 * self.pad
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.0f} {h:.0f}" style="display:block;margin:3px auto 0">{"".join(self.it)}</svg>'


def dims(f, pts, show, over=None, off=9):
    """다각형 pts의 변 번호(i = pts[i]→pts[i+1]) 중 show에 있는 변에 길이를 적는다. over={i:'㉠'}로 글자 바꿈."""
    over = over or {}
    n = len(pts)
    cx = sum(p[0] for p in pts) / n; cy = sum(p[1] for p in pts) / n
    for i in show:
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n]
        L = math.dist((x1, y1), (x2, y2))
        s = over.get(i, f"{L:g}cm")
        mx_, my_ = (x1 + x2) / 2, (y1 + y2) / 2
        if y1 == y2:   # 가로 변: 도형 바깥쪽(중심에서 먼 쪽) 위/아래
            dy = -off if my_ <= cy else off + 4
            f.text(mx_, my_ + dy / f.sc, s)
        elif x1 == x2:
            if mx_ <= cx: f.text(mx_ - 5 / f.sc, my_ + 4 / f.sc, s, anchor="end")
            else: f.text(mx_ + 5 / f.sc, my_ + 4 / f.sc, s, anchor="start")
        else:
            f.text(mx_, my_ - 4 / f.sc, s)
    return f


def rect_fig(w, h, sc=7, lab=True):
    pts = [(0, 0), (w, 0), (w, h), (0, h)]
    f = Fig(w, h, sc).poly(pts)
    if lab: dims(f, pts, [0, 1], over=None)
    return f, pts


if __name__ == "__main__":
    assert area([(0, 0), (4, 0), (4, 3), (0, 3)]) == 12 and perim([(0, 0), (4, 0), (4, 3), (0, 3)]) == 14
    assert cells_perim({(0, 0), (1, 0), (0, 1)}) == (8, 3)
    print("geo ok")
