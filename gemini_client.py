import time
import requests
import config

BASE = "https://generativelanguage.googleapis.com/v1beta"
RETRY_CODES = {429, 500, 502, 503, 504}

# Sirf text-out models. Order = priority.
# Free tier: 3.5/3.1 Flash-Lite = 500 requests/day, 3.8 Flash = 20/day.
MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
]

# Do calls ke beech minimum gap (seconds), taaki per-minute limit na lage
MIN_GAP = 4
_last_call = 0.0


def _headers():
    return {
        "x-goog-api-key": config.GEMINI_API_KEY,
        "Content-Type": "application/json",
    }


def _wait_for_gap():
    global _last_call
    gap = time.time() - _last_call
    if gap < MIN_GAP:
        time.sleep(MIN_GAP - gap)
    _last_call = time.time()


def _call_model(model, body, retries):
    """Ek model ko retries ke saath try karta hai.
    Success pe text deta hai, fail pe RuntimeError raise karta hai."""
    url = f"{BASE}/models/{model}:generateContent"
    last_error = None

    for attempt in range(retries):
        try:
            _wait_for_gap()
            r = requests.post(url, headers=_headers(), json=body, timeout=180)

            if r.status_code in RETRY_CODES:
                last_error = f"{r.status_code} Server busy/limit for {model}"
                print(f"[{model}] attempt {attempt + 1}/{retries} failed: {last_error}")
                # Google Retry-After de to wahi wait karo, warna badhta wait
                retry_after = r.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    wait = min(int(retry_after) + 2, 120)
                else:
                    wait = min(20 * (attempt + 1), 90)
                if attempt < retries - 1:
                    time.sleep(wait)
                continue

            if r.status_code in (400, 403, 404):
                # Galat model name / key / request: dobara try karna bekaar hai
                last_error = f"{r.status_code} {r.text[:200]}"
                print(f"[{model}] not retrying: {last_error}")
                break

            r.raise_for_status()
            data = r.json()
            try:
                return data["candidates"][0]["content"]["parts"][0]["text"].strip()
            except (KeyError, IndexError):
                # Kabhi kabhi response khali/blocked aata hai
                last_error = f"empty response: {str(data)[:200]}"
                print(f"[{model}] attempt {attempt + 1}/{retries} failed: {last_error}")
                time.sleep(5)

        except requests.RequestException as e:
            last_error = str(e)
            print(f"[{model}] attempt {attempt + 1}/{retries} failed: {e}")
            if attempt < retries - 1:
                time.sleep(min(10 * (attempt + 1), 60))

    raise RuntimeError(f"{model} failed: {last_error}")


def ask_gemini(prompt, json_mode=False, retries=4):
    body = {"contents": [{"parts": [{"text": prompt}]}]}
    if json_mode:
        body["generationConfig"] = {"responseMimeType": "application/json"}

    errors = []
    for i, model in enumerate(MODELS):
        try:
            if i > 0:
                print(f"Trying backup model: {model}")
            return _call_model(model, body, retries)
        except Exception as e:
            errors.append(str(e))

    raise RuntimeError("Gemini failed on all models: " + " | ".join(errors))
