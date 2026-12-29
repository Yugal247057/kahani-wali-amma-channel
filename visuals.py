import base64
import hashlib
import io
import math
import os
import random
import re
import time
import urllib.parse

import requests
from PIL import Image, ImageDraw, ImageOps, ImageStat

import config
import coverr
import gemini_image

STYLE = (
    ", bright warm hand-painted children's storybook illustration, soft pastel "
    "colours, friendly cartoon style, gentle sunlight, highly detailed, "
    "sharp focus, crisp outlines, clear well drawn face, two matching eyes, "
    "no text, no watermark"
)

FALLBACK_QUERIES = ["cartoon forest", "cartoon nature", "cartoon animals", "cartoon sky"]

_used_video_ids = set()
_used_photo_ids = set()
_search_cache = {}


def _download(url, path):
    with requests.get(url, stream=True, timeout=180) as r:
        r.raise_for_status()
        with open(path, "wb") as f:
            for chunk in r.iter_content(1024 * 256):
                f.write(chunk)


def _pick_url(videos):
    """Smallest version that is still as sharp as our video, else the biggest."""
    target = min(config.SIZE_LONG)
    found = [v for v in videos.values() if v.get("url")]
    if not found:
        return None
    found.sort(key=lambda v: v.get("height") or 0)
    for v in found:
        if (v.get("height") or 0) >= target:
            return v["url"]
    return found[-1]["url"]


# story animals that get a moving 3D cartoon clip
ANIMALS = (
    "rabbit", "lion", "monkey", "elephant", "fox", "tiger", "bear", "bird",
    "parrot", "crow", "dog", "cat", "mouse", "turtle", "frog", "deer",
    "fish", "crocodile", "snake", "horse", "cow", "owl", "duck", "squirrel",
)


def _animal_in(text):
    for name in ANIMALS:
        if re.search(rf"\b{name}s?\b", text.lower()):
            return name
    return None


def _clear_prompt(prompt):
    """Drop words that ask the image model to hide or blur faces."""
    return re.sub(
        r"(?i)\b(faceless|blurred|blurry|silhouettes?( of)?|seen from behind|"
        r"from behind|back view|bokeh)\b", "", prompt
    )


def _seed_for(name):
    return int(hashlib.md5(name.encode("utf-8")).hexdigest()[:6], 16) % 1_000_000 + 1


# ------------------------------------------------------------ video sources
def get_pixabay_clip(query, need_seconds, out_path, animation=True):
    """Pixabay clips. animation=True gives only cartoon clips."""
    if not config.PIXABAY_API_KEY:
        return None
    try:
        cache_key = ("pixabay", query, animation)
        if cache_key not in _search_cache:
            params = {
                "key": config.PIXABAY_API_KEY,
                "q": query[:100],
                "per_page": 30,
                "safesearch": "true",
            }
            if animation:
                params["video_type"] = "animation"
            r = requests.get("https://pixabay.com/api/videos/", params=params, timeout=60)
            r.raise_for_status()
            _search_cache[cache_key] = r.json().get("hits", [])
        hits = list(_search_cache[cache_key][:15])
        random.shuffle(hits)
        for hit in hits:
            vid = "pixabay" + str(hit["id"])
            if vid in _used_video_ids:
                continue
            if hit.get("duration", 0) < min(need_seconds, 3):
                continue  # short clips are looped
            url = _pick_url(hit["videos"])
            if not url:
                continue
            _download(url, out_path)
            _used_video_ids.add(vid)
            return out_path
    except Exception as e:
        print(f"Pixabay clip failed for '{query}': {e}")
    return None


def get_pexels_clip(query, need_seconds, out_path, vertical=False):
    key = os.getenv("PEXELS_API_KEY", "")
    if not key:
        return None
    try:
        cache_key = ("pexels", query, vertical)
        if cache_key not in _search_cache:
            r = requests.get(
                "https://api.pexels.com/videos/search",
                headers={"Authorization": key},
                params={
                    "query": query[:100],
                    "per_page": 15,
                    "orientation": "portrait" if vertical else "landscape",
                },
                timeout=60,
            )
            r.raise_for_status()
            _search_cache[cache_key] = r.json().get("videos", [])
        hits = list(_search_cache[cache_key])
        random.shuffle(hits)
        for hit in hits:
            vid = "pexels" + str(hit["id"])
            if vid in _used_video_ids or hit.get("duration", 0) < need_seconds:
                continue
            files = [f for f in hit.get("video_files", []) if f.get("link")]
            files.sort(key=lambda f: abs((f.get("width") or 0) - 1280))
            if not files:
                continue
            _download(files[0]["link"], out_path)
            _used_video_ids.add(vid)
            return out_path
    except Exception as e:
        print(f"Pexels clip failed for '{query}': {e}")
    return None


