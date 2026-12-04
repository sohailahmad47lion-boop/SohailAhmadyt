# SA Tech AI Factory

Free-first starter for generating one Roman Urdu technology-awareness short video per day.

## Current implementation
- Gemini API generates one structured short-video script and proposed source URLs.
- Microsoft Edge online TTS via `edge-tts` generates Urdu voice.
- Pillow + FFmpeg render vertical videos with larger Roman Urdu subtitles, a compact visual guide, and tighter Urdu TTS pacing.
- GitHub Actions runs daily and uploads MP4 + JSON metadata as artifacts.
- Artifacts are retained for 1 day; intermediate voice, subtitle, image and render files are not uploaded.
- The user's 26.67-second animated studio template is fetched at runtime from the private repository as `copy_EC449662-31D1-4C0C-A884-4A1D050084B0.mov`; the workflow loops it to match the generated Urdu narration. Yellow Roman Urdu caption phrases appear in the empty upper grid area. The original clip audio is discarded and only generated Urdu TTS is used.

## Required GitHub setup
1. In GitHub, create a **fine-grained personal access token** with access limited to `SA-Tech-Private-Assets` and **Contents: Read-only** permission. No write or admin permission is needed.
2. In the public project repository `SohailAhmadyt`, open Settings → Secrets and variables → Actions → New repository secret.
3. Name it `PRIVATE_ASSETS_TOKEN` and paste the token value there. Never paste it into code, issues, or chat.
4. Ensure `GEMINI_API_KEY` is also saved as an Actions secret.
5. Run Actions → SA Tech AI Factory → Run workflow.

## Important limitations
- This project currently generates videos only. It does NOT publish to Facebook, Instagram, YouTube or TikTok.
- AI-proposed source URLs are leads, not proof. The current code does not independently open and fact-check sources. Public auto-publishing must remain OFF until source verification and risk checks exist.
- The workflow now uses the already-uploaded file `copy_EC449662-31D1-4C0C-A884-4A1D050084B0.mov` at the root of the private assets repository. The existing green-screen presenter files remain as backup and are not deleted.
- `edge-tts` relies on an online service; it is not a guaranteed unlimited or permanent free TTS contract.
- GitHub Actions quotas, Gemini free limits, service availability and scheduled-run timing can change. Rs. 0 cannot be guaranteed indefinitely.
- The private presenter is downloaded to the temporary GitHub runner and removed after rendering. Generated MP4/JSON artifacts are retained for one day; intermediate files are cleaned.

## Schedule
Daily at 08:00 UTC (13:00 Pakistan time). GitHub may delay scheduled runs.
