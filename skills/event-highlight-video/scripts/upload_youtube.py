"""유튜브 자동 업로드 (YouTube Data API v3) — 파이썬 표준 라이브러리만 사용

사용:
  python upload_youtube.py 영상.mp4                       # 가로 영상: 문구 파일의 「가로 영상 제목」 1번
  python upload_youtube.py 영상_세로.mp4 --shorts          # 세로 쇼츠: 「쇼츠 제목」 1번
  옵션: --pick 2 (제목 번호) --thumb thumb/가로_1.jpg --meta 유튜브_제목_설명_해시태그.txt
        --privacy private|unlisted (기본 private) --kids no|yes --dry-run (올리지 않고 내용만 보여 줌)

- 기본은 「비공개」로 올림. 공개 전환은 YouTube Studio에서 사람이 확인하고 직접 함(초상권 동의 확인 후).
- 처음 한 번 브라우저가 열려 채널 계정으로 허용을 누르면, 그 뒤로는 자동(토큰은 %USERPROFILE%\\.youtube_upload\\에 보관).
- 필요한 것: Google Cloud에서 받은 OAuth 「데스크톱 앱」 클라이언트 JSON
  → %USERPROFILE%\\.youtube_upload\\client_secret.json 에 둠(작업 폴더·채팅에 두지 말 것).
- 결과: 작업 폴더 「유튜브_업로드_기록.json」에 영상 ID·링크를 남김.
"""
import base64, hashlib, http.server, io, json, os, re, secrets, socket, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request

HOME = os.path.join(os.path.expanduser("~"), ".youtube_upload")
CLIENT = os.path.join(HOME, "client_secret.json")
TOKEN = os.path.join(HOME, "token.json")
SCOPE = "https://www.googleapis.com/auth/youtube.upload"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
HERE = os.getcwd()


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


# ---------------- 문구 파일 읽기 ----------------
def read_meta(path, shorts, pick):
    s = open(path, encoding="utf-8").read()
    sec = {}
    for m in re.finditer(r"■\s*([^\n]+)\n(.*?)(?=\n■|\Z)", s, re.S):
        sec[m.group(1).strip()] = m.group(2).strip()
    tkey = next(k for k in sec if ("쇼츠" in k if shorts else "가로" in k) and "제목" in k)
    titles = [re.sub(r"^\d+\.\s*", "", l).strip() for l in sec[tkey].splitlines() if re.match(r"^\d+\.", l.strip())]
    title = titles[int(pick) - 1]
    desc = sec.get(next((k for k in sec if "설명" in k), ""), "")
    tags_line = sec.get(next((k for k in sec if "해시태그" in k), ""), "")
    hashtags = re.findall(r"#(\S+)", tags_line)
    if not shorts:
        hashtags = [h for h in hashtags if h.lower() != "shorts"]
    elif "shorts" not in [h.lower() for h in hashtags] and "#shorts" not in title.lower():
        hashtags.append("shorts")
    desc = (desc + "\n\n" + " ".join("#" + h for h in hashtags)).strip()
    tags, total = [], 0
    for h in hashtags:                                   # 태그 합계 500자 제한 안쪽
        if total + len(h) + 1 > 450:
            break
        tags.append(h); total += len(h) + 1
    return title[:100], desc[:4900], tags