def get_clip_anywhere(query, need_seconds, out_path, vertical=False):
    """Cartoon clips first, then Coverr, then Pexels, then plain Pixabay."""
    sources = [
        lambda: get_pixabay_clip(query, need_seconds, out_path, animation=True),
        lambda: coverr.search_video(query, need_seconds, out_path, vertical),
        lambda: get_pexels_clip(query, need_seconds, out_path, vertical),
        lambda: get_pixabay_clip(query, need_seconds, out_path, animation=False),
    ]
    for source in sources:
        try:
            if source():
                return out_path
        except Exception as e:
            print(f"Clip source failed for '{query}': {e}")
    return None


def get_animal_clip(animal, out_path):
    """Cartoon clip whose Pixabay tags name the animal, else nothing."""
    if not config.PIXABAY_API_KEY:
        return None
    try:
        key = ("animal", animal)
        if key not in _search_cache:
            r = requests.get(
                "https://pixabay.com/api/videos/",
                params={
                    "key": config.PIXABAY_API_KEY.strip(),
                    "q": animal,
                    "video_type": "animation",
                    "per_page": 50,
                    "safesearch": "true",
                },
                timeout=60,
            )
            r.raise_for_status()
            _search_cache[key] = r.json().get("hits", [])
        for hit in _search_cache[key]:
            vid = "pixabay" + str(hit["id"])
            tags = [t.strip().lower() for t in hit.get("tags", "").split(",")]
            url = _pick_url(hit["videos"])
            if vid in _used_video_ids or not url:
                continue
            if animal not in tags or not {"cartoon", "3d", "animation"} & set(tags):
                continue
            _download(url, out_path)
            _used_video_ids.add(vid)
            return out_path
    except Exception as e:
        print(f"Animal clip failed for '{animal}': {e}")
    return None


def get_stock_photo(query, size, out_path):
    """Backup when the AI image server fails: a drawing from Pixabay."""
    if not config.PIXABAY_API_KEY:
        return None
    try:
        r = requests.get(
            "https://pixabay.com/api/",
            params={
                "key": config.PIXABAY_API_KEY,
                "q": query[:100],
                "image_type": "illustration",
                "orientation": "vertical" if size[1] > size[0] else "horizontal",
                "per_page": 20,
                "safesearch": "true",
            },
            timeout=60,
        )
        r.raise_for_status()
        hits = r.json().get("hits", [])[:12]
        random.shuffle(hits)
        for hit in hits:
            if hit["id"] in _used_photo_ids:
                continue
            url = hit.get("largeImageURL") or hit.get("webformatURL")
            if not url:
                continue
            _download(url, out_path)
            Image.open(out_path).convert("RGB").save(out_path, quality=92)
            _used_photo_ids.add(hit["id"])
            return out_path
    except Exception as e:
        print(f"Stock drawing failed for '{query}': {e}")
    return None


# ---------------------------------------------------------------- AI images
AI_MIN_GAP = 15
_ai_state = {"last_call": 0.0, "fails": 0, "disabled": False, "made": 0}


def _ai_request(prompt, size, seed):
    full = urllib.parse.quote(
        "flat 2D cartoon drawing for small children: " + prompt + STYLE
    )
    key = os.getenv("POLLINATIONS_API_KEY", "")
    if key:
        url = (
            f"https://gen.pollinations.ai/image/{full}"
            f"?model=flux&width={size[0]}&height={size[1]}&seed={seed}&nologo=true"
        )
        return url, {"Authorization": f"Bearer {key}"}, True
    url = (
        f"https://image.pollinations.ai/prompt/{full}"
        f"?width={size[0]}&height={size[1]}&nologo=true&seed={seed}"
    )
    return url, {}, False


def _cf_keys():
    return (
        os.getenv("CF_ACCOUNT_ID", "").strip(),
        os.getenv("CF_API_TOKEN", "").strip(),
    )


