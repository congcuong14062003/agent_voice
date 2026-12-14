"""Local-only browser app for reference voices; no cloud or shared endpoints."""
import base64, binascii, json, os, pathlib, subprocess, tempfile, threading, time, uuid, wave
import studio_web as sw

CLONE = "__local_clone__"
LABEL = "Giọng từ file mẫu"
MAX_AUDIO = 10 * 1024 * 1024
MAX_BODY = ((MAX_AUDIO + 2) // 3) * 4 + 64000

def normalize_reference(raw, temp):
    from imageio_ffmpeg import get_ffmpeg_exe
    import numpy as np
    source = temp / "source.audio"
    reference = temp / "reference.wav"
    source.write_bytes(raw)
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        subprocess.run([get_ffmpeg_exe(), "-v", "error", "-nostdin", "-i", str(source),
                        "-map", "0:a:0", "-vn", "-t", "21", "-ac", "1", "-ar", "24000",
                        "-c:a", "pcm_s16le", str(reference)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=35, **options)
    except (subprocess.SubprocessError, OSError):
        raise ValueError("Không đọc được file mẫu. Hãy thử WAV, MP3 hoặc M4A không bị khóa.")
    finally:
        source.unlink(missing_ok=True)
    with wave.open(str(reference), "rb") as file:
        seconds = file.getnframes() / file.getframerate()
        if not 3 <= seconds <= 20.05:
            raise ValueError("Hãy chọn một đoạn giọng mẫu dài từ 3 đến 20 giây.")
        samples = np.frombuffer(file.readframes(file.getnframes()), dtype="<i2").astype(np.float32)/32768
    if np.sqrt(np.mean(samples**2)) < .002 or np.max(np.abs(samples)) < .015:
        raise ValueError("Giọng mẫu quá nhỏ hoặc gần như im lặng.")
    return reference

class ReferenceModel:
    def __init__(self, model, reference):
        self.model = model
        self.sample_rate = model.sample_rate
        self.reference = str(reference)
    def list_preset_voices(self):
        return [(LABEL, CLONE)]
    def infer(self, text, voice=None, **settings):
        return self.model.infer(text, ref_audio=self.reference, denoise=False, **settings)

def render_clone(job, params, encoded):
    text, _, speed, pause, gain, rate, temperature = params
    def progress(i, total, *_):
        with sw.job_lock:
            job["progress"] = round(98*i/total) if total else 99
    model = None
    try:
        try:
            raw = base64.b64decode(encoded, validate=True)
        except binascii.Error as error:
            raise ValueError("Không đọc được dữ liệu file mẫu.") from error
        del encoded
        if not 1 <= len(raw) <= MAX_AUDIO:
            raise ValueError("File mẫu phải nhỏ hơn hoặc bằng 10 MB.")
        with tempfile.TemporaryDirectory(prefix="voice-clone-") as directory:
            tmp = pathlib.Path(directory)
            reference = normalize_reference(raw, tmp)
            del raw
            model = sw.get_model()
            path = tmp / "clone.mp3"
            try:
                sw.studio.produce(ReferenceModel(model, reference), text, CLONE, path,
                                  pause, speed, gain, rate, temperature, report=progress)
                audio = path.read_bytes()
            finally:
                cache = getattr(model, "_ref_cache", None)
                if hasattr(cache, "clear"):
                    cache.clear()
        with sw.job_lock:
            job.update(status="done", progress=100, audio=audio, finished=time.monotonic())
    except ValueError as error:
        with sw.job_lock:
            job.update(status="error", message=str(error), finished=time.monotonic())
    except Exception:
        with sw.job_lock:
            job.update(status="error", message="Không tạo được giọng từ mẫu. Thử 5–12 giây giọng nói rõ, không nhạc nền.", finished=time.monotonic())

class LocalCloneHandler(sw.Handler):
    def local(self):
        port = self.server.server_port
        allowed = {f"127.0.0.1:{port}",f"localhost:{port}"}
        if self.headers.get("Host") not in allowed or self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.send(403, {"error":"Bản clone chỉ chạy trên máy này."})
            return False
        if self.command == "POST" and self.headers.get("Origin") not in {"http://"+host for host in allowed}:
            self.send(403, {"error":"Hãy mở bản Studio cục bộ rồi thử lại."})
            return False
        return True

    def do_GET(self):
        if not self.local():
            return
        if self.path == "/":
            return self.send(200,(sw.ROOT/"clone.html").read_bytes(),"text/html; charset=utf-8")
        super().do_GET()

    def do_POST(self):
        if not self.local():
            return
        if self.path != "/api/clone-jobs":
            return super().do_POST()
        if self.headers.get_content_type() != "application/json":
            return self.send(415,{"error":"Yêu cầu không hợp lệ."})
        try:
            length = int(self.headers.get("Content-Length","0"))
        except ValueError:
            length = 0
        if not 1 <= length <= MAX_BODY:
            return self.send(413,{"error":"Giọng mẫu tối đa 10 MB."})
        try:
            body = json.loads(self.rfile.read(length))
            if not isinstance(body,dict) or body.get("consent") is not True or body.get("voice") != CLONE:
                return self.send(400,{"error":"Chọn mẫu và xác nhận anh/chị được phép dùng giọng này."})
            encoded = body.pop("sample", None)
            if not isinstance(encoded,str) or not 1 <= len(encoded) <= ((MAX_AUDIO+2)//3)*4:
                return self.send(400,{"error":"Hãy chọn một file giọng mẫu tối đa 10 MB."})
            params = sw.validate(body)
        except (ValueError,TypeError):
            return self.send(400,{"error":"Kịch bản hoặc thông số giọng chưa hợp lệ."})
        with sw.job_lock:
            for key in list(sw.jobs):
                if time.monotonic()-sw.jobs[key].get("finished",time.monotonic())>900:
                    del sw.jobs[key]
            if any(item["status"]=="working" for item in sw.jobs.values()):
                return self.send(429,{"error":"Studio đang xử lý một kịch bản khác."})
            while len(sw.jobs)>=12:
                del sw.jobs[next(iter(sw.jobs))]
            key=uuid.uuid4().hex
            job=sw.jobs[key]={"status":"working","progress":0}
        threading.Thread(target=render_clone,args=(job,params,encoded),daemon=True).start()
        self.send(202,{"id":key})

def main():
    port=int(os.getenv("VOICE_CLONE_PORT","8766"))
    server=sw.ThreadingHTTPServer(("127.0.0.1",port),LocalCloneHandler)
    print(f"Giọng Đọc Việt · Clone cục bộ: http://127.0.0.1:{port}",flush=True)
    server.serve_forever()

if __name__=="__main__":
    main()
