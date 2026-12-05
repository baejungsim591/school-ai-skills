"""초등 수학 시험지 공용 도구.

- 분수·대분수·표·식 조각(F, M, T, EX, BOX)
- A4 2단 풀이형 시험지 + 정답과 풀이 쪽(test_html, test_html2)
- 틀린 문제·안 푼 문제 답 노트(note_html)
- 숫자·분수 뒤 조사 자동 교정(fix_josa)
- Chrome(또는 Chromium) 헤드리스로 PDF 변환(write_pdf)

정답은 이 파일이 아니라 문제를 만드는 쪽에서 assert로 직접 계산해 확인한다.
"""
import os
import re
import shutil
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = os.path.dirname(os.path.abspath(__file__))

# 머리말 오른쪽에 들어갈 칸. 학년이 다르면 바꾸거나 test_html2(..., name_line=...)로 넘긴다.
NAME_LINE = "___학년 ___반 ___번 &nbsp;이름 __________"

# 받침 없이 끝나는데 숫자 규칙에 걸리지 않는 낱말 중, 조사가 자주 틀리는 것을 적어 둔다.
NO_BATCHIM_WORDS = ("쿠키", "과자")


def find_chrome():
    """CHROME 환경 변수 → 흔한 설치 위치 → PATH 순으로 찾는다."""
    env = os.environ.get("CHROME")
    if env and os.path.exists(env):
        return env
    for p in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ):
        if os.path.exists(p):
            return p
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    raise FileNotFoundError("Chrome/Chromium을 찾지 못했습니다. CHROME 환경 변수에 실행 파일 경로를 넣어 주세요.")


with open(os.path.join(BASE, "worksheet.css"), encoding="utf-8") as _f:
    CSS = _f.read() + """
.f{display:inline-flex;flex-direction:column;vertical-align:middle;text-align:center;line-height:1.15;margin:0 2px;font-size:.95em}
.f i{font-style:normal;padding:0 3px}.f i:first-child{border-bottom:1px solid #1a1a1a}
.w{font-size:1.05em}.mx{white-space:nowrap}
table.t{border-collapse:collapse;margin:4px auto 0;font-size:13px}
table.t td,table.t th{border:1px solid #666;padding:1px 9px;text-align:center;min-width:26px}
table.t th{background:#eef2fa}
.keyp{width:210mm;height:297mm;margin:10mm auto;background:#fff;padding:10mm 11mm;overflow:hidden;box-sizing:border-box}
.keyp h1{font-size:16px;text-align:center;border:3px double #1a1a1a;padding:5px;margin:0 0 4mm}
.keyp .c2{column-count:2;column-gap:7mm;column-rule:1px solid #bbb}
.keyp .it{break-inside:avoid;font-size:var(--fs,11.6px);line-height:1.5;margin:0 0 var(--mb,3mm);display:flex;gap:5px}
.keyp .it .n{min-width:1.7em;font-weight:bold;color:#2b5aa8}
.keyp .it .f{font-size:.9em}
@media print{.keyp{margin:0}}
"""

# ---------------------------------------------------------------- 조사 자동 교정
# 숫자·분수 뒤(분수는 분자를 마지막으로 읽는다), 「은(는)」 같은 겹표기, 받침 없는 낱말 뒤.
_JO = re.compile(r'(?:<span class="f"><i>(\d+)</i><i>[^<]*</i></span>(?:</span>)?|(\d+))(으로|로|을|를|은|는|이|가|와|과)(?![가-힣])')
_PH = re.compile(r'([가-힣])(은\(는\)|는\(은\)|을\(를\)|를\(을\)|이\(가\)|가\(이\)|와\(과\)|과\(와\)|으로\(로\)|로\(으로\))')


def _pick(jo, bat, rieul):
    if jo in ("을", "를"):
        return "을" if bat else "를"
    if jo in ("은", "는"):
        return "은" if bat else "는"
    if jo in ("이", "가"):
        return "이" if bat else "가"
    if jo in ("와", "과"):
        return "과" if bat else "와"
    return "로" if (not bat or rieul) else "으로"


def fix_josa(h):
    """시험지 HTML 전체의 조사를 받침에 맞게 고친다. 사람 이름 뒤에는 「은(는)」처럼 겹표기로 쓰면 된다."""
    def ph(m):
        o = ord(m.group(1)) - 0xAC00
        j = o % 28
        return m.group(1) + _pick(m.group(2)[0] if m.group(2)[0] != "으" else "으로", j != 0, j == 8)

    def num(m):
        d = (m.group(1) or m.group(2))[-1]
        return m.group(0)[:-len(m.group(3))] + _pick(m.group(3), d in "013678", d in "178")

    h = _PH.sub(ph, h)
    h = _JO.sub(num, h)
    words = "|".join(map(re.escape, NO_BATCHIM_WORDS))
    if words:
        h = re.sub(rf"({words})(은|을)(?![가-힣])", lambda m: m.group(1) + {"은": "는", "을": "를"}[m.group(2)], h)
    return h