def _cf_image(prompt, size, out_path, seed, tries):
    """Cloudflare FLUX: makes a square picture, cut here to the video shape."""
    account, token = _cf_keys()
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{account}"
        "/ai/run/@cf/black-forest-labs/flux-1-schnell"
    )
    text = (
        "2D cartoon for small children, bold clean outlines, flat bright colours, "
        "sharp focus, clear face with two matching eyes, subject in the centre "
        "with space around it, no text. " + prompt
    )[:2000]
    for attempt in range(tries):
        try:
            r = requests.post(
                url,
                headers={"Authorization": f"Bearer {token}"},
                json={"prompt": text, "steps": 6, "seed": seed},
                timeout=120,
            )
            if r.status_code == 200:
                data = base64.b64decode(r.json()["result"]["image"])
                img = Image.open(io.BytesIO(data)).convert("RGB")
                ImageOps.fit(img, size, Image.LANCZOS).save(out_path, quality=94)
                return out_path
            print(f"Cloudflare image attempt {attempt + 1}: {r.status_code} {r.text[:200]}")
        except Exception as e:
            print(f"Cloudflare image attempt {attempt + 1} failed: {e}")
        seed = random.randint(1, 1_000_000)
        time.sleep(5)
    return None


def get_ai_image(prompt, size, out_path, seed=None, tries=5):
    if _ai_state["disabled"]:
        return None
    if _ai_state["made"] >= max(getattr(config, "MAX_AI_IMAGES", 0), 120):
        return None
    seed = seed or random.randint(1, 1_000_000)
    if all(_cf_keys()):
        if _cf_image(prompt, size, out_path, seed, tries):
            _ai_state["made"] += 1
            return out_path
        return None

    for attempt in range(tries):
        url, headers, has_key = _ai_request(prompt, size, seed)
        if not has_key:
            wait = AI_MIN_GAP - (time.time() - _ai_state["last_call"])
            if wait > 0:
                time.sleep(wait)
        _ai_state["last_call"] = time.time()
        try:
            r = requests.get(url, headers=headers, timeout=120)
            ctype = r.headers.get("content-type", "")
            if r.status_code == 200 and ctype.startswith("image"):
                out_path.write_bytes(r.content)
                Image.open(out_path).verify()
                if not has_key:  # cut off the watermark strip
                    img = Image.open(out_path).convert("RGB")
                    w, h = img.size
                    img.crop((0, 0, w, int(h * 0.93))).save(out_path, quality=94)
                _ai_state["made"] += 1
                _ai_state["fails"] = 0
                return out_path
            print(f"AI image attempt {attempt + 1}: status {r.status_code}")
            if r.status_code in (402, 429, 503):
                try:
                    delay = float(r.headers.get("Retry-After", 20))
                except ValueError:
                    delay = 20
                delay = min(delay, 60)
                time.sleep(delay + 1)
        except Exception as e:
            print(f"AI image attempt {attempt + 1} failed: {e}")
        seed = random.randint(1, 1_000_000)

    time.sleep(30)
    return None


def make_placeholder(size, out_path):
    img = Image.new("RGB", size)
    draw = ImageDraw.Draw(img)
    for y in range(size[1]):
        warm = int(40 * y / size[1])
        draw.line([(0, y), (size[0], y)], fill=(255, 236 - warm, 190 - warm))
    img.save(out_path)
    return out_path


# ---------------------------------------------------------------- thumbnail
def _score_image(path):
    """Prefer bright, colourful images with good contrast."""
    img = Image.open(path).convert("L").resize((160, 90))
    stat = ImageStat.Stat(img)
    return stat.stddev[0] - abs(stat.mean[0] - 130) * 0.6


def make_thumbnail_background(script, out_path=None):
    out_path = out_path or (config.ASSETS_DIR / "thumbnail_bg.jpg")
    base = script.get("thumbnail_prompt", "cute cartoon storybook scene with a friendly animal")
    prompt = (
        base
        + ", bright colourful children's storybook cover illustration, warm golden "
        "light, one friendly main character on the right third, empty soft "
        "colourful space on the left, vibrant, ultra detailed, no text"
    )
    best, best_score = None, -1e9
    for i in range(3):
        cand = config.ASSETS_DIR / f"thumbnail_cand_{i}.jpg"
        if get_ai_image(prompt, (1280, 720), cand, tries=3):
            score = _score_image(cand)
            print(f"Thumbnail candidate {i + 1} score: {score:.1f}")
            if score > best_score:
                best, best_score = cand, score
    if best is None:
        return make_placeholder((1280, 720), out_path)
    Image.open(best).convert("RGB").save(out_path, quality=92)
    return out_path


