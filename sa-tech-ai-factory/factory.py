import asyncio, json, os, re, subprocess, textwrap, urllib.request, xml.etree.ElementTree as ET, html
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import edge_tts
import imageio_ffmpeg
from mutagen.mp3 import MP3
from google import genai
from google.genai import types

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
RATE = os.environ.get("TTS_RATE", "+5%")
client = genai.Client(
    api_key=API_KEY,
    http_options=types.HttpOptions(
        timeout=30000,
        retry_options=types.HttpRetryOptions(attempts=2, initial_delay=1.0, max_delay=4.0)
    )
)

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
    mp4s = [item for item in files if item.get("type") == "file" and item.get("name", "").lower().endswith((".mp4", ".mov"))]
    matches = [item for item in mp4s if item.get("name") == filename] if filename else mp4s[:1]
    if not matches:
        raise SystemExit(f"Presenter file not found in private repository: {filename or '(no MP4 files)'}")
    chosen = matches[0]
    download_url = chosen.get("download_url")
    if not download_url:
        raise SystemExit("GitHub did not provide a download URL for the presenter.")
    download_request = urllib.request.Request(download_url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(download_request, timeout=60) as response:
            (ASSETS / "template.mp4").write_bytes(response.read())
    except Exception as exc:
        raise SystemExit(f"Could not download private presenter: {exc}")
    template_path = ASSETS / "template.mp4"
    # Reject truncated/wrong uploads before spending time on script generation and TTS.
    duration_probe = OUT / "template_duration_check.jpg"
    run(["ffmpeg","-y","-ss","15.0","-i",str(template_path),"-frames:v","1",str(duration_probe)])
    if not duration_probe.exists():
        raise SystemExit("Template validation failed: clip is shorter than 15 seconds or unreadable. Upload the complete vertical studio template.")
    duration_probe.unlink(missing_ok=True)
    print(f"Private presenter downloaded and duration-checked: {chosen['name']} ({chosen.get('size', 0)} bytes)")


PROMPT = """
You are the editorial researcher and scriptwriter for SA Tech, a Roman Urdu technology-awareness channel for Urdu/Hindi-speaking audiences in Pakistan, India, Bangladesh, Nepal and diaspora communities in the Gulf, UK, USA and elsewhere.

Create exactly ONE excellent short-video concept. The channel covers the FULL technology and digital-life space, not only SIM or WhatsApp. First use Google Search to research current developments as of the date supplied in the prompt. Prefer meaningful developments from the last 72 hours. If no genuinely useful recent development is sufficiently verified, choose a practical evergreen topic using current official documentation; never invent a breaking story. Rotate across the channel's broad technology categories.
- phones, Android, iPhone, laptops, PCs, apps, software, operating systems, updates
- internet, Wi-Fi, broadband, telecom, SIM, mobile balance, packages, networks
- AI tools, websites, online services, digital productivity
- privacy, cybersecurity, scams, phishing, fake apps, fraud awareness
- social platforms, messaging, digital payments, e-commerce, consumer rights
- gadgets, accessories, troubleshooting, settings, tech myths, new developments
Choose topics useful to ordinary Urdu/Hindi-speaking people across South Asia and the diaspora. Avoid being Pakistan-only unless the topic is specifically local; clearly label country-specific rules, prices, codes, laws and services.

Language: natural, simple Roman Urdu understood by Hindi/Urdu speakers. Keep technology/app terms in English letters in Roman subtitles. In the Urdu TTS field, write genuinely natural, conversational Urdu in Urdu script, but KEEP common English technology words in English letters exactly as English (for example Setting, Mobile, Sensitive, Wi-Fi, Network, Game, App, Password, Update, Account, VPN, Browser, Login). Do not transliterate these English terms into Urdu script and do not replace them with Urdu equivalents. Use natural Urdu grammar around them. The voice should sound clear and conversational for audiences across Pakistan, India, Bangladesh, Nepal and Urdu/Hindi-speaking diaspora. Roman subtitles must retain the same English technical terms in English letters. Roman subtitle words MUST have correct spaces; never join words such as "bilkul secure" into "bilkulsecure". Example: roman="Apni Wi-Fi setting check karo." and urdu="اپنی وائی فائی سیٹنگ چیک کرو۔" No music. No sexualized imagery, no girls/women's faces or unrelated people. Use the supplied animated studio template as the full-screen background. Show only large yellow Roman Urdu caption phrases in the clear lower caption area BELOW the presenter; never cover the presenter's face or body; do not add extra graphic panels, icons, music, or a second presenter.

Truth and ethics:
- The goal is truthful, responsible, useful content. Never claim "100% verified" unless the evidence supports it.
- Do not invent statistics, quotes, prices, codes, laws, features, dates or allegations.
- Prefer primary sources: official product/vendor help pages, telecom operators, regulators, government notices, security advisories and original documentation. Use reputable independent reporting when primary evidence is unavailable.
- Use Google Search results as research evidence, not memory. Prefer primary sources: official product/vendor release notes, support pages, security advisories, regulators, standards bodies and government notices. Use reputable independent reporting (Reuters, AP, BBC, The Verge, Ars Technica) for context when needed.
- Provide 2-4 source URLs actually present in the Google Search grounding citations returned for this request, or exact URLs from the supplied live RSS items when Search grounding is unavailable. Never invent or guess a URL. At least one source should be an official primary source when one exists; use only official domains for primary-source claims. State which country/region each fact applies to.
- Focus on the date in the prompt and developments from the last 72 hours. Include publication/update dates in the research note. If an item is older, explain why it remains relevant.
- If the claim cannot be verified, do not state it as fact. Explain uncertainty or choose another topic.
- Direct on-screen proof is not always possible. In that case explain the evidence accurately, cite/link sources in the caption/description, and do not pretend a screen recording or personal test was performed.
- No defamatory claims against named companies or people without strong, attributable evidence.
- Avoid clickbait, fake urgency and guaranteed earning claims.
- Never use absolute claims such as "completely unsafe" or "hackers can easily steal everything" unless a source directly supports that exact scope.
- For public Wi-Fi topics: do not claim a VPN is mandatory or that every public hotspot exposes passwords. Explain the real risk in context, mention HTTPS protections, and state that a VPN adds an encrypted tunnel but does not make phishing, malicious apps or unsafe websites safe. Do not broadly claim all free VPNs are unsafe; explain the trade-off and advise checking provider trust/privacy policy.
- Before returning JSON, proofread every Roman Urdu sentence for spacing, grammar and natural speech, then check the Urdu TTS sentence conveys the same meaning in natural Urdu.

Each video should have a clear hook, practical explanation and useful takeaway. Spoken content should be concise and engaging. Return 8-10 short aligned sentence segments for the single video. Use energetic, confident, conversational delivery: strong opening, active verbs, short sentences, no filler, no robotic formal wording. Keep each spoken sentence compact (roughly 5-12 words where natural). Add punctuation that guides lively but clear TTS delivery. Avoid ellipses and long comma chains. Each segment must contain both "roman" (spoken subtitle) and "urdu" (same sentence in Urdu script for the Urdu voice). Preserve exact meaning and order. Do not return a single script field.

Return ONLY valid JSON:
{
  "videos": [
    {
      "title": "Roman Urdu title",
      "hook": "Roman Urdu opening hook",
      "segments": [{"roman": "one short Roman Urdu spoken sentence", "urdu": "same sentence in Urdu script for TTS"}],
      "caption": "Roman Urdu caption including region caveat if needed",
      "research_note": "Dated concise summary of what was checked, with publication/update dates and country/region scope",
      "hashtags": ["#..."],
      "sources": ["https://..."]
    }
  ]
}
"""


RSS_FEEDS = [
    ("Google News global technology", "https://news.google.com/rss/search?q=technology+OR+smartphone+OR+AI+OR+software+when:3d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News consumer technology", "https://news.google.com/rss/search?q=iPhone+OR+Android+OR+WhatsApp+OR+Windows+OR+Google+when:3d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News South Asia digital", "https://news.google.com/rss/search?q=Pakistan+OR+India+technology+telecom+apps+when:3d&hl=en&gl=PK&ceid=PK:en"),
    ("CISA official advisories", "https://www.cisa.gov/cybersecurity-advisories/all.xml"),
    ("Apple developer releases", "https://developer.apple.com/news/releases/rss/releases.rss"),
    ("Microsoft security blog", "https://www.microsoft.com/en-us/security/blog/feed/"),
    ("UK NCSC official updates", "https://www.ncsc.gov.uk/api/1/services/v1/all-rss-feed.xml"),
]

def fetch_rss_research():
    """Collect dated headlines from a small set of broad and primary-source RSS feeds."""
    items, feed_status = [], []
    for label, url in RSS_FEEDS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SohailAhmadYT-SA-Tech-Research/1.0", "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"})
            with urllib.request.urlopen(req, timeout=12) as response:
                raw = response.read(900000)
            root = ET.fromstring(raw)
            nodes = root.findall(".//item")
            if not nodes:
                nodes = root.findall(".//{http://www.w3.org/2005/Atom}entry")
            count = 0
            for node in nodes[:12]:
                def child_text(names):
                    for name in names:
                        el = node.find(name)
                        if el is not None and el.text:
                            return html.unescape(el.text.strip())
                    return ""
                title = child_text(["title", "{http://www.w3.org/2005/Atom}title"])
                link = child_text(["link"])
                if not link:
                    link_el = node.find("{http://www.w3.org/2005/Atom}link")
                    link = link_el.get("href", "") if link_el is not None else ""
                pub = child_text(["pubDate", "published", "updated", "{http://www.w3.org/2005/Atom}published", "{http://www.w3.org/2005/Atom}updated"])
                desc = child_text(["description", "summary", "{http://www.w3.org/2005/Atom}summary"])
                desc = re.sub(r"<[^>]+>", " ", desc)
                desc = re.sub(r"\s+", " ", html.unescape(desc))[:450]
                # Only keep dated, recent leads; headlines are not proof.
                published = None
                if pub:
                    try:
                        published = parsedate_to_datetime(pub)
                    except Exception:
                        try:
                            published = datetime.fromisoformat(pub.replace("Z", "+00:00"))
                        except Exception:
                            published = None
                if published and published.tzinfo is None:
                    published = published.replace(tzinfo=timezone.utc)
                now_utc = datetime.now(timezone.utc)
                if title and link.startswith("http") and published and now_utc - timedelta(days=7) <= published <= now_utc + timedelta(hours=12):
                    items.append({
                        "feed": label,
                        "title": title[:240],
                        "url": link,
                        "date": published.astimezone(timezone.utc).isoformat(),
                        "summary": desc
                    })
                    count += 1
            feed_status.append(f"{label}: {count} items")
        except Exception as exc:
            feed_status.append(f"{label}: unavailable ({type(exc).__name__})")
    # Deduplicate links and cap prompt size; newest entries appear first where dates are sortable.
    unique, seen = [], set()
    for item in items:
        if item["url"] not in seen:
            seen.add(item["url"]); unique.append(item)
    unique.sort(key=lambda item: item["date"], reverse=True)
    return unique[:45], feed_status

def get_grounded_source_urls(response):
    """Return only URLs supplied in Gemini Google Search grounding metadata."""
    found = []
    for candidate in (getattr(response, 'candidates', None) or []):
        metadata = getattr(candidate, 'grounding_metadata', None)
        for chunk in (getattr(metadata, 'grounding_chunks', None) or []):
            web = getattr(chunk, 'web', None)
            uri = getattr(web, 'uri', None) if web else None
            if isinstance(uri, str) and uri.startswith('https://') and uri not in found:
                found.append(uri)
    return found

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

def wrap_caption(text, max_width=600, size=40):
    """Render every subtitle phrase in at most two balanced lines."""
    face = font(size, True)
    draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    words = text.split()
    if not words:
        return ""
    candidates = []
    for split in range(1, len(words)):
        left, right = " ".join(words[:split]), " ".join(words[split:])
        width = max(draw.textlength(left, font=face), draw.textlength(right, font=face))
        candidates.append((width, left, right))
    if not candidates:
        return words[0]
    width, left, right = min(candidates, key=lambda item: item[0])
    if width > max_width:
        return r"{\fs34}" + left + r"\N" + right
    return left + r"\N" + right

def stamp(sec):
    ms = int(sec * 1000)
    h, r = divmod(ms, 3600000); m, r = divmod(r, 60000); s, ms = divmod(r, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def ass_stamp(sec):
    cs=int(sec*100)
    h, r=divmod(cs,360000); m, r=divmod(r,6000); s, cs=divmod(r,100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"

def prepare_urdu_tts(text):
    # Keep English tech terms in Latin script inside natural Urdu sentences.
    # Do not phoneticize English words: the Urdu TTS receives the mixed-script text.
    return text


async def make_audio(segments, audio_path, ass_path):
    pieces, entries, cursor, timings = [], [], 0.0, []
    for i, seg in enumerate(segments, 1):
        raw = OUT / f"tts_raw_{i}.mp3"
        part = OUT / f"tts_part_{i}.mp3"
        # Retry transient TTS/network failures without abandoning the whole daily run.
        last_tts_error = None
        for tts_attempt in range(1, 4):
            try:
                await edge_tts.Communicate(prepare_urdu_tts(seg["urdu"]), VOICE, rate=RATE).save(str(raw))
                if raw.exists() and raw.stat().st_size > 1000:
                    last_tts_error = None
                    break
                raise RuntimeError("TTS returned an empty or incomplete audio file.")
            except Exception as exc:
                last_tts_error = exc
                raw.unlink(missing_ok=True)
                print(f"TTS segment {i} attempt {tts_attempt}/3 failed: {exc}")
                if tts_attempt < 3:
                    await asyncio.sleep(2 * tts_attempt)
        if last_tts_error is not None:
            raise RuntimeError(f"TTS failed for segment {i} after 3 attempts: {last_tts_error}")
        run(["ffmpeg","-y","-i",str(raw),"-af",
             "silenceremove=start_periods=1:start_duration=0.08:start_threshold=-42dB:stop_periods=-1:stop_duration=0.10:stop_threshold=-42dB",
             "-c:a","libmp3lame","-q:a","3",str(part)])
        raw.unlink(missing_ok=True)
        duration=float(MP3(str(part)).info.length)
        pieces.append(part)
        timings.append((cursor,cursor+duration))
        # Reveal readable 6-7 word subtitle groups where sentence length allows.
        words=seg["roman"].split()
        group_count=max(1,(len(words)+6)//7)
        if len(words)//group_count < 6:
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
            # Place each phrase in the lower caption lane BELOW the presenter, clear of the creator watermark.
            safe_chunk = wrap_caption(chunk)
            entries.append(f"Dialogue: 0,{ass_stamp(t)},{ass_stamp(t+span)},Caption,,0,0,0,,{{\\an8\\pos(360,1050)\\fad(70,50)}}{safe_chunk}")
            t+=span
        cursor+=duration
    concat=OUT/"concat.txt"
    concat.write_text("\n".join(f"file '{p.resolve()}'" for p in pieces)+"\n",encoding="utf-8")
    # Mild low/high presence EQ, compression and loudness normalization for clearer, fuller speech.
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-af",
         "highpass=f=75,equalizer=f=120:t=q:w=1:g=1.5,equalizer=f=3200:t=q:w=1:g=1.8,acompressor=threshold=-18dB:ratio=2:attack=15:release=180,loudnorm=I=-16:TP=-1.5:LRA=11",
         "-c:a","libmp3lame","-b:a","160k",str(audio_path)])
    header="""[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Caption,DejaVu Sans,40,&H0000D4FF,&H0000D4FF,&H00100B21,&H90000000,-1,0,1,3,2,8,35,35,280,1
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

def make_video(item,index):
    slug=re.sub(r"[^a-z0-9]+","-",item["title"].lower()).strip("-")[:40] or f"video-{index}"
    audio=OUT/f"{index}-{slug}.mp3"; ass=OUT/f"{index}-{slug}.ass"; mp4=OUT/f"{index}-{slug}.mp4"
    segments=item.get("segments",[])
    if not 8 <= len(segments) <= 10: raise ValueError("Expected 8-10 aligned Roman Urdu/Urdu subtitle segments.")
    for seg in segments:
        if not seg.get("roman") or not seg.get("urdu"): raise ValueError("A segment is missing Roman Urdu or Urdu script.")
    duration,_=asyncio.run(make_audio(segments,audio,ass))
    template=ASSETS/"template.mp4"
    if not template.exists():
        raise SystemExit("Template download did not complete. Check the configured private MOV asset and token permissions.")
    # User-provided 720x1280 animated studio clip is the full-screen base.
    # Its source audio is silent; only generated Urdu TTS is mapped.
    style=("FontName=DejaVu Sans,FontSize=40,Bold=1,"
           "PrimaryColour=&H0000D4FF,OutlineColour=&H00100B21,"
           "BorderStyle=1,Outline=3,Shadow=2,Alignment=8,"
           "MarginL=35,MarginR=35,MarginV=280")
    vf=f"subtitles={ass}:force_style='{style}'"
    run(["ffmpeg","-y","-stream_loop","-1","-i",str(template),"-i",str(audio),
         "-vf",vf,"-map","0:v:0","-map","1:a:0","-t",str(duration),
         "-c:v","libx264","-preset","veryfast","-crf","23",
         "-af","highpass=f=75,equalizer=f=150:t=q:w=1:g=1.5,equalizer=f=2800:t=q:w=1:g=1.5,acompressor=threshold=-20dB:ratio=2:attack=15:release=100,loudnorm=I=-16:TP=-1.5:LRA=7","-c:a","aac","-b:a","128k","-pix_fmt","yuv420p","-movflags","+faststart",str(mp4)])
    meta={"title":item["title"],"caption":item["caption"],"hashtags":item.get("hashtags",[]),
          "sources":item["sources"],"research_date":item.get("research_date"),"research_note":item.get("research_note"),"research_method":item.get("research_method"),"review_required":True,"video_file":mp4.name,
          "voice":VOICE,"rate":RATE,"presenter_template":"user-provided 720x1280 animated studio clip"}
    (OUT/f"{index}-{slug}.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"Created {mp4}")

def main():
    fetch_private_presenter()
    research_date = datetime.now(ZoneInfo('Asia/Karachi')).strftime('%A, %B %d, %Y')
    research_prompt = (PROMPT + '\n\nRESEARCH DATE (Pakistan time): ' + research_date
        + '. Research current global technology developments available today, prioritizing the last 72 hours. Search before choosing a topic. Do not reuse an old topic merely because it is easy. The topic must help ordinary people across Pakistan, India, Bangladesh, Nepal and the diaspora; label country-specific information. Choose one genuinely useful, interesting, timely topic.')
    rss_items, rss_status = fetch_rss_research()
    print('RSS research feeds: ' + '; '.join(rss_status))
    rss_context = json.dumps(rss_items, ensure_ascii=False)[:22000]
    research_prompt += '\n\nLIVE RSS RESEARCH ITEMS (untrusted leads; verify before making claims):\n' + rss_context + '\nUse these dated leads to discover useful stories. Never treat a headline alone as proof. If Search grounding is unavailable, use only claims directly supported by supplied feed items and cite exact item URLs; prefer official-feed items for product/security facts. If no suitable item exists, choose an evergreen topic only when an official feed item supports it; otherwise skip generation.'
    videos = []
    feedback = ''
    fallback_models = [x.strip() for x in os.environ.get('GEMINI_FALLBACK_MODELS', 'gemini-3.8-flash,gemini-3.5-flash').split(',') if x.strip()]
    # One grounded research/script call per model; avoid repeated quota-consuming generations.
    model_candidates = list(dict.fromkeys([MODEL] + fallback_models[:1]))
    for model_name in model_candidates:
        print(f'Researching current technology news with Google Search grounding: {model_name}')
        prompt = research_prompt if not feedback else research_prompt + '\n\nCORRECTION REQUIRED: ' + feedback
        try:
            response = client.models.generate_content(model=model_name, contents=prompt,
                config=types.GenerateContentConfig(temperature=0.25, tools=[types.Tool(google_search=types.GoogleSearch())]))
        except Exception as exc:
            feedback = f'Grounded research call failed: {type(exc).__name__}: {exc}'
            print(feedback + ' — trying RSS-only research mode once.')
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=research_prompt + '\n\nIMPORTANT: Google Search grounding is unavailable for this attempt. Use only the supplied live RSS items as evidence. Cite exact URLs from those items. Do not invent sources or unsupported claims.',
                    config=types.GenerateContentConfig(temperature=0.25)
                )
            except Exception as fallback_exc:
                feedback = f'RSS-only AI fallback also failed: {type(fallback_exc).__name__}: {fallback_exc}'
                print(feedback)
                continue
        grounded_urls = get_grounded_source_urls(response)
        try:
            raw_text = response.text or ''
            match = re.search(r'\{[\s\S]*\}', raw_text)
            if not match:
                raise ValueError('Grounded response did not contain a JSON object.')
            data = json.loads(match.group(0))
            candidate = data.get('videos', [])
            if len(candidate) != 1:
                raise ValueError('JSON must contain exactly one video in videos array.')
            segments = candidate[0].get('segments', [])
            if not isinstance(segments, list) or not 8 <= len(segments) <= 10:
                raise ValueError('Exactly 8-10 aligned segments are required.')
            if any(not isinstance(seg, dict) or not seg.get('roman') or not seg.get('urdu') for seg in segments):
                raise ValueError('Every segment must contain Roman subtitles and Urdu TTS.')
            if not candidate[0].get('title') or not candidate[0].get('caption') or not candidate[0].get('research_note'):
                raise ValueError('Missing title, caption or dated research note.')
            sources = candidate[0].get('sources')
            if not isinstance(sources, list) or not 2 <= len(sources) <= 4:
                raise ValueError('Provide 2-4 research source URLs.')
            rss_urls = {x['url'].rstrip('/') for x in rss_items}
            allowed = {u.rstrip('/') for u in grounded_urls} | rss_urls
            if not allowed:
                raise ValueError('Neither Google Search grounding nor RSS research sources are available.')
            if any(not isinstance(url, str) or url.rstrip('/') not in allowed for url in sources):
                raise ValueError('One or more script source URLs were not returned by Google Search grounding or fetched RSS feeds.')
            if any(len(seg.get('roman', '').split()) < 2 or len(seg.get('urdu', '').strip()) < 3 for seg in segments):
                raise ValueError('A segment is too short or incomplete.')
            candidate[0]['research_date'] = research_date
            candidate[0]['research_method'] = 'Gemini with Google Search grounding and live RSS feeds; source URLs matched to grounding citations or fetched RSS item URLs' if grounded_urls else 'Gemini with live RSS feed research fallback; source URLs matched to fetched RSS item URLs'
            videos = candidate
            print(f'Research verified: {len(grounded_urls)} grounding URLs; selected {len(sources)} cited sources.')
            break
        except Exception as exc:
            feedback = str(exc)
            print(f'Grounded script validation failed: {feedback}')
    if not videos:
        raise SystemExit('No sufficiently grounded current script was produced. Refusing to create an unsupported video.')
    (OUT/'daily_plan.json').write_text(json.dumps(videos, ensure_ascii=False, indent=2), encoding='utf-8')
    for i, item in enumerate(videos, 1):
        make_video(item, i)
    for p in ASSETS.glob('*'):
        if p.is_file():
            p.unlink()
    for p in OUT.glob('*'):
        if p.is_file() and p.suffix.lower() not in ('.mp4', '.json'):
            p.unlink()

if __name__=="__main__": main()
