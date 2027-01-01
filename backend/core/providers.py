"""Calls to the model APIs. Standard library only."""
import json, os, re, time, urllib.request, urllib.error

DEFAULT_MODELS = {"gemini": "gemini-3.8-flash", "anthropic": "claude-sonnet-5-6", "openai": ""}
KEY_ENV = {"gemini": "GEMINI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}


class ProviderError(Exception):
    def __init__(self, message, status=0, quota=False):
        super().__init__(message)
        self.status, self.quota = status, quota   # quota=True: this model is unavailable, another may work


# Tried in this order. Override with GEMINI_MODELS in .env; check your own limits in Google AI Studio.
GEMINI_CHAIN = ("gemini-3.8-flash,gemini-3.6-flash,gemini-helium,gemini-4-hydrogen,"
                "gemini-3.5-flash-lite,gemini-3.1-flash-lite")
_cooling = {}   # model -> time when it may be tried again (resets when the server restarts)


def chain(provider):
    if provider == "gemini":
        names = os.getenv("GEMINI_MODELS") or GEMINI_CHAIN
    else:
        names = os.getenv("MODEL") or DEFAULT_MODELS[provider]
    return [m.strip() for m in names.split(",") if m.strip()]


def model_status(provider):
    return [{"model": m, "available": _cooling.get(m, 0) <= time.time()} for m in chain(provider)]


def _base(provider):
    return {
        "gemini": os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"),
        "anthropic": os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1"),
        "openai": os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
    }[provider].rstrip("/")


def _post(url, headers, body):
    req = urllib.request.Request(url, json.dumps(body).encode(),
                                 {"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=int(os.getenv("MODEL_TIMEOUT", "60"))) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:600]
        raise ProviderError(f"The model API returned HTTP {e.code}: {detail}", e.code, e.code in (404, 429, 500, 503))
    except (urllib.error.URLError, TimeoutError) as e:
        # a slow or unreachable model counts as unavailable, so the next one is tried
        raise ProviderError(f"No answer from the model API: {e}", 504, True)
    except ValueError:
        raise ProviderError("The model API did not return JSON. Check the base URL.")


def complete(settings, prompt, image=None):
    """Try each model in turn. A pinned model (settings['model']) is never swapped silently."""
    provider = settings.get("provider") or "gemini"
    if provider not in KEY_ENV:
        raise ProviderError("Unknown provider")
    names = [settings["model"]] if settings.get("model") else chain(provider)
    if not names:
        raise ProviderError("Set MODEL in the server's .env file.")
    ready = [m for m in names if _cooling.get(m, 0) <= time.time()]
    last, start = None, time.time()
    for name in ready:
        if last and time.time() - start > 100:      # do not walk the whole list while the user waits
            break
        began = time.time()
        try:
            print(f"model {name}: request sent", flush=True)
            text = _call({**settings, "model": name}, prompt, image)
            print(f"model {name}: answered in {time.time() - began:.1f}s", flush=True)
            settings.setdefault("used", []).append(name)
            return text
        except ProviderError as e:
            print(f"model {name}: failed after {time.time() - began:.1f}s (status {e.status})", flush=True)
            if not e.quota:
                raise
            daily = re.search(r"per ?day|PerDay|daily", str(e), re.I)
            _cooling[name] = time.time() + (3600 if daily or e.status == 404 else 60)
            last = e
    raise ProviderError("No model is available right now (quota used up or model not found). "
                        "Wait a minute, or try after the daily reset." + (f" Last error: {last}" if last else ""), 429, True)


def _call(settings, prompt, image=None):
    """settings: provider, model, api_key, base_url. image: (mime, base64) or None."""
    p = settings.get("provider") or "gemini"
    if p not in KEY_ENV:
        raise ProviderError("Unknown provider")
    model = (settings.get("model") or DEFAULT_MODELS[p]).strip()
    if not model:
        raise ProviderError("Enter a model name in Settings.")
    custom = (settings.get("base_url") or "").strip().rstrip("/") if p == "openai" else ""
    key = (settings.get("api_key") or "").strip()
    if not key and not custom:          # a saved key is never sent to an address typed in the browser
        key = os.getenv(KEY_ENV[p], "")
    base = custom or _base(p)
    local = re.match(r"https?://(localhost|127\.0\.0\.1)(:|/|$)", base)
    if not key and not local:
        raise ProviderError("No API key. Add one in Settings or in the .env file.")

    try:
        if p == "gemini":
            parts = [{"inline_data": {"mime_type": image[0], "data": image[1]}}] if image else []
            parts.append({"text": prompt})
            d = _post(f"{base}/models/{model}:generateContent", {"x-goog-api-key": key},
                      {"contents": [{"parts": parts}]})
            return "".join(x.get("text", "") for x in d["candidates"][0]["content"]["parts"]
                           if not x.get("thought"))
        if p == "anthropic":
            content = [{"type": "image", "source": {"type": "base64", "media_type": image[0],
                                                    "data": image[1]}}] if image else []
            content.append({"type": "text", "text": prompt})
            d = _post(f"{base}/messages", {"x-api-key": key, "anthropic-version": "2023-06-01"},
                      {"model": model, "max_tokens": 8000,
                       "messages": [{"role": "user", "content": content}]})
            return "".join(b.get("text", "") for b in d["content"] if b.get("type") == "text")
        content = prompt
        if image:
            content = [{"type": "text", "text": prompt},
                       {"type": "image_url", "image_url": {"url": f"data:{image[0]};base64,{image[1]}"}}]
        d = _post(f"{base}/chat/completions", {"Authorization": f"Bearer {key}"} if key else {},
                  {"model": model, "messages": [{"role": "user", "content": content}]})
        return d["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ProviderError("The model returned an empty or unexpected response (it may have been blocked).")


def parse_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ProviderError("The model did not return JSON. Try again or use a stronger model.")
    try:
        return json.loads(m.group(0))
    except ValueError:
        raise ProviderError("The model returned broken JSON. Try again.")
