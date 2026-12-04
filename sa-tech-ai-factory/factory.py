import asyncio, json, os, re, subprocess, textwrap, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import edge_tts
import imageio_ffmpeg
from mutagen.mp3 import MP3
from google import genai

ROOT = Path(__file__).parent
OUT = ROOT / "output"
ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)
API_KEY = os.environ.get("GEMINI_API_KEY")
if not API_KEY:
    raise SystemExit("Missing GEMINI_API_KEY environment secret.")

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
VOICE = os.environ.get("TTS_VOICE", "ur-PK-AsadNeural")
RATE = os.environ.get("TTS_RATE", "+20%")
client = genai.Client(api_key=API_KEY)

def fetch_private_presenter():
    token = os.environ.get("PRIVATE_ASSETS_TOKEN")
    repo = os.environ.get("PRIVATE_ASSETS_REPO", "sohailahmad47lion-boop/SA-Tech-Private-Assets")
    filename = os.environ.get("PRIVATE_PRESENTER_FILE", "")
    if not token:
        raise SystemExit("Missing PRIVATE_ASSETS_TOKEN secret; refusing to render without the private presenter.")
    api_url = f"https://api.github.com/repos/{repo}/contents"
    request = urllib.request.Request(api_url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            files = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise SystemExit(f"Could not list private presenter repository: {exc}")
    mp4s = [item for item in files if item.get("type") == "file" and item.get("name", "").lower().endswith(".mp4")]
    matches = [item for item in mp4s if item.get("name") == filename] if filename else mp4s[:1]
    if not matches:
        raise SystemExit(f"Presenter MP4 not found in private repository: {filename or '(no MP4 files)'}")
    chosen = matches[0]
    download_url = chosen.get("download_url")
    if not download_url:
        raise SystemExit("GitHub did not provide a download URL for the presenter.")
    download_request = urllib.request.Request(download_url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(download_request, timeout=60) as response:
            (ASSETS / "desk.mp4").write_bytes(response.read())
    except Exception as exc:
        raise SystemExit(f"Could not download private presenter: {exc}")
    print(f"Private presenter downloaded: {chosen['name']} ({chosen.get('size', 0)} bytes)")


PROMPT = """
You are the editorial researcher and scriptwriter for SA Tech, a Roman Urdu technology-awareness channel for Urdu/Hindi-speaking audiences in Pakistan, India, Bangladesh, Nepal and diaspora communities in the Gulf, UK, USA and elsewhere.

Create exactly ONE excellent short-video concept. The channel covers the FULL technology and digital-life space, not only SIM or WhatsApp:
- phones, Android, iPhone, laptops, PCs, apps, software, operating systems, updates
- internet, Wi-Fi, broadband, telecom, SIM, mobile balance, packages, networks
- AI tools, websites, online services, digital productivity
- privacy, cybersecurity, scams, phishing, fake apps, fraud awareness
- social platforms, messaging, digital payments, e-commerce, consumer rights
- gadgets, accessories, troubleshooting, settings, tech myths, new developments
Choose topics useful to ordinary Urdu/Hindi-speaking people across South Asia and the diaspora. Avoid being Pakistan-only unless the topic is specifically local; clearly label country-specific rules, prices, codes, laws and services.

Language: natural, simple Roman Urdu understood by Hindi/Urdu speakers. Keep common technology and app terms in English letters in BOTH roman subtitles and Urdu-script TTS text, for example: Setting, Network, Mobile, Wi-Fi, Tech, Internet, Phone, Battery, Update, App, Account, Password, Privacy, Security, WhatsApp, Instagram, TikTok, YouTube, Android, iPhone, Laptop, Browser, Link, Data, Storage, Bluetooth, Location, Permission, Backup, Screenshot, Download, Upload. Do not transliterate these technical terms into Urdu script. Example: roman="Apni Wi-Fi setting check karo." and urdu="اپنی Wi-Fi setting check کرو۔" Keep the rest in natural Urdu script for speech. No music. No sexualized imagery, no girls/women's faces or unrelated people. Use the channel's own anime presenter and original graphics.

Truth and ethics:
- The goal is truthful, responsible, useful content. Never claim "100% verified" unless the evidence supports it.
- Do not invent statistics, quotes, prices, codes, laws, features, dates or allegations.
- Prefer primary sources: official product/vendor help pages, telecom operators, regulators, government notices, security advisories and original documentation. Use reputable independent reporting when primary evidence is unavailable.
- Provide 2-4 source URLs for factual topics and state which country/region each fact applies to.
- If the claim cannot be verified, do not state it as fact. Explain uncertainty or choose another topic.
- Direct on-screen proof is not always possible. In that case explain the evidence accurately, cite/link sources in the caption/description, and do not pretend a screen recording or personal test was performed.
- No defamatory claims against named companies or people without strong, attributable evidence.
- Avoid clickbait, fake urgency and guaranteed earning claims.

Each video should have a clear hook, practical explanation and useful takeaway. Spoken content should be concise and engaging. Return 8-10 short aligned sentence segments for the single video. Use energetic, confident, conversational delivery: strong opening, active verbs, short sentences, no filler, no robotic formal wording. Keep each spoken sentence compact (roughly 5-12 words where natural). Add punctuation that guides lively but clear TTS delivery. Avoid ellipses and long comma chains. Each segment must contain both "roman" (spoken subtitle) and "urdu" (same sentence in Urdu script for the Urdu voice). Preserve exact meaning and order. Do not return a single script field.

Return ONLY valid JSON:
{
  "videos": [
    {
      "title": "Roman Urdu title",
      "hook": "Roman Urdu opening hook",
      "segments": [{"roman": "one short Roman Urdu spoken sentence", "urdu": "same sentence in Urdu script for TTS"}],
      "caption": "Roman Urdu caption including region caveat if needed",
      "hashtags": ["#..."],
      "sources": ["https://..."]
    }
  ]
}
"""

def run(cmd):
    # Use the FFmpeg binary bundled with the Python package; no slow OS package install.
    if cmd and cmd[0] == "ffmpeg":
        cmd[0] = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)

def font(size, bold=False):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for p in paths:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def stamp(sec):
    ms = int(sec * 1000)
    h, r = divmod(ms, 3600000); m, r = divmod(r, 60000); s, ms = divmod(r, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

async def make_audio(segments, audio_path, srt_path):
    pieces, entries, cursor = [], [], 0.0
    for i, seg in enumerate(segments, 1):
        raw = OUT / f"tts_raw_{i}.mp3"
        part = OUT / f"tts_part_{i}.mp3"
        await edge_tts.Communicate(seg["urdu"], VOICE, rate=RATE).save(str(raw))
        # Trim long leading/trailing TTS silence so sentences flow more naturally.
        run(["ffmpeg","-y","-i",str(raw),"-af",
             "silenceremove=start_periods=1:start_duration=0.08:start_threshold=-42dB:stop_periods=-1:stop_duration=0.10:stop_threshold=-42dB",
             "-c:a","libmp3lame","-q:a","3",str(part)])
        raw.unlink(missing_ok=True)
        duration = float(MP3(str(part)).info.length)
        pieces.append(part)
        entries.append(f"{i}\n{stamp(cursor)} --> {stamp(cursor+duration)}\n{seg['roman']}\n")
        cursor += duration
    concat = OUT / "concat.txt"
    concat.write_text("".join(f"file '{p.resolve()}'\n" for p in pieces), encoding="utf-8")
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy",str(audio_path)])
    srt_path.write_text("\n".join(entries), encoding="utf-8")
    return cursor

def make_background(item, path):
    W,H=1080,1920
    im=Image.new("RGB",(W,H),(11,19,43)); d=ImageDraw.Draw(im)
    d.rectangle((0,0,W,18),fill=(255,212,0))
    d.text((76,85),"SA TECH",font=font(54,True),fill=(255,212,0))
    d.text((78,155),"TECH KA REAL SACH",font=font(27,True),fill=(245,247,255))
    d.line((76,215,1004,215),fill=(255,212,0),width=3)
    lines=textwrap.wrap(item["title"],width=25)
    y=285
    for line in lines[:3]:
        d.text((76,y),line,font=font(58,True),fill=(255,255,255),stroke_width=1)
        y+=76
    # Keep only subtle creator branding; no permanent slogan panel.
    d.rounded_rectangle((76,1740,1004,1840),radius=24,fill=(11,19,43),outline=(255,212,0),width=2)
    d.text((112,1772),"@sohailahmadyt",font=font(32,True),fill=(255,212,0))
    im.save(path)

def make_video(item,index):
    slug=re.sub(r"[^a-z0-9]+","-",item["title"].lower()).strip("-")[:40] or f"video-{index}"
    audio=OUT/f"{index}-{slug}.mp3"; srt=OUT/f"{index}-{slug}.srt"
    bg=OUT/f"{index}-{slug}-bg.png"; mp4=OUT/f"{index}-{slug}.mp4"
    segments=item.get("segments",[])
    if not 8 <= len(segments) <= 10: raise ValueError("Expected 8-10 aligned Roman Urdu/Urdu subtitle segments.")
    for seg in segments:
        if not seg.get("roman") or not seg.get("urdu"): raise ValueError("A segment is missing Roman Urdu or Urdu script.")
    duration=asyncio.run(make_audio(segments,audio,srt))
    make_background(item,bg)

    # Use the supplied desk presenter when uploaded. Crop the lower/right edge to exclude
    # the Runway mark while keeping the character in frame, then chroma-key green.
    desk=ASSETS/"desk.mp4"
    if desk.exists():
        vf=("crop=iw-110:ih-65:0:0,chromakey=0x00D000:0.18:0.08,"
            "scale=980:552:force_original_aspect_ratio=decrease")
        fc=f"[1:v]{vf}[fg];[0:v][fg]overlay=(W-w)/2:570:shortest=1,subtitles={srt}:force_style='FontName=DejaVu Sans,FontSize=42,PrimaryColour=&H00FFFFFF,OutlineColour=&H00100B21,BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginL=90,MarginR=90,MarginV=270'[v]"
        cmd=["ffmpeg","-y","-loop","1","-i",str(bg),"-stream_loop","-1","-i",str(desk),"-i",str(audio),
             "-filter_complex",fc,"-map","[v]","-map","2:a","-t",str(duration),"-c:v","libx264","-preset","veryfast",
             "-c:a","aac","-b:a","128k","-pix_fmt","yuv420p","-movflags","+faststart",str(mp4)]
    else:
        vf=f"subtitles={srt}:force_style='FontName=DejaVu Sans,FontSize=42,PrimaryColour=&H00FFFFFF,OutlineColour=&H00100B21,BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginL=90,MarginR=90,MarginV=270'"
        cmd=["ffmpeg","-y","-loop","1","-i",str(bg),"-i",str(audio),"-vf",vf,"-t",str(duration),
             "-c:v","libx264","-preset","veryfast","-c:a","aac","-b:a","128k","-pix_fmt","yuv420p","-shortest","-movflags","+faststart",str(mp4)]
    run(cmd)
    meta={"title":item["title"],"caption":item["caption"],"hashtags":item.get("hashtags",[]),
          "sources":item["sources"],"review_required":True,"video_file":mp4.name,
          "voice":VOICE,"rate":RATE,"presenter_clip_used":desk.exists()}
    (OUT/f"{index}-{slug}.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"Created {mp4}")

def main():
    fetch_private_presenter()
    # Retry script generation if the model ignores the required segment count/schema.
    videos = []
    feedback = ""
    for attempt in range(1, 4):
        prompt = PROMPT if not feedback else PROMPT + "\\n\\nCORRECTION REQUIRED: " + feedback + " Return exactly ONE video with 8 to 10 segments. Every segment MUST contain both roman and urdu strings. Do not omit segments."
        response = client.models.generate_content(model=MODEL, contents=prompt,
            config={"temperature":0.25, "response_mime_type":"application/json"})
        try:
            data = json.loads(response.text)
            candidate = data.get("videos", [])
            if len(candidate) != 1:
                raise ValueError("JSON must contain exactly one video in videos array.")
            segments = candidate[0].get("segments", [])
            if not isinstance(segments, list) or not 8 <= len(segments) <= 10:
                raise ValueError(f"Returned {len(segments) if isinstance(segments,list) else 'invalid'} segments; exactly 8-10 required.")
            if any(not isinstance(s,dict) or not s.get("roman") or not s.get("urdu") for s in segments):
                raise ValueError("Every segment must contain non-empty roman and urdu text.")
            if not candidate[0].get("title") or not candidate[0].get("caption") or not candidate[0].get("sources"):
                raise ValueError("Missing title, caption, or sources.")
            videos = candidate
            break
        except Exception as exc:
            feedback = str(exc)
            print(f"Script validation attempt {attempt}/3 failed: {feedback}")
    if not videos:
        raise SystemExit("Gemini did not return a valid 8-10 segment video after 3 attempts.")
    (OUT/"daily_plan.json").write_text(json.dumps(videos,ensure_ascii=False,indent=2),encoding="utf-8")
    for i,item in enumerate(videos,1): make_video(item,i)
    for p in ASSETS.glob('*'):
        if p.is_file(): p.unlink()
    for p in OUT.glob('*'):
        if p.is_file() and p.suffix.lower() not in ('.mp4', '.json'):
            p.unlink()

if __name__=="__main__": main()
