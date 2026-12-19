import os
from pathlib import Path

# ---------- Folders ----------
BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
ASSETS_DIR = OUTPUT_DIR / "assets"
MUSIC_DIR = BASE_DIR / "music"
MOVIES_FILE = BASE_DIR / "movies.txt"
USED_FILE = BASE_DIR / "used_movies.txt"

for folder in (OUTPUT_DIR, ASSETS_DIR, MUSIC_DIR):
    folder.mkdir(parents=True, exist_ok=True)

# ---------- Channel ----------
CHANNEL_NAME = "Kahani Wali Amma"

# ---------- What to make ----------
MAKE_LONG = True        # daily long video
MAKE_SHORT = False     # short ON/OFF switch (test the long story first, then set True)

LONG_TARGET_WORDS = 700   # about 5 minutes of slow bedtime-story speech
SHORT_TARGET_WORDS = 110  # about 45 seconds

# ---------- Voice ----------
VOICES = {
    "male": "hi-IN-MadhurNeural",
    "female": "hi-IN-SwaraNeural",
}
VOICE_CHOICE = os.getenv("VOICE_CHOICE", "female")   # "male" or "female"
VOICE_RATE = "-5%"      # slow and gentle

# ---------- Visuals ----------
SCENE_SECONDS = 4.0     # calm pace: a new picture about every 4 seconds
STOCK_CLIP_RATIO = 0.2  # mostly storybook AI images, a few stock clips
MAX_AI_IMAGES = 90      # max free AI images per run
SIZE_LONG = (1280, 720)
SIZE_SHORT = (720, 1280)
FPS = 24

# ---------- Music ----------
MUSIC_VOLUME = 0.12     # low, so voice stays clear

# ---------- Automation ----------
REQUIRE_OK = False         # True = you approve the script; False = full auto
AUTO_PICK_MOVIES = True    # True = Gemini picks the movie itself

# ---------- Scheduled publishing ----------
SCHEDULE_PUBLISH = True    # True = upload private, YouTube publishes at the times below
# (hour, minute) in India time, 24-hour clock
PUBLISH_LONG_WEEKDAY = (19, 0)    # Mon-Fri 7:00 PM (bedtime)
PUBLISH_LONG_WEEKEND = (19, 0)    # Sat-Sun 7:00 PM (bedtime)
PUBLISH_SHORT = (19, 30)          # every day 7:30 PM

# ---------- Gemini ----------
GEMINI_MODEL = "gemini-3.8-flash"   # if a model-name error comes, change it here

# ---------- Secrets (come from GitHub Secrets) ----------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "")
YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET", "")
YOUTUBE_REFRESH_TOKEN = os.getenv("YOUTUBE_REFRESH_TOKEN", "")
