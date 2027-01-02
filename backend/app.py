"""Local:  python app.py  then open http://127.0.0.1:8000     Hosted: see ../README.md"""
import hmac, json, mimetypes, os, pathlib, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent
FRONT = ROOT.parent / "frontend"


def load_env():
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text("utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                if v.strip():
                    os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


load_env()
from core import pipeline, providers, metrics  # noqa: E402

HOSTED = bool(os.getenv("RENDER") or os.getenv("HOSTED"))
PORT = int(os.getenv("PORT") or "8000")
PAGES = {"/": "index.html", **{f"/{n}": n for n in ("index.html", "batch.html", "methods.html", "common.js", "app.js",
                                                     "batch.js", "style.css", "config.js", "sample.png")}}
MAX_BODY = 15 * 1024 * 1024


def allowed_origins():
    return {o.strip().rstrip("/") for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()}


def server_settings(model=""):
    """The server alone decides provider and key. The browser may only pick a model from the list."""
    provider = os.getenv("PROVIDER") or "gemini"
    if provider not in providers.KEY_ENV:
        raise providers.ProviderError("PROVIDER in .env must be gemini, anthropic or openai.")
    if model and model not in providers.chain(provider):
        raise providers.ProviderError("That model is not in the server's list.")
    return {"provider": provider, "model": model}


def handle_api(path, body):
    settings = server_settings(str(body.get("model") or ""))
    if path == "/api/transcribe":
        mime, b64 = body.get("mime", ""), body.get("image", "")
        if mime not in ("image/jpeg", "image/png", "image/webp") or not b64:
            raise providers.ProviderError("Upload a JPG, PNG or WEBP image.")
        out = pipeline.transcribe(settings, mime, b64, bool(body.get("double_read")))
        return {**out, "models": sorted(set(settings["used"]))}
    if path == "/api/analyze":
        text = str(body.get("text", "")).strip()
        if not text or "NOT_A_PRESCRIPTION" in text:
            raise providers.ProviderError("There is no prescription text to analyse.")
        start = time.time()
        out = pipeline.analyze(settings, text, body.get("mode", "domain"), body.get("language", "English"))
        return {**out, "seconds": round(time.time() - start, 2), "models": sorted(set(settings["used"]))}
    if path == "/api/ask":
        return {"answer": pipeline.ask(settings, body.get("text", ""), body.get("question", ""), body.get("language", "English"))}
    if path == "/api/demo":
        demo = json.loads((ROOT / "sample" / "demo.json").read_text("utf-8"))
        return {"text": demo["transcript"], "result": pipeline.build(demo["model_output"], demo["transcript"], "domain")}
    if path == "/api/pool":
        return {"medicines": metrics.pool(body.get("results") or [])}
    if path == "/api/evaluate":
        return evaluate(body.get("cases") or [])
    raise KeyError(path)


def evaluate(cases):
    groups, errors, wrong = {}, [], []
    for c in cases:
        gold = c.get("gold") or {}
        for mode, res in (c.get("results") or {}).items():
            score = metrics.score_case(res, gold)
            wrong += [[str(c.get("label", "")), mode, *d] for d in metrics.differences(res, gold)]
            for group in ("All", f"Set: {c.get('set', 'mine')}", f"Type: {c.get('type', 'printed')}", f"Model: {c.get('model', '?')}"):
                groups.setdefault(group, {}).setdefault(mode, []).append(score)
        if c.get("raw") and c.get("corrected"):
            errors.append(metrics.cer(c["raw"][:5000], c["corrected"][:5000]))
    return {"groups": {g: {m: metrics.summarise(s) for m, s in v.items()} for g, v in groups.items()},
            "cer": sum(errors) / len(errors) if errors else None, "cer_cases": len(errors),
            "unchanged": sum(1 for e in errors if e == 0), "differences": wrong}


class Handler(BaseHTTPRequestHandler):
    def send(self, code, data, ctype="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(code)
        origin = (self.headers.get("Origin") or "").rstrip("/")
        if origin in allowed_origins():
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Access-Code")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Vary", "Origin")
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def trusted(self):
        """Local: only this computer. Hosted: only your frontend's address."""
        origin = (self.headers.get("Origin") or "").rstrip("/")
        if HOSTED:
            return not origin or origin in allowed_origins()
        ok = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
        return self.headers.get("Host") in ok and (not origin or origin.split("//")[-1] in ok or origin in allowed_origins())

    def authorised(self):
        code = os.getenv("APP_ACCESS_CODE", "")
        if not code:
            return not HOSTED          # a hosted server without a code refuses everything
        return hmac.compare_digest(self.headers.get("X-Access-Code", "").encode(), code.encode())

    def do_OPTIONS(self):
        self.send(200 if self.trusted() else 403, {})

    def do_GET(self):
        if not self.trusted():
            return self.send(403, {"error": "Origin not allowed"})
        path = self.path.split("?")[0]
        if path == "/health":
            return self.send(200, {"ok": True})
        if path == "/api/config":
            provider = os.getenv("PROVIDER") or "gemini"
            return self.send(200, {"key_set": bool(os.getenv(providers.KEY_ENV.get(provider, ""), "")),
                                   "needs_code": bool(os.getenv("APP_ACCESS_CODE")) or HOSTED,
                                   "models": providers.model_status(provider) if provider in providers.KEY_ENV else [],
                                   "modes": pipeline.MODES, "prompts": {"transcribe": pipeline.OCR_PROMPT, **pipeline.PROMPTS}})
        rel = PAGES.get(path)
        if HOSTED or not rel or not (FRONT / rel).exists():
            return self.send(404, {"error": "Not found"})
        self.send(200, (FRONT / rel).read_bytes(), mimetypes.guess_type(rel)[0] or "text/plain")

    def do_POST(self):
        if not self.trusted() or self.headers.get_content_type() != "application/json":
            return self.send(403, {"error": "Origin not allowed. Check ALLOWED_ORIGINS on the server."})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 <= size <= MAX_BODY:
                return self.send(413, {"error": "File too large (max about 10 MB)."})
            raw = self.rfile.read(size)
            if not self.authorised():
                time.sleep(1)          # slows down guessing
                return self.send(401, {"error": "Wrong or missing access code."})
            self.send(200, handle_api(self.path, json.loads(raw or b"{}")))
        except providers.ProviderError as e:
            self.send(429 if e.quota else 400, {"error": str(e), "quota": e.quota})
        except KeyError:
            self.send(404, {"error": "Not found"})
        except Exception as e:  # keep the server alive, show the reason
            self.send(500, {"error": f"{type(e).__name__}: {e}"})

    def log_message(self, *args):   # never log request bodies or keys
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0" if HOSTED else "127.0.0.1", PORT), Handler)
    print(f"Server ready on port {PORT}" + ("" if HOSTED else f". Open http://127.0.0.1:{PORT}"), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