# ---------------- OAuth (데스크톱 앱, PKCE + 내 PC 127.0.0.1로 받기) ----------------
def post_form(url, data):
    req = urllib.request.Request(url, urllib.parse.urlencode(data).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def client_info():
    if not os.path.exists(CLIENT):
        sys.exit(f"OAuth 클라이언트 파일이 없습니다: {CLIENT}\n"
                 "Google Cloud 콘솔 → 사용자 인증 정보 → OAuth 클라이언트 ID(데스크톱 앱) → JSON 다운로드 → 위 경로에 client_secret.json 이름으로 저장")
    c = json.load(open(CLIENT, encoding="utf-8"))
    return c.get("installed") or c.get("web")


def login(ci):
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    redirect = f"http://127.0.0.1:{port}/"
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == state and "code" in q:
                got["code"] = q["code"][0]; msg = "허용 완료. 이 창을 닫고 돌아가세요."
            else:
                got["error"] = q.get("error", ["state 불일치"])[0]; msg = "허용하지 않았거나 오류: " + got["error"]
            b = msg.encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    srv = http.server.HTTPServer(("127.0.0.1", port), H)
    url = ci["auth_uri"] + "?" + urllib.parse.urlencode({
        "client_id": ci["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    print("브라우저에서 학교 유튜브 채널 계정으로 로그인 후 「허용」을 눌러 주세요.")
    if os.path.exists(CHROME):
        subprocess.Popen([CHROME, url])
    else:
        import webbrowser; webbrowser.open(url)
    srv.timeout = 300
    t0 = time.time()
    while not got and time.time() - t0 < 300:
        srv.handle_request()
    srv.server_close()
    if "code" not in got:
        sys.exit("로그인을 마치지 못했습니다: " + got.get("error", "시간 초과(5분)"))
    tok = post_form(ci["token_uri"], {"code": got["code"], "client_id": ci["client_id"], "client_secret": ci.get("client_secret", ""),
                                      "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier})
    return tok


def access_token():
    ci = client_info()
    os.makedirs(HOME, exist_ok=True)
    tok = json.load(open(TOKEN, encoding="utf-8")) if os.path.exists(TOKEN) else None
    if tok and tok.get("refresh_token"):
        try:
            r = post_form(ci["token_uri"], {"client_id": ci["client_id"], "client_secret": ci.get("client_secret", ""),
                                            "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"})
            return r["access_token"]
        except urllib.error.HTTPError as e:
            print("저장된 허용이 만료되어 다시 로그인합니다:", e.code)
    tok = login(ci)
    json.dump({"refresh_token": tok.get("refresh_token")}, open(TOKEN, "w", encoding="utf-8"))   # 접근 토큰은 저장하지 않음
    return tok["access_token"]


# ---------------- 업로드 ----------------
def upload(at, path, body):
    size = os.path.getsize(path)
    init = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        json.dumps(body).encode("utf-8"),
        {"Authorization": f"Bearer {at}", "Content-Type": "application/json; charset=UTF-8",
         "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"}, method="POST")
    with urllib.request.urlopen(init, timeout=60) as r:
        loc = r.headers["Location"]
    CH = 8 << 20
    pos, tries = 0, 0
    with open(path, "rb") as f:
        while True:
            f.seek(pos); chunk = f.read(CH); end = pos + len(chunk) - 1
            req = urllib.request.Request(loc, chunk, {"Authorization": f"Bearer {at}", "Content-Length": str(len(chunk)),
                                                      "Content-Range": f"bytes {pos}-{end}/{size}"}, method="PUT")
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    return json.load(r)                  # 200/201: 끝
            except urllib.error.HTTPError as e:
                if e.code == 308:                        # 이어 올리기
                    rng = e.headers.get("Range")
                    pos = int(rng.split("-")[1]) + 1 if rng else 0
                    tries = 0
                    print(f"\r  {pos / size * 100:5.1f}%", end="", flush=True)
                    continue
                if e.code in (500, 502, 503, 504) and tries < 6:
                    tries += 1; time.sleep(2 ** tries); pos = resume_pos(at, loc, size); continue
                raise SystemExit(f"업로드 실패 {e.code}: {e.read().decode('utf-8', 'replace')[:500]}")
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if tries < 6:
                    tries += 1; time.sleep(2 ** tries); pos = resume_pos(at, loc, size); continue
                raise


def resume_pos(at, loc, size):
    req = urllib.request.Request(loc, b"", {"Authorization": f"Bearer {at}", "Content-Range": f"bytes */{size}"}, method="PUT")
    try:
        urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as e:
        if e.code == 308 and e.headers.get("Range"):
            return int(e.headers["Range"].split("-")[1]) + 1
    return 0


def set_thumb(at, vid, path):
    from PIL import Image
    im = Image.open(path).convert("RGB")
    q = 92
    while True:                                          # 2MB 제한
        buf = io.BytesIO(); im.save(buf, "JPEG", quality=q); data = buf.getvalue()
        if len(data) < 2_000_000 or q < 50:
            break
        q -= 8
    req = urllib.request.Request(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}", data,
                                 {"Authorization": f"Bearer {at}", "Content-Type": "image/jpeg"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=120); return "ok"
    except urllib.error.HTTPError as e:
        return f"실패 {e.code}: {e.read().decode('utf-8', 'replace')[:300]}"


def main():
    if "--set-thumb" in sys.argv:                          # 이미 올린 영상에 썸네일만: --set-thumb 영상ID또는링크 그림.jpg
        i = sys.argv.index("--set-thumb"); vid, path = sys.argv[i + 1], sys.argv[i + 2]
        vid = re.sub(r".*(?:youtu\.be/|v=|/video/|/shorts/)([\w-]{11}).*", r"\1", vid)
        if not os.path.isfile(path):
            sys.exit(f"썸네일 파일 없음: {path}")
        print(vid, "썸네일:", set_thumb(access_token(), vid, path)); return
    files = [a for a in sys.argv[1:] if a.lower().endswith((".mp4", ".mov"))]
    if not files:
        sys.exit(__doc__)
    path = files[0]
    shorts = "--shorts" in sys.argv
    meta = arg("--meta", "유튜브_제목_설명_해시태그.txt")
    title, desc, tags = read_meta(meta, shorts, arg("--pick", "1"))
    privacy = arg("--privacy", "private")
    if privacy not in ("private", "unlisted"):
        sys.exit("공개(public) 업로드는 이 스크립트로 하지 않습니다. 비공개로 올린 뒤 YouTube Studio에서 확인하고 직접 공개로 바꿔 주세요.")
    thumb = arg("--thumb")
    if thumb and not os.path.isfile(thumb):              # 올리기 전에 확인(올린 뒤 실패하면 영상 ID를 잃음)
        sys.exit(f"썸네일 파일 없음: {thumb}")
    status = {"privacyStatus": privacy}
    status["selfDeclaredMadeForKids"] = arg("--kids", "no") == "yes"   # 학교 행사 영상은 기본 아동용 아님(2026-12-05 사용자 지시)
    body = {"snippet": {"title": title, "description": desc, "tags": tags, "categoryId": "27",   # 27 = 교육
                        "defaultLanguage": "ko", "defaultAudioLanguage": "ko"},
            "status": status}
    print(f"파일: {path} ({os.path.getsize(path) / 1e6:.0f}MB)\n공개 범위: {privacy}\n제목: {title}\n태그: {', '.join(tags)}\n썸네일: {thumb or '없음'}\n--- 설명 ---\n{desc}\n------------")
    if "--dry-run" in sys.argv:
        print("(미리보기만 함, 올리지 않음)"); return
    at = access_token()
    print("업로드 중...")
    r = upload(at, path, body)
    vid = r["id"]
    print(f"\r  100.0%\n완료: https://youtu.be/{vid}  (상태: {r.get('status', {}).get('privacyStatus')})")
    try:
        t = set_thumb(at, vid, thumb) if thumb else "없음"
    except Exception as e:                                  # 썸네일이 실패해도 기록은 남김
        t = f"실패: {e}"
    if thumb:
        print("썸네일:", t)
    log = os.path.join(HERE, "유튜브_업로드_기록.json")
    rows = json.load(open(log, encoding="utf-8")) if os.path.exists(log) else []
    rows.append({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "file": os.path.basename(path), "id": vid, "url": f"https://youtu.be/{vid}",
                 "studio": f"https://studio.youtube.com/video/{vid}/edit", "title": title, "privacy": r.get("status", {}).get("privacyStatus"),
                 "thumbnail": t})
    json.dump(rows, open(log, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("기록:", log, "\n공개하려면 YouTube Studio에서 확인 후 직접 공개로 바꿔 주세요:", rows[-1]["studio"])


if __name__ == "__main__":
    main()