assert fix_josa("10를 3를 11가 5은 20로 3로 120로 7으로") == "10을 3을 11이 5는 20으로 3으로 120으로 7로"
assert fix_josa('<span class="f"><i>5</i><i>8</i></span>과 <span class="f"><i>3</i><i>5</i></span>와') == '<span class="f"><i>5</i><i>8</i></span>와 <span class="f"><i>3</i><i>5</i></span>과'
assert fix_josa("민호은(는) 서연은(는) 책을(를) 필통을(를) 쿠키은 과자을 3개") == "민호는 서연은 책을 필통을 쿠키는 과자를 3개"
assert fix_josa("3가지 12이므로 5이면") == "3가지 12이므로 5이면"
assert fix_josa('<span class="mx"><span class="w">2</span><span class="f"><i>3</i><i>4</i></span></span>를') == '<span class="mx"><span class="w">2</span><span class="f"><i>3</i><i>4</i></span></span>을'


# ---------------------------------------------------------------- 조각
def F(a, b):
    """분수 a/b (세로 분수)."""
    return f'<span class="f"><i>{a}</i><i>{b}</i></span>'


def M(w, a, b):
    """대분수 w와 a/b. 줄바꿈으로 갈라지지 않는다."""
    return f'<span class="mx"><span class="w">{w}</span>{F(a, b)}</span>'


def T(rows):
    """표. 각 행의 첫 칸은 머리 칸(th)."""
    return '<table class="t">' + ''.join(
        '<tr><th>' + r[0] + '</th>' + ''.join(f'<td>{c}</td>' for c in r[1:]) + '</tr>' for r in rows) + '</table>'


def EX(s):
    """가운데 정렬한 식 한 줄."""
    return f'<div class="ex">{s}</div>'


def BOX(*items):
    """보기 상자."""
    return '<div class="box">' + ''.join(f'<span>{x}</span>' for x in items) + '</div>'


# ---------------------------------------------------------------- 시험지
def _page(title, idx, total, items, start, name_line):
    def col(its, s):
        return ''.join(f'<section class="q"><div class="qt"><b class="no">{s+i}.</b> {q}</div><div class="work"></div></section>'
                       for i, (q, a) in enumerate(its))
    return (f'<div class="sheet"><header><span class="u">{title}</span><span class="pg">{idx} / {total}쪽</span>'
            f'<span class="nm">{name_line}</span></header><div class="cols">'
            f'<div class="col">{col(items[:3], start)}</div><div class="col">{col(items[3:], start+3)}</div></div></div>')


def _doc(title, body, extra=""):
    return f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>{title}</title><style>{CSS}</style></head><body>{body}{extra}</body></html>'


