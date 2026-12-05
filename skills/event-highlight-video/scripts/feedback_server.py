"""영상 편집 피드백 페이지 서버 (내 PC에서만 열림: 127.0.0.1)

python feedback_server.py [영상 폴더] [--port 8765] [--no-open]

- 영상 폴더(기본: 이 스크립트가 있는 폴더)의 mp4·mov·webm·m4v를 목록으로 보여 주고 재생한다(구간 이동 지원).
- 메모는 그 폴더의 「피드백.json」에 바로 저장된다. Claude가 이 파일을 읽어 수정하고,
  반영한 항목에 "done": true, "done_note": "무엇을 고쳤는지"를 적으면 페이지 목록에 체크 표시가 뜬다.
- 외부 접속 차단: 127.0.0.1에만 열고, Host 머리글이 127.0.0.1/localhost가 아니면 거절한다.
표준 라이브러리만 사용.
"""
import json, os, sys, re, time, uuid, threading, webbrowser, subprocess
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
args = [a for a in sys.argv[1:] if not a.startswith("--")]
FOLDER = os.path.abspath(args[0]) if args else HERE
PORT = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8765
FB = os.path.join(FOLDER, "피드백.json")
PAGE = os.path.join(HERE, "feedback_page.html")
EXT = (".mp4", ".mov", ".webm", ".m4v")
LOCK = threading.Lock()


def load():
    if not os.path.exists(FB):
        return {"folder": FOLDER, "items": []}
    with open(FB, encoding="utf-8") as f:
        return json.load(f)


def save(data):
    tmp = FB + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, FB)


def label(t):
    t = max(0.0, float(t))
    m, s = divmod(t, 60)
    return f"{int(m)}:{s:04.1f}" if s % 1 else f"{int(m)}:{int(s):02d}"


def videos():
    out = []
    for n in os.listdir(FOLDER):
        p = os.path.join(FOLDER, n)
        if os.path.isfile(p) and n.lower().endswith(EXT):
            st = os.stat(p)
            out.append({"name": n, "size": st.st_size, "mtime": st.st_mtime})
    # 작업용(_로 시작) 파일은 뒤로, 나머지는 최근 것 먼저
    out.sort(key=lambda v: (v["name"].startswith("_"), -v["mtime"]))
    return out


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403)
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            b = open(PAGE, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            return self.wfile.write(b)
        if path == "/api/videos":
            return self._json({"folder": FOLDER, "videos": videos()})
        if path == "/api/feedback":
            with LOCK:
                d = load()
            d["mtime"] = os.path.getmtime(FB) if os.path.exists(FB) else 0
            return self._json(d)
        if path.startswith("/media/"):
            return self._media(unquote(path[len("/media/"):]))
        self.send_error(404)

    def _media(self, name):
        name = os.path.basename(name)
        p = os.path.join(FOLDER, name)
        if not name.lower().endswith(EXT) or not os.path.isfile(p):
            return self.send_error(404)
        size = os.path.getsize(p)
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        m = re.match(r"bytes=(\d*)-(\d*)", rng or "")
        if m:
            if m.group(1):
                start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), size - 1)
            elif m.group(2):
                start = max(0, size - int(m.group(2)))
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                return self.end_headers()
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        ctype = {"mp4": "video/mp4", "m4v": "video/mp4", "mov": "video/quicktime", "webm": "video/webm"}[name.rsplit(".", 1)[1].lower()]
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        try:
            with open(p, "rb") as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass

    def do_POST(self):
        if not self._host_ok():
            return self.send_error(403)
        # 다른 사이트에서 보낸 요청 차단
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).hostname not in ("127.0.0.1", "localhost"):
            return self.send_error(403)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._json({"error": "bad json"}, 400)
        path = urlparse(self.path).path
        with LOCK:
            d = load()
            items = d.setdefault("items", [])
            if path == "/api/feedback/add":
                text = (body.get("text") or "").strip()
                if not text:
                    return self._json({"error": "empty"}, 400)
                it = {"id": uuid.uuid4().hex[:8], "video": os.path.basename(body.get("video") or ""),
                      "time": round(float(body.get("time") or 0), 2), "time_label": label(body.get("time") or 0),
                      "text": text, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                      "done": False, "done_note": "", "done_at": None}
                items.append(it)
                save(d)
                return self._json(it)
            if path == "/api/feedback/update":
                for it in items:
                    if it["id"] == body.get("id"):
                        if body.get("delete"):
                            items.remove(it)
                        else:
                            if "text" in body:
                                it["text"] = str(body["text"]).strip()
                            if "done" in body:   # 사용자가 직접 체크/해제할 때
                                it["done"] = bool(body["done"])
                                it["done_at"] = time.strftime("%Y-%m-%d %H:%M:%S") if it["done"] else None
                        save(d)
                        return self._json({"ok": True})
                return self._json({"error": "not found"}, 404)
        self.send_error(404)


def main():
    global PORT
    for p in range(PORT, PORT + 20):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), H)
            PORT = p
            break
        except OSError:
            continue
    else:
        sys.exit("빈 포트를 찾지 못함")
    url = f"http://127.0.0.1:{PORT}/"
    print(f"피드백 페이지: {url}\n영상 폴더: {FOLDER}\n피드백 파일: {FB}\n끄려면 이 창을 닫거나 Ctrl+C", flush=True)
    if "--no-open" not in sys.argv:
        chrome = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        if os.path.exists(chrome):
            subprocess.Popen([chrome, url])
        else:
            webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
