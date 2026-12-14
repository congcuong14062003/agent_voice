"""Browser UI for the local Voice Studio engine. No scripts are persisted."""
import base64, hmac, json, os, pathlib, tempfile, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import tao_giong as studio

ROOT = pathlib.Path(__file__).resolve().parent
HOST = os.getenv("VOICE_HOST", "127.0.0.1")
PASSWORD = os.getenv("VOICE_WEB_PASSWORD", "")
AUTH = ("Basic " + base64.b64encode(("studio:" + PASSWORD).encode()).decode()).encode()
LIMIT = 6000
DEMO = "Chào bạn. Một giọng đọc hay không chỉ truyền đạt câu chữ, mà còn giữ được cảm xúc của câu chuyện."
model = None
load_lock = threading.Lock()
job_lock = threading.Lock()
jobs = {}

def get_model():
    global model
    with load_lock:
        if model is None:
            model = studio.engine()
        return model

def bounded(raw, low, high):
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not low <= raw <= high:
        raise ValueError("Có thông số nằm ngoài khoảng cho phép.")
    return raw

def validate(data):
    text, voice = data.get("text", ""), data.get("voice")
    if not isinstance(text, str) or len(text) > LIMIT or not isinstance(voice, str) or not voice:
        raise ValueError("Chọn giọng và nhập tối đa 6.000 ký tự.")
    if data.get("preview") is True:
        text = studio.preview_text(text, data.get("useScript") is True) if text.strip() else DEMO
    if not text.strip():
        raise ValueError("Anh/chị chưa nhập kịch bản.")
    speed = bounded(data.get("speed", 1), .75, 1.35)
    pause = bounded(data.get("pause", 1), .6, 1.8)
    gain = bounded(data.get("gain", 0), -9, 6)
    rate = data.get("rate", 160)
    temperature = {"steady": .48, "balanced": .65, "varied": .78}.get(data.get("variation", "balanced"))
    if rate not in (128, 160, 192) or temperature is None:
        raise ValueError("Chất lượng MP3 hoặc độ biến hóa không hợp lệ.")
    return text, voice, speed, pause, gain, int(rate), temperature

def run(job, params):
    text, voice, speed, pause, gain, rate, temperature = params
    def report(i, total, *_):
        with job_lock:
            job["progress"] = round(98 * i / total) if total else 99
    try:
        m = get_model()
        if voice not in {key for _, key in m.list_preset_voices()}:
            raise ValueError("Giọng này không có trong danh sách.")
        with tempfile.TemporaryDirectory(prefix="voice-web-") as tmp:
            path = pathlib.Path(tmp) / "voice.mp3"
            studio.produce(m, text, voice, path, pause, speed, gain, rate, temperature, report=report)
            audio = path.read_bytes()
        with job_lock:
            job.update(status="done", progress=100, audio=audio, finished=time.monotonic())
    except ValueError as e:
        with job_lock:
            job.update(status="error", message=str(e), finished=time.monotonic())
    except Exception:
        with job_lock:
            job.update(status="error", message="Không tạo được MP3. Hãy thử lại với kịch bản ngắn hơn.", finished=time.monotonic())

class Handler(BaseHTTPRequestHandler):
    timeout = 20

    def log_message(self, *args):
        pass

    def send(self, code, content, mime="application/json; charset=utf-8", headers=()):
        if isinstance(content, dict):
            content = json.dumps(content, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; object-src 'none'; frame-ancestors 'none'")
        for key,value in headers:
            self.send_header(key,value)
        self.end_headers()
        self.wfile.write(content)

    def authorized(self):
        if PASSWORD and not hmac.compare_digest(self.headers.get("Authorization","").encode(), AUTH):
            self.send(401, {"error":"Cần mật khẩu được chủ trang cấp."}, headers=(("WWW-Authenticate",'Basic realm="Giong Doc Viet"'),))
            return False
        return True

    def do_GET(self):
        if not self.authorized():
            return
        route = urlsplit(self.path).path
        if route == "/":
            return self.send(200,(ROOT/"index.html").read_bytes(),"text/html; charset=utf-8")
        if route == "/api/voices":
            try:
                m=get_model()
                voices=[{"label":label,"key":key} for label,key in m.list_preset_voices()]
                return self.send(200,{"voices":voices,"presets":studio.PRESETS,"suggested":studio.SUGGESTED,"temp":studio.TEMP})
            except Exception:
                return self.send(503,{"error":"Chưa nạp được model giọng. Thử lại hoặc kiểm tra kết nối lúc mở lần đầu."})
        parts = route.strip("/").split("/")
        if len(parts) in (3,4) and parts[:2]==["api","jobs"]:
            with job_lock:
                job=jobs.get(parts[2])
                if job and time.monotonic()-job.get("finished",time.monotonic())>900:
                    job=None
                snapshot=job.copy() if job else None
            if not snapshot:
                return self.send(404,{"error":"Không tìm thấy lượt tạo hoặc tệp đã hết hạn."})
            if len(parts)==4:
                if parts[3]=="audio" and snapshot["status"]=="done":
                    return self.send(200,snapshot["audio"],"audio/mpeg",(("Content-Disposition",'attachment; filename="giong-doc-viet.mp3"'),))
                return self.send(404,{"error":"MP3 chưa sẵn sàng."})
            return self.send(200,{k:v for k,v in snapshot.items() if k not in ("audio","finished")})
        self.send(404,{"error":"Không tìm thấy trang."})

    def do_POST(self):
        if not self.authorized():
            return
        if self.path != "/api/jobs":
            return self.send(404,{"error":"Không tìm thấy trang."})
        if self.headers.get_content_type() != "application/json" or self.headers.get("Sec-Fetch-Site")=="cross-site":
            return self.send(415,{"error":"Yêu cầu không hợp lệ."})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if n > 48000 or n < 1:
                raise ValueError("Kịch bản vượt giới hạn.")
            body=json.loads(self.rfile.read(n))
            if not isinstance(body,dict):
                raise ValueError("Yêu cầu không hợp lệ.")
            params=validate(body)
        except (ValueError, TypeError):
            return self.send(400,{"error":"Chọn giọng, nhập tối đa 6.000 ký tự và kiểm tra thông số."})
        with job_lock:
            for key in list(jobs):
                if time.monotonic()-jobs[key].get("finished",time.monotonic())>900:
                    del jobs[key]
            if any(j["status"]=="working" for j in jobs.values()):
                return self.send(429,{"error":"Studio đang đọc một kịch bản khác. Anh/chị thử lại sau nhé."})
            while len(jobs)>=12:
                del jobs[next(iter(jobs))]
            uid=uuid.uuid4().hex
            job=jobs[uid]={"status":"working","progress":0}
        threading.Thread(target=run,args=(job,params),daemon=True).start()
        self.send(202,{"id":uid})

def main():
    if HOST not in ("127.0.0.1","localhost") and len(PASSWORD) < 12:
        raise SystemExit("Đặt VOICE_WEB_PASSWORD (ít nhất 12 ký tự) trước khi chạy ngoài máy cục bộ.")
    port=int(os.getenv("PORT","8765"))
    server=ThreadingHTTPServer((HOST,port),Handler)
    print(f"Giọng Đọc Việt: http://{HOST}:{port}",flush=True)
    server.serve_forever()

if __name__=="__main__":
    main()
