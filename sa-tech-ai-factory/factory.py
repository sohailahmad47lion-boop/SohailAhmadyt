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

def ass_stamp(sec):
    cs=int(sec*100)
    h, r=divmod(cs,360000); m, r=divmod(r,6000); s, cs=divmod(r,100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"

async def make_audio(segments, audio_path, ass_path):
    pieces, entries, cursor, timings = [], [], 0.0, []
    for i, seg in enumerate(segments, 1):
        raw = OUT / f"tts_raw_{i}.mp3"
        part = OUT / f"tts_part_{i}.mp3"
        await edge_tts.Communicate(seg["urdu"], VOICE, rate=RATE).save(str(raw))
        run(["ffmpeg","-y","-i",str(raw),"-af",
             "silenceremove=start_periods=1:start_duration=0.08:start_threshold=-42dB:stop_periods=-1:stop_duration=0.10:stop_threshold=-42dB",
             "-c:a","libmp3lame","-q:a","3",str(part)])
        raw.unlink(missing_ok=True)
        duration=float(MP3(str(part)).info.length)
        pieces.append(part)
        timings.append((cursor,cursor+duration))
        # Reveal only short 2-3 word groups, instead of showing the whole sentence at once.
        words=seg["roman"].split()
        # Aim for 4-6 words per caption card; distribute words evenly.
        group_count=max(1,(len(words)+5)//6)
        if len(words)//group_count < 4:
            group_count=1
        base,extra=divmod(len(words),group_count)
        chunks=[]
        pos=0
        for group_index in range(group_count):
            size=base+(1 if group_index<extra else 0)
            chunks.append(" ".join(words[pos:pos+size]))
            pos+=size
        chunks=chunks or [seg["roman"]]
        weights=[max(1,len(x.replace(" ",""))) for x in chunks]
        total=sum(weights)
        t=cursor
        for chunk,weight in zip(chunks,weights):
            span=duration*weight/total
            entries.append(f"Dialogue: 0,{ass_stamp(t)},{ass_stamp(t+span)},Caption,,0,0,0,,{{\\fad(70,50)}}{chunk}")
            t+=span
        cursor+=duration
    concat=OUT/"concat.txt"
    concat.write_text("\n".join(f"file '{p.resolve()}'" for p in pieces)+"\n",encoding="utf-8")
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy",str(audio_path)])
    header="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Caption,DejaVu Sans,30,&H00FFFFFF,&H0000D4FF,&H00100B21,&H90000000,-1,0,1,2,3,2,90,90,130,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    ass_path.write_text(header+"\n".join(entries)+"\n",encoding="utf-8")
    return cursor,timings

def make_background(item, path):
    W,H=1080,1920
    im=Image.new("RGB",(W,H),(11,19,43)); d=ImageDraw.Draw(im)
    yellow=(255,212,0); white=(255,255,255); muted=(175,190,220)
    d.rectangle((0,0,W,18),fill=yellow)
    d.text((76,85),"SA TECH",font=font(54,True),fill=yellow)
    d.text((78,155),"TECH KA REAL SACH",font=font(27,True),fill=white)
    d.line((76,215,1004,215),fill=yellow,width=3)
    lines=textwrap.wrap(item["title"],width=25)
    y=285
    for line in lines[:3]:
        d.text((76,y),line,font=font(58,True),fill=white,stroke_width=1)
        y+=76

    # Topic-specific visual card sits BELOW the presenter, not behind the subtitles.
    title=(item.get("title","")+" "+" ".join(x.get("roman","") for x in item.get("segments",[]))).lower()
    topics=[
        (["wifi","wi-fi","internet","network","router","broadband"],"CONNECTIVITY","WIFI",["Signal check","Router settings","Secure connection"]),
        (["password","privacy","security","hack","phishing","scam","fraud","otp"],"DIGITAL SAFETY","SHIELD",["Protect account","Check permissions","Avoid suspicious links"]),
        (["battery","charging","charger","power"],"PHONE CARE","BATTERY",["Battery health","Charging habits","Power settings"]),
        (["sim","balance","package","telecom","jazz","zong","ufone","telenor"],"MOBILE NETWORK","SIM",["SIM settings","Service check","Account control"]),
        (["iphone","android","mobile","phone","smartphone"],"SMARTPHONE GUIDE","PHONE",["Settings","Useful features","Quick checks"]),
        (["ai","artificial intelligence","chatgpt"],"AI TOOLKIT","AI",["Prompt","Useful output","Verify results"]),
        (["laptop","pc","computer","windows"],"COMPUTER TIPS","LAPTOP",["System settings","Performance","Updates"]),
        (["whatsapp","instagram","tiktok","youtube","facebook"],"APP GUIDE","APP",["App settings","Privacy controls","Smart usage"]),
    ]
    chosen=next((t for t in topics if any(k in title for k in t[0])),None)
    if chosen:
        heading,kind,labels=chosen[1],chosen[2],chosen[3]
    else:
        heading,kind,labels="TECH EXPLAINED","TECH",["Understand the issue","Check the facts","Take action"]

    # Graphic panel is deliberately positioned below the anime presenter.
    d.rounded_rectangle((76,1190,1004,1580),radius=34,fill=(18,31,65),outline=yellow,width=4)
    d.text((120,1230),heading,font=font(30,True),fill=yellow)
    cx,cy=270,1400
    if kind=="PHONE":
        d.rounded_rectangle((cx-70,cy-125,cx+70,cy+125),radius=25,outline=white,width=9)
        d.rounded_rectangle((cx-48,cy-85,cx+48,cy+75),radius=8,outline=yellow,width=4)
        d.ellipse((cx-8,cy+91,cx+8,cy+107),fill=yellow)
    elif kind=="WIFI":
        # A clear network illustration: router connected to a phone and laptop.
        d.line((cx-5,cy-5,cx-92,cy-92),fill=yellow,width=8)
        d.line((cx+5,cy-5,cx+105,cy-92),fill=yellow,width=8)
        d.rounded_rectangle((cx-92,cy-8,cx+92,cy+78),radius=20,fill=(28,49,90),outline=yellow,width=7)
        d.line((cx-55,cy-8,cx-82,cy-100),fill=white,width=8)
        d.line((cx+55,cy-8,cx+82,cy-100),fill=white,width=8)
        for px in (cx-48,cx-12,cx+24,cx+60):
            d.ellipse((px,cy+25,px+13,cy+38),fill=yellow)
        # Phone node
        d.rounded_rectangle((cx-145,cy-155,cx-75,cy-48),radius=12,fill=(18,31,65),outline=white,width=6)
        d.line((cx-130,cy-130,cx-90,cy-130),fill=yellow,width=5)
        d.ellipse((cx-115,cy-67,cx-105,cy-57),fill=yellow)
        # Laptop node
        d.rounded_rectangle((cx+75,cy-150,cx+155,cy-85),radius=8,fill=(18,31,65),outline=white,width=6)
        d.line((cx+62,cy-78,cx+168,cy-78),fill=yellow,width=7)
        # Signal waves above router
        d.arc((cx-62,cy-115,cx+62,cy+5),215,325,fill=yellow,width=8)
        d.arc((cx-38,cy-88,cx+38,cy-10),215,325,fill=white,width=7)
    elif kind=="SHIELD":
        pts=[(cx,cy-130),(cx+105,cy-80),(cx+85,cy+55),(cx,cy+130),(cx-85,cy+55),(cx-105,cy-80)]
        d.polygon(pts,outline=yellow,fill=(28,49,90))
        d.line((cx-48,cy,cx-10,cy+42,cx+58,cy-42),fill=white,width=13)
    elif kind=="BATTERY":
        d.rounded_rectangle((cx-115,cy-65,cx+105,cy+65),radius=18,outline=white,width=9)
        d.rectangle((cx+105,cy-25,cx+125,cy+25),fill=white)
        d.rounded_rectangle((cx-92,cy-42,cx+18,cy+42),radius=8,fill=yellow)
    elif kind=="SIM":
        pts=[(cx-75,cy-115),(cx+35,cy-115),(cx+85,cy-65),(cx+85,cy+115),(cx-75,cy+115)]
        d.polygon(pts,outline=yellow,fill=(28,49,90))
        d.rectangle((cx-35,cy-45,cx+42,cy+55),outline=white,width=7)
        d.line((cx-12,cy-45,cx-12,cy+55),fill=white,width=5)
        d.line((cx+18,cy-45,cx+18,cy+55),fill=white,width=5)
    elif kind=="LAPTOP":
        d.rounded_rectangle((cx-105,cy-105,cx+105,cy+65),radius=12,outline=white,width=9)
        d.polygon([(cx-135,cy+80),(cx+135,cy+80),(cx+105,cy+105),(cx-105,cy+105)],fill=yellow)
        d.line((cx-55,cy-35,cx+55,cy-35),fill=yellow,width=8)
    elif kind=="APP":
        for ox,oy in [(-45,-45),(45,-45),(-45,45),(45,45)]:
            d.rounded_rectangle((cx+ox-35,cy+oy-35,cx+ox+35,cy+oy+35),radius=15,fill=yellow)
    elif kind=="AI":
        d.ellipse((cx-100,cy-100,cx+100,cy+100),outline=yellow,width=10)
        d.text((cx-48,cy-45),"AI",font=font(78,True),fill=white)
        for ox,oy in [(-130,0),(130,0),(0,-130),(0,130)]:
            d.line((cx+ox//2,cy+oy//2,cx+ox,cy+oy),fill=muted,width=6)
            d.ellipse((cx+ox-10,cy+oy-10,cx+ox+10,cy+oy+10),fill=yellow)
    else:
        d.ellipse((cx-100,cy-100,cx+100,cy+100),outline=yellow,width=10)
        d.text((cx-55,cy-45),"TECH",font=font(34,True),fill=white)

    for j,label in enumerate(labels):
        yy=1320+j*78
        d.rounded_rectangle((470,yy,940,yy+58),radius=16,fill=(28,49,90))
        d.ellipse((492,yy+19,512,yy+39),fill=yellow)
        d.text((532,yy+11),label,font=font(25,True),fill=white)

    # Small creator handle only; subtitle lane remains clear above it.
    d.text((76,1890),"@sohailahmadyt",font=font(27,True),fill=yellow)
    im.save(path)
    return kind

def visual_kind(text):
    t=text.lower()
    if any(k in t for k in ["wi-fi","wifi","internet","network","router","broadband"]): return "WIFI"
    if any(k in t for k in ["password","privacy","security","hack","phishing","scam","fraud","otp"]): return "SHIELD"
    if any(k in t for k in ["battery","charging","charger","power"]): return "BATTERY"
    if any(k in t for k in ["sim","balance","package","telecom","jazz","zong","ufone","telenor"]): return "SIM"
    if any(k in t for k in ["iphone","android","mobile","phone","smartphone"]): return "PHONE"
    if any(k in t for k in ["ai","artificial intelligence","chatgpt"]): return "AI"
    if any(k in t for k in ["laptop","pc","computer","windows"]): return "LAPTOP"
    if any(k in t for k in ["whatsapp","instagram","tiktok","youtube","facebook","app"]): return "APP"
    return "TECH"

def make_animated_graphic(path, segments, timings):
    frames, frame_durations = [], []
    names={"WIFI":"CONNECTIVITY","SHIELD":"DIGITAL SAFETY","BATTERY":"PHONE CARE",
           "SIM":"MOBILE NETWORK","PHONE":"SMARTPHONE GUIDE","AI":"AI TOOLKIT",
           "LAPTOP":"COMPUTER TIPS","APP":"APP GUIDE","TECH":"TECH EXPLAINED"}
    labels={"WIFI":["Router","Phone","Laptop"],"SHIELD":["Protect account","Check access","Avoid risky links"],
            "BATTERY":["Battery health","Charging","Power settings"],"SIM":["SIM settings","Network","Account control"],
            "PHONE":["Phone settings","Useful features","Quick checks"],"AI":["Prompt","AI result","Verify facts"],
            "LAPTOP":["System settings","Performance","Updates"],"APP":["App settings","Privacy","Smart usage"],
            "TECH":["Understand","Check facts","Take action"]}
    for seg,(begin,finish) in zip(segments,timings):
        kind=visual_kind(seg["roman"])
        for frame in range(8):
            layer=Image.new("RGBA",(1080,1920),(0,0,0,0))
            d=ImageDraw.Draw(layer)
            yellow=(255,212,0); white=(255,255,255); navy=(18,31,65)
            d.rounded_rectangle((76,1190,1004,1580),radius=34,fill=navy,outline=yellow,width=4)
            d.text((120,1230),names[kind],font=font(30,True),fill=yellow)
            cx,cy=270,1400
            pulse=frame%8
            radius=92+pulse*4
            d.ellipse((cx-radius,cy-radius,cx+radius,cy+radius),outline=(255,212,0,220-pulse*12),width=6)
            if kind=="WIFI":
                d.arc((cx-95,cy-90,cx+95,cy+105),205,335,fill=yellow,width=12)
                d.arc((cx-60,cy-50,cx+60,cy+85),205,335,fill=white,width=9)
                d.ellipse((cx-12,cy+40,cx+12,cy+64),fill=yellow)
                d.rounded_rectangle((cx-115,cy+75,cx+115,cy+130),radius=12,outline=white,width=5)
            elif kind=="SHIELD":
                pts=[(cx,cy-105),(cx+88,cy-62),(cx+72,cy+48),(cx,cy+105),(cx-72,cy+48),(cx-88,cy-62)]
                d.polygon(pts,outline=yellow,fill=(28,49,90))
                d.line((cx-42,cy,cx-8,cy+35,cx+48,cy-38),fill=white,width=12)
            elif kind=="BATTERY":
                d.rounded_rectangle((cx-105,cy-55,cx+100,cy+55),radius=16,outline=white,width=8)
                d.rectangle((cx+100,cy-20,cx+120,cy+20),fill=white)
                d.rounded_rectangle((cx-85,cy-35,cx-85+35+pulse*13,cy+35),radius=8,fill=yellow)
            elif kind=="SIM":
                pts=[(cx-70,cy-100),(cx+30,cy-100),(cx+75,cy-55),(cx+75,cy+100),(cx-70,cy+100)]
                d.polygon(pts,outline=yellow,fill=(28,49,90))
                d.rectangle((cx-30,cy-35,cx+40,cy+55),outline=white,width=6)
            elif kind=="PHONE":
                d.rounded_rectangle((cx-65,cy-115,cx+65,cy+115),radius=20,outline=white,width=8)
                d.rounded_rectangle((cx-45,cy-80,cx+45,cy+75),radius=8,outline=yellow,width=4)
            elif kind=="LAPTOP":
                d.rounded_rectangle((cx-100,cy-90,cx+100,cy+55),radius=10,outline=white,width=8)
                d.polygon([(cx-130,cy+70),(cx+130,cy+70),(cx+100,cy+95),(cx-100,cy+95)],fill=yellow)
            elif kind=="APP":
                for ox,oy in [(-42,-42),(42,-42),(-42,42),(42,42)]:
                    d.rounded_rectangle((cx+ox-30,cy+oy-30,cx+ox+30,cy+oy+30),radius=12,fill=yellow)
            elif kind=="AI":
                d.ellipse((cx-85,cy-85,cx+85,cy+85),outline=yellow,width=9)
                d.text((cx-38,cy-42),"AI",font=font(68,True),fill=white)
            else:
                d.text((cx-65,cy-25),"TECH",font=font(40,True),fill=white)
            for j,label in enumerate(labels[kind]):
                yy=1320+j*78
                d.rounded_rectangle((470,yy,940,yy+58),radius=16,fill=(28,49,90))
                d.ellipse((492,yy+19,512,yy+39),fill=yellow)
                d.text((532,yy+11),label,font=font(25,True),fill=white)
            scan_x=470+int(frame/7*420)
            d.rounded_rectangle((scan_x,1318,scan_x+7,1558),radius=3,fill=(255,212,0,125))
            frames.append(layer)
            frame_durations.append(max(80,int((finish-begin)*1000/8)))
    frames[0].save(path,save_all=True,append_images=frames[1:],duration=frame_durations,
                   loop=0,disposal=2,transparency=0)

def make_video(item,index):
    slug=re.sub(r"[^a-z0-9]+","-",item["title"].lower()).strip("-")[:40] or f"video-{index}"
    audio=OUT/f"{index}-{slug}.mp3"; srt=OUT/f"{index}-{slug}.ass"
    bg=OUT/f"{index}-{slug}-bg.png"; mp4=OUT/f"{index}-{slug}.mp4"
    segments=item.get("segments",[])
    if not 8 <= len(segments) <= 10: raise ValueError("Expected 8-10 aligned Roman Urdu/Urdu subtitle segments.")
    for seg in segments:
        if not seg.get("roman") or not seg.get("urdu"): raise ValueError("A segment is missing Roman Urdu or Urdu script.")
    duration,timings=asyncio.run(make_audio(segments,audio,srt))
    make_background(item,bg)
    animation=OUT/f"{index}-{slug}-motion.gif"
    make_animated_graphic(animation,segments,timings)

    # Use the supplied desk presenter when uploaded. Crop the lower/right edge to exclude
    # the Runway mark while keeping the character in frame, then chroma-key green.
    desk=ASSETS/"desk.mp4"
    if desk.exists():
        vf=("crop=iw-110:ih-65:0:0,chromakey=0x00D000:0.18:0.08,"
            "scale=980:552:force_original_aspect_ratio=decrease")
        fc=(f"[1:v]{vf}[fg];[0:v][fg]overlay=(W-w)/2:570:shortest=1[base];"
            f"[3:v]format=rgba[anim];[base][anim]overlay=0:0:shortest=1,"
            f"subtitles={srt}:force_style='FontName=DejaVu Sans,FontSize=30,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00100B21,BorderStyle=1,Outline=2,Shadow=3,Alignment=2,MarginL=90,MarginR=90,MarginV=130'[v]")
        cmd=["ffmpeg","-y","-loop","1","-i",str(bg),"-stream_loop","-1","-i",str(desk),"-i",str(audio),
             "-stream_loop","-1","-i",str(animation),"-filter_complex",fc,"-map","[v]","-map","2:a","-t",str(duration),
             "-c:v","libx264","-preset","veryfast","-c:a","aac","-b:a","128k","-pix_fmt","yuv420p","-movflags","+faststart",str(mp4)]
    else:
        vf=f"subtitles={srt}:force_style='FontName=DejaVu Sans,FontSize=30,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00100B21,BorderStyle=1,Outline=2,Shadow=3,Alignment=2,MarginL=90,MarginR=90,MarginV=130'"
        fc=f"[0:v][2:v]overlay=0:0:shortest=1,subtitles={srt}:force_style='FontName=DejaVu Sans,FontSize=30,PrimaryColour=&H00FFFFFF,OutlineColour=&H00100B21,BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginL=90,MarginR=90,MarginV=130'[v]"
        cmd=["ffmpeg","-y","-loop","1","-i",str(bg),"-i",str(audio),"-stream_loop","-1","-i",str(animation),
             "-filter_complex",fc,"-map","[v]","-map","1:a","-t",str(duration),"-c:v","libx264","-preset","veryfast",
             "-c:a","aac","-b:a","128k","-pix_fmt","yuv420p","-movflags","+faststart",str(mp4)]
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