def test_html(title, qs, name_line=NAME_LINE):
    """qs = [(문제 HTML, 정답과 풀이 HTML), ...]. 한 쪽에 5문제(왼쪽 3·오른쪽 2) + 맨 뒤 정답 한 쪽."""
    n = -(-len(qs) // 5)
    pages = ''.join(_page(title, p + 1, n, qs[p*5:p*5+5], p*5+1, name_line) for p in range(n))
    rows = ''.join(f'<div class="it"><span class="n">{i+1}.</span><span>{a}</span></div>' for i, (q, a) in enumerate(qs))
    key = f'<div class="keyp"><h1>{title} · 정답과 풀이</h1><div class="c2">{rows}</div></div>'
    return _doc(title, fix_josa(pages + key))


FIT_JS = """<script>
// 풀이 쪽마다 글자 크기와 줄 간격을 키워 쪽 아래까지 채운다. 넘치면 한 단계 전 값으로 되돌린다.
document.querySelectorAll('.keyp').forEach(p=>{
 const c=p.querySelector('.c2');
 const lim=()=>p.getBoundingClientRect().top+p.clientHeight-parseFloat(getComputedStyle(p).paddingBottom)-2;
 const fits=()=>c.getBoundingClientRect().bottom<=lim()&&c.scrollWidth<=c.clientWidth+1;
 const set=(f,m)=>{p.style.setProperty('--fs',f+'px');p.style.setProperty('--mb',m+'px');};
 let fs=11.6;
 for(let f=11.6;f<=15.5;f+=.1){set(f,f*.9);if(!fits())break;fs=f;}
 let m=fs*.9;
 for(;m<34;m+=1){set(fs,m+1);if(!fits())break;}
 set(fs,m);p.dataset.fs=fs.toFixed(1);p.dataset.mb=m.toFixed(0);
});
</script>"""


def test_html2(title, qs, key_pages=2, name_line=NAME_LINE):
    """문제 5개씩 시험지 + 자세한 정답과 풀이 key_pages쪽(2단, 글자 크기 자동 맞춤)."""
    n = -(-len(qs) // 5)
    pages = ''.join(_page(title, p + 1, n, qs[p*5:p*5+5], p*5+1, name_line) for p in range(n))
    per = -(-len(qs) // key_pages)
    keys = ''
    for k in range(key_pages):
        rows = ''.join(f'<div class="it"><span class="n">{i+1}.</span><span>{a}</span></div>'
                       for i, (q, a) in enumerate(qs) if k*per <= i < (k+1)*per)
        keys += f'<div class="keyp"><h1>{title} · 정답과 풀이 ({k+1}/{key_pages})</h1><div class="c2">{rows}</div></div>'
    return _doc(title, fix_josa(pages + keys), FIT_JS)


# ---------------------------------------------------------------- 틀린 문제·안 푼 문제 답 노트
NOTE_CSS = """
@page{size:A4;margin:12mm 12mm}
*{box-sizing:border-box}
body{margin:0;font-family:"Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;color:#1a1a1a;font-size:11.5px;line-height:1.5}
h1{font-size:19px;text-align:center;border:3px double #1a1a1a;padding:6px;margin:0 0 3mm}
h2{font-size:14px;color:#2b5aa8;margin:5mm 0 2mm;border-bottom:2px solid #2b5aa8;padding-bottom:1px}
p.n{margin:1mm 0;color:#444;font-size:10.5px}
table{width:100%;border-collapse:collapse;margin-bottom:2mm}
th,td{border:1px solid #999;padding:3px 6px;vertical-align:top}
th{background:#eef2fa;font-size:10.5px}
tr{page-break-inside:avoid;break-inside:avoid}
tr.h{break-after:avoid;page-break-after:avoid}
h2,p.n{break-after:avoid;page-break-after:avoid}
td.p{width:22mm;font-size:10.5px}
td.m{width:53mm;font-size:10.5px}
td.me{width:25mm;font-size:10.5px;color:#7a1f1f}
.tag{display:inline-block;border-radius:3px;padding:0 4px;font-size:10px;color:#fff}
.bad{background:#b3261e}.blank{background:#1f5fbf}.chk{background:#666}
.f{display:inline-flex;flex-direction:column;vertical-align:middle;text-align:center;line-height:1.15;margin:0 2px;font-size:.95em}
.f i{font-style:normal;padding:0 3px}.f i:first-child{border-bottom:1px solid #1a1a1a}
.w{font-size:1.05em}.mx{white-space:nowrap}
"""

NOTE_TAGS = {"틀림": "bad", "안 푼 문제": "blank", "확인 필요": "chk"}


def note_html(title, intro, sections, tail=()):
    """sections = [(제목, 설명, [(위치, 문제, 학생 답, 정답과 풀이, 상태), ...]), ...]
    상태는 「틀림」「안 푼 문제」「확인 필요」(손글씨를 읽지 못함) 중 하나."""
    out = f'<h1>{title}</h1>' + ''.join(f'<p class="n">{t}</p>' for t in intro)
    for head, desc, rows in sections:
        out += f'<h2>{head}</h2>' + (f'<p class="n">{desc}</p>' if desc else '')
        out += '<table><tr class="h"><th>위치</th><th>문제</th><th>학생 답</th><th>정답과 풀이</th></tr>'
        for pos, q, mine, ans, tag in rows:
            out += (f'<tr><td class="p">{pos}<br><span class="tag {NOTE_TAGS[tag]}">{tag}</span></td>'
                    f'<td class="m">{q}</td><td class="me">{mine}</td><td>{ans}</td></tr>')
        out += '</table>'
    out += ''.join(f'<p class="n">{t}</p>' for t in tail)
    return f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>{title}</title><style>{NOTE_CSS}</style></head><body>{fix_josa(out)}</body></html>'


# ---------------------------------------------------------------- PDF
def write_pdf(name, html, out_dir="output"):
    """out_dir/html/name.html을 저장하고 out_dir/name.pdf로 인쇄한다. 같은 이름의 PDF가 있으면 먼저 지운다."""
    out_dir = os.path.abspath(out_dir)
    os.makedirs(os.path.join(out_dir, "html"), exist_ok=True)
    hp = os.path.join(out_dir, "html", name + ".html")
    pp = os.path.join(out_dir, name + ".pdf")
    with open(hp, "w", encoding="utf-8") as f:
        f.write(html)
    if os.path.exists(pp):
        os.remove(pp)  # 덮어쓰기가 안 되고 옛 PDF가 남는 경우가 있었다
    subprocess.run([find_chrome(), "--headless", "--disable-gpu", "--no-pdf-header-footer",
                    "--print-to-pdf=" + pp, "file:///" + hp.replace("\\", "/")], check=True, capture_output=True)
    if not os.path.exists(pp):
        raise RuntimeError("PDF가 만들어지지 않았습니다: " + pp)
    return pp
