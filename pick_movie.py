import json
import os
import config
from gemini_client import ask_gemini

STORY_SOURCES = (
    "Panchatantra, Hitopadesha, Jataka tales, Akbar-Birbal, Tenali Rama "
    "and other traditional Indian folk tales"
)


def _used_movies():
    if config.USED_FILE.exists():
        lines = config.USED_FILE.read_text(encoding="utf-8").splitlines()
        return [l.strip() for l in lines if l.strip()]
    return []


def mark_used(title):
    with open(config.USED_FILE, "a", encoding="utf-8") as f:
        f.write(title + "\n")


def _list_movies():
    if not config.MOVIES_FILE.exists():
        return []
    lines = config.MOVIES_FILE.read_text(encoding="utf-8").splitlines()
    return [l.strip() for l in lines if l.strip()]


def _ask_story(used, name=None):
    if name:
        wanted = f'Tell the traditional children\'s story called "{name}". '
    else:
        wanted = (
            "Pick ONE traditional moral story for children aged 3 to 8 from "
            f"{STORY_SOURCES}. It must be a well-known old tale with a clear, "
            "gentle moral and a happy ending. "
        )
    prompt = (
        wanted
        + "Return ONLY JSON like "
        '{"title": "short English story title", '
        '"plot": "complete plain English summary of the story, 300 to 500 words, '
        'with the beginning, the problem, how it is solved, the ending and the moral"}. '
        "If the original has anything scary or violent, soften it for small children. "
        f"Do NOT pick any of these already used stories: {used[-150:]}"
    )
    data = json.loads(ask_gemini(prompt, json_mode=True))
    return data["title"].strip(), data["plot"].strip()


def pick_movie():
    """Name kept as pick_movie so main.py works unchanged; it now picks a story."""
    used = _used_movies()

    forced = os.getenv("FORCE_STORY", "").strip()
    if forced:  # redo one particular story (for example to make its Short)
        title, plot = _ask_story([], forced)
        if len(plot) < 500:
            raise RuntimeError(f"Could not get the story '{forced}'")
        print(f"Picked story (chosen by you): {title}")
        return {"title": title, "plot": plot}

    attempts = []
    if config.AUTO_PICK_MOVIES:
        attempts += [None] * 3
    attempts += _list_movies()

    for name in attempts:
        if name is not None and name in used:
            continue
        try:
            title, plot = _ask_story(used, name)
        except Exception as e:
            print(f"Story request failed ({name or 'auto'}): {e}")
            continue
        if title in used or len(plot) < 500:
            continue
        print(f"Picked story: {title}")
        return {"title": title, "plot": plot}

    raise RuntimeError("No usable story found. Add more story names to movies.txt")


if __name__ == "__main__":
    story = pick_movie()
    print(story["title"])
    print(story["plot"][:500])
