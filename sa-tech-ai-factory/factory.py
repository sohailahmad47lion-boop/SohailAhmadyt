import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont
import google.generativeai as genai

ROOT = Path(__file__).parent
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)
API_KEY = os.environ.get("GEMINI_API_KEY")

if not API_KEY:
    raise SystemExit("Missing GEMINI_API_KEY environment secret.")

genai.configure(api_key=API_KEY)
MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

PROMPT = """
You are the research writer for SA Tech, a Pakistan-focused Urdu technology
awareness channel. Create exactly TWO distinct short-video concepts for today.
Topics should be useful to Pakistani mobile users: telecom/SIM, WhatsApp,
privacy, scams, Android/iPhone, digital safety, consumer tech.
Write in natural Roman Urdu (Urdu in English letters), clear and energetic,
not exaggerated. Each spoken script should be 85-115 words, suitable for
roughly 40-55 seconds. No fake urgency, no guaranteed earning claims, no
unverified allegations about a named company/person.
For every factual claim, provide 2-4 credible source URLs (official help
centres, regulators, vendor documentation, reputable reporting). If a claim
cannot be sourced confidently, choose another topic.
Return ONLY valid JSON:
{
  "videos": [
    {
      "title": "short Roman Urdu title",
      "hook": "opening hook",
      "script": "complete Roman Urdu voiceover",
      "caption": "short post caption",
      "hashtags": ["#..."],
      "sources": ["https://..."]
    },
    { ... second distinct video ... }
  ]
}
"""

def ask_gemini():
    model = genai.GenerativeModel(MODEL_NAME)
    response = model.generate_content(
        PROMPT,
        generation_config={"temperature": 0.45, "response_mime_type": "application/json"}
    )
    raw = response.text.strip()
    raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw)
    data = json.loads(raw)
    videos = data.get("videos", [])
    if len(videos) != 2:
        raise ValueError("Gemini did not return exactly two videos.")
    for item in videos:
        for key in ("title", "script", "caption", "sources"):
            if not item.get(key):
                raise ValueError(f"Generated video missing {key}")
        if len(item["script"].split()) < 55:
            raise ValueError("Generated script is too short; refusing low-quality output.")
    return videos

def font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()

def make_video(item, index):
    slug = re.sub(r"[^a-z0-9]+", "-", item["title"].lower()).strip("-")[:42] or f"video-{index}"
    audio = OUT / f"{index}-{slug}.mp3"
    image = OUT / f"{index}-{slug}.png"
    srt = OUT / f"{index}-{slug}.srt"
    mp4 = OUT / f"{index}-{slug}.mp4"

    # Urdu voice, using a free Google Translate TTS client (internet required).
    gTTS(text=item["script"], lang="ur", slow=False).save(str(audio))

    W, H = 1080, 1920
    canvas = Image.new("RGB", (W, H), (11, 19, 43))
    draw = ImageDraw.Draw(canvas)
    # Brand accent and simple editorial layout; no stock/copyright footage.
    draw.rounded_rectangle((64, 110, 1016, 1810), radius=42, outline=(255, 212, 0), width=5)
    draw.text((100, 150), "SA TECH", font=font(54, True), fill=(255, 212, 0))
    draw.text((100, 245), "TECH KA REAL SACH", font=font(29, True), fill=(255, 255, 255))
    draw.line((100, 330, 980, 330), fill=(255, 212, 0), width=4)

    title_lines = textwrap.wrap(item["title"], width=23)
    y = 460
    for line in title_lines[:4]:
        draw.text((100, y), line, font=font(70, True), fill=(255, 255, 255), stroke_width=1)
        y += 100

    draw.rounded_rectangle((100, 950, 980, 1320), radius=30, fill=(20, 33, 67))
    hook_lines = textwrap.wrap(item.get("hook", ""), width=28)
    hy = 1020
    for line in hook_lines[:4]:
        draw.text((145, hy), line, font=font(43, True), fill=(255, 212, 0))
        hy += 65

    draw.text((100, 1650), "Pakistan Urdu Tech Awareness", font=font(30), fill=(220, 225, 238))
    draw.text((100, 1710), "Follow: @sohailahmadyt", font=font(30, True), fill=(255, 255, 255))
    canvas.save(image)

    # Sentence-level subtitle timing estimated from word count and audio duration.
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(audio)
    ], text=True).strip()
    duration = float(probe)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?۔])\s+", item["script"]) if s.strip()]
    if not sentences:
        sentences = [item["script"]]
    weights = [max(1, len(s.split())) for s in sentences]
    total = sum(weights)
    cursor = 0.0
    def stamp(seconds):
        ms = int(seconds * 1000)
        h, rem = divmod(ms, 3600000)
        m, rem = divmod(rem, 60000)
        sec, milli = divmod(rem, 1000)
        return f"{h:02}:{m:02}:{sec:02},{milli:03}"
    entries = []
    for n, (sentence, weight) in enumerate(zip(sentences, weights), 1):
        start = cursor
        cursor += duration * weight / total
        entries.append(f"{n}\n{stamp(start)} --> {stamp(cursor)}\n{sentence}\n")
    srt.write_text("\n".join(entries), encoding="utf-8")

    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(image), "-i", str(audio),
        "-vf", f"subtitles={srt}:force_style='FontName=DejaVu Sans,FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=210'",
        "-c:v", "libx264", "-tune", "stillimage", "-c:a", "aac",
        "-b:a", "128k", "-pix_fmt", "yuv420p", "-shortest",
        "-movflags", "+faststart", str(mp4)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)

    metadata = {
        "title": item["title"],
        "caption": item["caption"],
        "hashtags": item.get("hashtags", []),
        "sources": item["sources"],
        "review_required": True,
        "video_file": mp4.name
    }
    (OUT / f"{index}-{slug}.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Created {mp4}")

def main():
    videos = ask_gemini()
    (OUT / "daily_plan.json").write_text(
        json.dumps(videos, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for index, item in enumerate(videos, 1):
        make_video(item, index)

if __name__ == "__main__":
    main()
