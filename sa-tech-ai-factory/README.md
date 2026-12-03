# SA Tech AI Factory

A free-first automation starter for generating two Roman Urdu tech-awareness short videos per daily run.

## Current scope
- Gemini API generates two structured scripts and source URLs.
- Google TTS (gTTS, Urdu) creates voiceovers without a paid TTS subscription.
- Pillow + FFmpeg render vertical 1080x1920 captioned videos.
- GitHub Actions runs on a schedule and saves MP4 files as downloadable workflow artifacts.

## Important limitations
- This starter does **not** publish to social platforms yet.
- Public posting needs separate official platform app setup, permissions, tokens and (for Instagram) publicly reachable media URLs.
- Do not add API keys to source files. Add them as GitHub Actions repository secrets.
- Free API quotas and service availability can change. gTTS is an unofficial client of Google Translate TTS and is not a guaranteed production SLA.
- AI-provided sources are leads, not proof. Review sources and claims before enabling public auto-publishing.

## Setup
1. In GitHub, open repository Settings → Secrets and variables → Actions.
2. Add secret `GEMINI_API_KEY` with a Google AI Studio API key.
3. Open Actions → `SA Tech AI Factory` → Run workflow to test.
4. Download the `sa-tech-videos` artifact from the completed run.

## Schedule
The workflow runs daily at 08:00 UTC (13:00 Pakistan time) and can also be started manually. GitHub scheduled jobs may start late during busy periods.

## Next integration stages
1. Persist media to a public HTTPS media host.
2. Connect YouTube Data API.
3. Connect Meta Instagram Graph API + Facebook Pages API.
4. Add TikTok only through its approved Content Posting API or official scheduler workflow.
