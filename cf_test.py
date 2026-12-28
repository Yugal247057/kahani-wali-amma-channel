import base64
import json
import os
import urllib.error
import urllib.request

ACCOUNT = os.environ["CF_ACCOUNT_ID"].strip()
TOKEN = os.environ["CF_API_TOKEN"].strip()
URL = (
    f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}"
    "/ai/run/@cf/black-forest-labs/flux-1-schnell"
)
STYLE = (
    "2D cartoon for small children, bold clean outlines, flat bright colours, "
    "sharp focus, clear face with two matching eyes, subject in the centre. "
)
SCENES = [
    "A kind Indian grandmother in a green saree telling a story to two children",
    "A cute brown baby monkey with big eyes sitting on a tree branch in a forest",
    "An old Indian carpenter with a white beard sawing a big wooden log",
    "A group of five monkeys playing near a wooden log in a sunny forest",
    "A scared baby monkey pulling a wooden wedge out of a split log",
]

os.makedirs("test_images", exist_ok=True)
made = 0
for i, scene in enumerate(SCENES, 1):
    body = json.dumps({"prompt": STYLE + scene, "steps": 8}).encode()
    req = urllib.request.Request(
        URL, data=body,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            image = json.load(r)["result"]["image"]
        with open(f"test_images/photo_{i}.jpg", "wb") as f:
            f.write(base64.b64decode(image))
        made += 1
        print(f"Photo {i}: OK")
    except urllib.error.HTTPError as e:
        print(f"Photo {i}: failed {e.code} {e.read().decode()[:300]}")
    except Exception as e:
        print(f"Photo {i}: failed {e}")

print(f"{made} of {len(SCENES)} photos made")
if made == 0:
    raise SystemExit(1)
