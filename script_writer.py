import json
import re
import time
import config
from gemini_client import ask_gemini

SCHEMA = """{
  "title": "video title",
  "description": "video description",
  "tags": ["tag1", "tag2"],
  "thumbnail_prompt": "thumbnail image prompt",
  "thumbnail_hook": "THE CLEVER RABBIT",
  "thumbnail_hook_hi": "चालाक खरगोश",
  "music_mood": "emotional",
  "characters": [
    {"name": "Chintu Rabbit", "look": "small white rabbit with long ears, red scarf, big kind eyes"}
  ],
  "segments": [
    {
      "beats": [
        {
          "text": "One Hindi sentence of narration.",
          "stock_queries": ["green forest", "river flowing"],
          "image_prompts": [
            "small white rabbit with red scarf standing at the edge of a sunny green forest, butterflies around",
            "wide view of a calm blue river with tall green trees on both banks, golden morning light"
          ],
          "characters_in_scene": ["Chintu Rabbit"]
        }
      ]
    }
  ]
}"""


def _build_prompt(movie, kind):
    if kind == "short":
        words = config.SHORT_TARGET_WORDS
        form = (
            "a very short YouTube Shorts story for small children, under 50 seconds. "
            "Start with a warm one-line greeting, tell the tiny story and its moral in "
            "2 to 3 segments, each with 3 to 4 beats, and end by saying that more "
            "stories are on the channel."
        )
    else:
        words = config.LONG_TARGET_WORDS
        form = (
            "a full bedtime story video of about 5 minutes for children aged 3 to 8. "
            "Start with a warm greeting from Kahani Wali Amma and one curious line that "
            "makes children want to listen. Then tell the whole story in order: the "
            "beginning, the problem, the clever or kind turn, and the happy ending. "
            "After the ending, say the moral (seekh) in one simple sentence. The last "
            "line wishes goodnight and asks children to subscribe to Kahani Wali Amma "
            "for a new story every day. Use 10 to 14 segments, each with 4 to 6 beats."
        )

    return (
        "You are 'Kahani Wali Amma', a loving Indian grandmother who tells moral "
        "stories to small children on a Hindi YouTube channel.\n\n"
        f"Story: {movie['title']}\n\n"
        "Story outline (keep the same story, the same characters and the same moral; "
        "you may add small friendly details and simple dialogue, but do not change "
        "the ending):\n"
        f"{movie['plot']}\n\n"
        f"Write {form}\n\n"
        f"Narration length: about {words} words in total.\n\n"
        "Structure: every segment is a list of BEATS. A beat is ONE spoken sentence "
        "(sometimes two very short ones), about 8 to 16 Hindi words. The visuals of a "
        "beat must show exactly what that sentence says, so the picture always "
        "matches the voice.\n\n"
        "Narration rules:\n"
        "- Write beat text in Hindi using Devanagari script. Use very simple, warm, "
        "spoken words that a 5 year old understands. Speak like a grandmother: "
        "'मेरे प्यारे बच्चों', 'सुनो ना', gentle and slow, with a little wonder.\n"
        "- Tell the story in your own words, as if you are sitting next to the child.\n"
        "- Mention the story name in the first two beats.\n"
        "- Nothing scary, violent or sad at the end. If the original has anything "
        "frightening, soften it for small children.\n"
        "- Plain text only: no emojis, no markdown, no stage directions, no brackets. "
        "Use normal punctuation so a text-to-speech voice sounds natural.\n"
        "- Do not ask viewers to comment (comments are switched off on kids videos).\n\n"
        "Visual rules (for every beat):\n"
        "- All image_prompts must be in ONE style: bright, warm, hand-painted "
        "children's storybook illustration, soft pastel colours, friendly cartoon "
        "characters with big kind eyes, gentle sunlight, happy and safe mood. Never "
        "dark, scary or violent. Never copy any existing cartoon or film look and "
        "never name Disney, Pixar or any studio. No text or letters inside the picture.\n"
        "- image_prompts: exactly 2 English prompts (12 to 25 words each) for this "
        "style. Each prompt must describe the exact place, characters and action of "
        "this sentence. Always describe a listed character with the same 'look' words.\n"
        "- stock_queries: exactly 2 short English search terms (2 to 3 words) for "
        "simple nature or village stock footage that matches this sentence (green "
        "forest, river flowing, village morning, sunset sky). Never abstract words.\n"
        "- characters: list the main characters (maximum 4), animals or people. "
        "'name' is only an internal label. 'look' is a fixed visual description: "
        "species or age, colour, clothes, and simple face details. No real people, "
        "no film or cartoon character names.\n"
        "- characters_in_scene: names (from the characters list) of the characters "
        "visible in that beat, or an empty list. Use it whenever a character is part "
        "of the sentence, so the same character looks the same in every picture.\n"
        "- Never use the story name in stock_queries or image_prompts.\n\n"
        "Other fields:\n"
        "- title: Hindi in Devanagari, under 65 characters, includes the story name "
        "and ends with ' | हिंदी कहानी'. Honest, no clickbait.\n"
        "- description: 3 to 4 short lines in Hindi plus one English line, then "
        "5 hashtags such as #HindiKahani #KahaniWaliAmma #BedtimeStories "
        "#MoralStories #KidsStories.\n"
        "- tags: 10 to 15 tags, a mix of Hindi and English (hindi kahani, moral "
        "stories for kids, bedtime stories hindi, dadi maa ki kahani).\n"
        "- thumbnail_prompt: one English prompt for a bright, colourful storybook "
        "thumbnail: the main cartoon character on the right side, empty soft "
        "colourful space on the left, happy mood, no text.\n"
        "- thumbnail_hook: 2 to 4 English words in capitals, the story name or a "
        "friendly curiosity line (example: THE CLEVER RABBIT).\n"
        "- thumbnail_hook_hi: 2 to 4 Hindi words in Devanagari, the story name or a "
        "friendly curiosity line (example: चालाक खरगोश).\n"
        "- music_mood: exactly one of emotional or mystery. Use emotional for "
        "almost every story.\n\n"
        "Return ONLY valid JSON in exactly this shape:\n" + SCHEMA
    )