# ------------------------------------------------------------- main builder
def _beats_of(seg):
    if seg.get("beats"):
        return seg["beats"]
    return [
        {
            "text": seg["narration"],
            "stock_queries": seg.get("stock_queries") or ["cartoon forest"],
            "image_prompts": seg.get("image_prompts")
            or ["friendly cartoon animals in a sunny green forest"],
            "characters_in_scene": [],
        }
    ]


def _face_scene(prompt, names, looks, size, img_path):
    if not gemini_image.available():
        return None
    refs = []
    for n in names[:2]:
        p = gemini_image.portrait(n, looks[n], img_path.parent)
        if p:
            refs.append(p)
    if len(refs) < len(names[:2]) or not refs:
        return None
    text = (
        "Keep the exact same fictional character(s) as in the reference image(s): "
        "same face, colours, age and clothes. Create this children's storybook "
        f"illustration: {prompt}. Medium shot, bright warm colours, soft pastel, "
        "friendly cartoon style, no text, no watermark."
    )
    return gemini_image.generate(text, img_path, size, refs)


def build_visuals(script, voice_data, kind="long"):
    size = config.SIZE_SHORT if kind == "short" else config.SIZE_LONG
    folder = config.ASSETS_DIR / f"visuals_{kind}"
    folder.mkdir(parents=True, exist_ok=True)
    vertical = size[1] > size[0]

    looks = {
        c["name"]: c["look"]
        for c in script.get("characters", [])
        if c.get("name") and c.get("look")
    }

    scenes = []
    counter = 0
    last_good = None
    sources = []

    for seg, vd in zip(script["segments"], voice_data):
        beats = _beats_of(seg)
        weights = [max(1, len(b["text"])) for b in beats]
        total_w = sum(weights)
        t = vd["start"]

        for beat, w in zip(beats, weights):
            beat_dur = vd["duration"] * w / total_w
            count = max(1, round(beat_dur / 4.5))
            each = beat_dur / count
            stock_queries = beat.get("stock_queries") or ["cartoon forest"]
            image_prompts = beat.get("image_prompts") or [beat["text"]]
            names = [n for n in beat.get("characters_in_scene", []) if n in looks]

            for k in range(count):
                path, media_type, source = None, None, ""

                # 2) otherwise: a picture drawn for this scene
                if path is None:
                    img_path = folder / f"scene_{counter:03d}.jpg"
                    prompt = _clear_prompt(image_prompts[k % len(image_prompts)])
                    seed = None

                    if names:
                        if not all(_cf_keys()) and _face_scene(prompt, names, looks, size, img_path):
                            path, media_type, source = img_path, "image", "gemini face"
                        else:
                            prompt += ", " + "; ".join(looks[n] for n in names)
                            seed = _seed_for(names[0]) + k  # new picture each time

                    if path is None and get_ai_image(prompt, size, img_path, seed=seed):
                        path, media_type, source = img_path, "image", "ai image"

                if path is None and last_good:
                    media_type, path = last_good
                    source = "reused"
                if path is None:
                    img_path = folder / f"scene_{counter:03d}.jpg"
                    path = make_placeholder(size, img_path)
                    media_type, source = "image", "placeholder"
                else:
                    last_good = (media_type, path)

                scenes.append(
                    {"type": media_type, "path": str(path), "start": t, "duration": each}
                )
                t += each
                sources.append(source)
                counter += 1
                print(f"Scene {counter}: {media_type} ({source})")

    bad = sum(1 for n in sources if n in ("reused", "placeholder"))
    if bad > len(scenes) * 0.2:
        raise RuntimeError(
            f"{bad} of {len(scenes)} scenes have no new picture: video not made"
        )

    clips = sum(1 for sc in scenes if sc["type"] == "video")
    print(f"Visuals done: {clips} video clips out of {len(scenes)} scenes")
    return scenes
