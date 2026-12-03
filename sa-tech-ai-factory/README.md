# SA Tech AI Factory

Free-first starter for generating two Roman Urdu technology-awareness short videos per run.

## Current verified implementation
- Gemini API generates two structured video scripts and proposed source URLs.
- Microsoft Edge online TTS endpoint via `edge-tts` generates Urdu voice.
- Pillow + FFmpeg render vertical videos with Roman Urdu subtitles.
- GitHub Actions runs daily and provides MP4 + JSON metadata as downloadable artifacts.
- Artifact retention is set to **1 day**; only MP4 and JSON deliverables are uploaded. Temporary voice parts, subtitle files, background images and render intermediates are not uploaded.

## Important limitations — read honestly
- This project currently **generates videos only**. It does NOT publish to Facebook, Instagram, YouTube or TikTok.
- The AI-generated source URLs are leads, not proof. The current code does not independently open and fact-check those sources. Therefore public auto-publishing must remain OFF until source verification and risk checks are implemented.
- The current workflow does not download the anime presenter from private storage. The `assets/` folder is empty; without a presenter clip, the renderer uses a designed static background.
- The existing GitHub repository is **public**. Never upload private anime videos, personal footage, API keys, OAuth tokens or passwords here.
- `edge-tts` relies on an online service and is not a guaranteed unlimited or permanent free TTS contract.
- GitHub Actions quotas, Gemini free limits, service availability and scheduled-run timing can change. Rs. 0 cannot be guaranteed indefinitely.

## Setup
1. Add `GEMINI_API_KEY` under GitHub repository Settings → Secrets and variables → Actions.
2. Run Actions → SA Tech AI Factory → Run workflow.
3. Download the generated MP4 artifact within one day.

## Schedule
Daily at 08:00 UTC (13:00 Pakistan time). GitHub may delay scheduled runs.

## Next required stages
1. Store anime presenter clips privately (for example, a private Cloudflare R2 bucket) and fetch them at runtime.
2. Add independent source verification and a strict low-risk publishing gate.
3. Integrate official YouTube and Meta publishing APIs after account authorization.
4. TikTok remains manual unless approved Content Posting API access is available.


## Private anime presenter storage
1. Create a Cloudflare R2 Standard bucket and keep it private.
2. Upload the anime presenter clip as `presenter/desk.mp4`.
3. Create an R2 API token limited to Object Read for this bucket.
4. Add GitHub Actions secrets: `R2_ACCOUNT_ID`, `R2_BUCKET`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`.
5. Never upload the clip or credentials to this public repository. The workflow downloads it into temporary runner storage and removes it after rendering.
