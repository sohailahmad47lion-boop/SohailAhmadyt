import asyncio, json, os, re, subprocess, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import edge_tts
from google import genai

ROOT = Path(__file__).parent
OUT = ROOT / "output"
ASSETS = ROOT / "assets"
OUT.mkdir(exist_ok=True)
API_KEY = os.environ.get("GEMINI_API_KEY")
if not API_KEY:
    raise SystemExit("Missing GEMINI_API_KEY environment secret.")

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
VOICE = os.environ.get("TTS_VOICE", "ur-PK-AsadNeural")
RATE = os.environ.get("TTS_RATE", "+15%")
client = genai.Client(api_key=API_KEY)

PROMPT = """
Create exactly TWO distinct, useful Pakistan-focused Urdu technology awareness Shorts.
Topics: telecom/SIM, WhatsApp privacy, scams, Android/iPhone, digital safety, consumer tech.
Use reliable facts only; no unverified accusations or fake urgency. Include 2-4 credible source URLs.
Return only JSON with videos:[...]. Each video must contain:
title (Roman Urdu), caption (Roman Urdu), hashtags (array), sources (URLs),
segments (array of 8-12 objects). Each segment has roman (one short spoken sentence in Roman Urdu)
and urdu (the exact same sentence in natural Urdu script for a Pakistani Urdu TTS voice).
Keep each segment short (about 5-12 words), conversational and energetic.
The Roman and Urdu versions must mean exactly the same thing and be in the same order.
Do not put stage directions in either version.
"""

def run(cmd):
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
        part = OUT / f"tts_part_{i}.mp3"
        await edge_tts.Communicate(seg["urdu"], VOICE, rate=RATE).save(str(part))
        probe = subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(part)], text=True)
        duration = float(probe.strip())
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
    d.rounded_rectangle((54,1570,1026,1825),radius=34,fill=(20,33,67),outline=(255,212,0),width=3)
    d.text((82,1750),"@sohailahmadyt",font=font(30,True),fill=(255,212,0))
    im.save(path)

def make_video(item,index):
    slug=re.sub(r"[^a-z0-9]+","-",item["title"].lower()).strip("-")[:40] or f"video-{index}"
    audio=OUT/f"{index}-{slug}.mp3"; srt=OUT/f"{index}-{slug}.srt"
    bg=OUT/f"{index}-{slug}-bg.png"; mp4=OUT/f"{index}-{slug}.mp4"
    segments=item.get("segments",[])
    if not 8 <= len(segments) <= 12: raise ValueError("Expected 8-12 aligned Roman Urdu/Urdu subtitle segments.")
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
        fc=f"[1:v]{vf}[fg];[0:v][fg]overlay=(W-w)/2:570:shortest=1,subtitles={srt}:force_style='FontName=DejaVu Sans,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00100B21,BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginL=90,MarginR=90,MarginV=300'[v]"
        cmd=["ffmpeg","-y","-loop","1","-i",str(bg),"-stream_loop","-1","-i",str(desk),"-i",str(audio),
             "-filter_complex",fc,"-map","[v]","-map","2:a","-t",str(duration),"-c:v","libx264","-preset","veryfast",
             "-c:a","aac","-b:a","128k","-pix_fmt","yuv420p","-movflags","+faststart",str(mp4)]
    else:
        vf=f"subtitles={srt}:force_style='FontName=DejaVu Sans,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00100B21,BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginL=90,MarginR=90,MarginV=300'"
        cmd=["ffmpeg","-y","-loop","1","-i",str(bg),"-i",str(audio),"-vf",vf,"-t",str(duration),
             "-c:v","libx264","-preset","veryfast","-c:a","aac","-b:a","128k","-pix_fmt","yuv420p","-shortest","-movflags","+faststart",str(mp4)]
    run(cmd)
    meta={"title":item["title"],"caption":item["caption"],"hashtags":item.get("hashtags",[]),
          "sources":item["sources"],"review_required":True,"video_file":mp4.name,
          "voice":VOICE,"rate":RATE,"presenter_clip_used":desk.exists()}
    (OUT/f"{index}-{slug}.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"Created {mp4}")

def main():
    response=client.models.generate_content(model=MODEL,contents=PROMPT,
        config={"temperature":0.35,"response_mime_type":"application/json"})
    data=json.loads(response.text)
    videos=data.get("videos",[])
    if len(videos)!=2: raise ValueError("Gemini must return exactly two videos.")
    (OUT/"daily_plan.json").write_text(json.dumps(videos,ensure_ascii=False,indent=2),encoding="utf-8")
    for i,item in enumerate(videos,1): make_video(item,i)

if __name__=="__main__": main()