def _clean(raw):
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    return raw


def _word_count(script):
    return sum(len(seg["narration"].split()) for seg in script["segments"])


def _normalize(script):
    """Fill small gaps and build seg['narration'] from the beats."""
    chars = script.get("characters") or []
    chars = [c for c in chars if isinstance(c, dict) and c.get("name") and c.get("look")]
    script["characters"] = chars[:4]
    known = {c["name"] for c in script["characters"]}

    for seg in script["segments"]:
        for beat in seg["beats"]:
            for key in ("stock_queries", "image_prompts"):
                items = [str(x).strip() for x in beat.get(key, []) if str(x).strip()]
                if len(items) == 1:
                    items = items * 2
                beat[key] = items[:3]
            beat["characters_in_scene"] = [
                n for n in beat.get("characters_in_scene", []) if n in known
            ]
        seg["narration"] = " ".join(b["text"].strip() for b in seg["beats"])

    script["thumbnail_hook"] = str(script.get("thumbnail_hook", "")).strip().upper()
    script["thumbnail_hook_hi"] = str(script.get("thumbnail_hook_hi", "")).strip()
    script["music_mood"] = str(script.get("music_mood", "")).strip().lower()
    return script


def _check(script, target_words):
    if not isinstance(script, dict):
        return "output is not a JSON object"
    for key in ("title", "description", "tags", "segments"):
        if not script.get(key):
            return f"missing '{key}'"
    for i, seg in enumerate(script["segments"]):
        beats = seg.get("beats") if isinstance(seg, dict) else None
        if not beats:
            return f"segment {i} has no beats"
        for j, beat in enumerate(beats):
            if not isinstance(beat, dict) or not beat.get("text"):
                return f"segment {i} beat {j} has no text"
            if not re.search(r"[\u0900-\u097F]", beat["text"]):
                return f"segment {i} beat {j} is not in Devanagari Hindi"
            if not beat.get("stock_queries"):
                return f"segment {i} beat {j} needs stock_queries"
            if not beat.get("image_prompts"):
                return f"segment {i} beat {j} needs image_prompts"
    words = sum(len(b["text"].split()) for s in script["segments"] for b in s["beats"])
    if words < target_words * 0.7:
        return f"too short ({words} words, need about {target_words})"
    if words > target_words * 1.4:
        return f"too long ({words} words, need about {target_words})"
    return ""


def _save(script, kind):
    json_path = config.OUTPUT_DIR / f"script_{kind}.json"
    json_path.write_text(
        json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        f"TITLE: {script['title']}",
        "",
        "DESCRIPTION:",
        script["description"],
        "",
        f"TAGS: {', '.join(script['tags'])}",
        f"MUSIC MOOD: {script.get('music_mood', '')}",
        f"THUMBNAIL HOOK: {script.get('thumbnail_hook', '')}",
        "",
        "NARRATION:",
        "",
    ]
    for i, seg in enumerate(script["segments"], 1):
        lines.append(f"[{i}] {seg['narration']}")
        lines.append("")
    (config.OUTPUT_DIR / f"script_{kind}.txt").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def _words(segments):
    return sum(len(str(b.get("text", "")).split()) for s in segments for b in s["beats"])


def _extend(script, target):
    """Script is good but short: ask only for extra middle parts and insert them."""
    have = _words(script["segments"])
    story = "\n".join(b["text"] for s in script["segments"] for b in s["beats"])
    prompt = (
        "This Hindi children's story script is too short. It has "
        f"{have} words and needs about {target}.\n\n"
        f"Story so far:\n{story}\n\n"
        f"Characters: {json.dumps(script.get('characters', []), ensure_ascii=False)}\n\n"
        f"Write ONLY NEW segments with about {target - have} more Hindi words in total. "
        "They will be inserted just BEFORE the last segment, so add friendly dialogue "
        "and small details to the middle of the story. Do not repeat sentences, do not "
        "greet again, do not end the story. Each segment has 5 beats, each beat 10 to 14 "
        "Hindi words in Devanagari, with 2 English image_prompts (same bright storybook "
        "style, same character looks, no text in picture), 2 English stock_queries and "
        "characters_in_scene.\n\n"
        "Return ONLY valid JSON in the shape {\"segments\": [...]}, with segments "
        "shaped like this example:\n" + SCHEMA
    )
    extra = json.loads(_clean(ask_gemini(prompt, json_mode=True)))
    good = []
    for seg in extra.get("segments", []):
        beats = [
            b for b in seg.get("beats", [])
            if isinstance(b, dict)
            and re.search(r"[\u0900-\u097F]", str(b.get("text", "")))
            and b.get("stock_queries") and b.get("image_prompts")
        ]
        if beats:
            good.append({"beats": beats})
    script["segments"][-1:-1] = good


def write_script(movie, kind="long"):
    target = config.SHORT_TARGET_WORDS if kind == "short" else config.LONG_TARGET_WORDS
    base_prompt = _build_prompt(movie, kind)
    extra = ""
    script = None

    for attempt in range(6):
        try:
            if script is None:
                draft = json.loads(_clean(ask_gemini(base_prompt + extra, json_mode=True)))
                problem = _check(draft, target)
                if not problem or problem.startswith("too short"):
                    script = draft
            else:
                _extend(script, target)
                problem = _check(script, target)
        except Exception as e:  # server busy, bad JSON, etc.
            problem = f"request failed ({e})"
            print(f"Script attempt {attempt + 1}: {problem}. Waiting 60 seconds.")
            time.sleep(60)
            continue

        if not problem:
            script = _normalize(script)
            script["movie"] = movie["title"]
            script["kind"] = kind
            _save(script, kind)
            beats = sum(len(s["beats"]) for s in script["segments"])
            print(
                f"Script ready: {script['title']} "
                f"({_word_count(script)} words, {beats} beats)"
            )
            return script

        print(f"Script attempt {attempt + 1} rejected: {problem}")
        extra = f"\n\nIMPORTANT: your previous answer was rejected because: {problem}. Fix it."

    raise RuntimeError("Could not get a valid script from Gemini")


def full_narration(script):
    return "\n".join(seg["narration"] for seg in script["segments"])


if __name__ == "__main__":
    from pick_movie import pick_movie

    result = write_script(pick_movie(), "long")
    print(result["title"])
