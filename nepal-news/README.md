# Bihani operator guide

## What you need

| Task | Set up once |
| --- | --- |
| Play the archived example | No accounts. Open [demo.mp4](assets/demo.mp4). |
| Get ten researched scripts | [OpenAI API key](https://platform.openai.com/api-keys) with API billing and a model that supports Responses web search. The default is gpt-5.4. |
| Generate Nepali audio | [ElevenLabs API key](https://elevenlabs.io/app/developers/api-keys) with credits and Text to Speech access for Eleven v3. Get the voice ID from My Voices → … → Copy voice ID. |
| Use ElevenLabs web recordings | Export one MP3 per script. The manual option does not send a speech request. |
| Upload a reviewed draft privately | Your [channel ID](https://www.youtube.com/account_advanced), a Google OAuth Desktop app JSON file, and one Google sign-in for that channel. |
| Run every morning in Nepal | Enable the daily switch and keep Bihani running on an awake Mac. An optional background job is described below. |

No separate image API, stock footage or Google account is needed for local generation. Search, model tokens and speech may incur charges. Start with a small provider spending limit and test the reader once.

## Installation

Unzip the whole project. If you want the optional background job, put the folder in your home directory before the first run. Avoid installing into a cloud-sync directory. For the default Downloads location, run

```sh
/bin/zsh -f "$HOME/Downloads/Bihani/Start.command"
```

If Finder added a suffix, type `/bin/zsh -f ` in Terminal, drag Start.command into Terminal and press Return. You can also run it from any cloned copy. The launcher checks for Python 3.11+ with venv, Node.js 20+ with npm, and FFmpeg with ffprobe and libx264. It offers to install missing tools with Homebrew. If Homebrew is missing, follow [brew.sh](https://brew.sh/) or install the tools separately. Python dependencies go into nepal-news/.venv and the renderer goes into nepal-news/node_modules. The first launch needs internet access.

The dashboard listens only on 127.0.0.1. Keep its Terminal window open. If the browser does not open, visit [the local dashboard](http://127.0.0.1:8745/). Use only on a trusted, single-user machine. Do not expose its port to the internet. Closing the browser tab leaves the app running. Ctrl-C in Terminal stops it.

## Credentials

Use Settings on the local page. On macOS, the application uses the login Keychain, service io.bihani.news, for API keys, Google client data and tokens. Accept the expected macOS Keychain prompt for your local Python environment. Non-secret preferences are stored in ~/.bihani/settings.json. Blank key fields keep saved values. Changing the Google client or channel invalidates the saved token. Forget credentials clears the local app credentials and turns off the timer. It does not revoke the provider’s grants, remove environmental settings or delete prior videos. Revoke any exposed key at the provider.

On Linux, pasted keys only persist in the running process. The optional variables OPENAI_API_KEY, ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID, YOUTUBE_CHANNEL_ID, OPENAI_MODEL, BIHANI_HOME and BIHANI_PORT support local development. Existing local settings and Keychain entries take precedence. No .env file is read. Never put credentials in source code, shell history or Git. Store the original Google JSON independently in a private location outside the project.

## Generate and review

1. In **Voice test**, replay the supplied archive sample and try **Test ElevenLabs voice** with one script. The default uses [Eleven v3 with timestamps](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps) in Nepali. The v4 option uses the [dialogue endpoint](https://elevenlabs.io/docs/api-reference/text-to-dialogue/convert-with-timestamps) with a single speaker. Check access and usage terms with your provider. To compare an MP3 you already have, choose **Use downloaded MP3 files** in this tab.
2. In **Current edition**, choose **Generate bulletin** to research and render. Alternatively choose **Prepare scripts only** to review before spending speech credits. After preparation, **Build with ElevenLabs** uses that exact checked copy.
3. For manual speech, copy each script into the [ElevenLabs editor](https://elevenlabs.io/app/speech-synthesis/text-to-speech). Export a single MP3 per story. Open **Use downloaded MP3 files**, match the numbered recordings and choose **Build with recordings**. Each file must be under 12 MB and last 2–80 seconds. Check the narration yourself. This mode estimates sentence boundaries and does not transcribe or verify your recordings.
4. Use **Play story** and **Sources & checks**. Open original reporting for every number and quote. Verify Nepali and Gregorian dates, local names, units, attribution and whether an action was proposed or completed. Check regional representation, missing viewpoints, unresolved allegations and changed circumstances. The accent and delivery still require a native listener. Re-run research or hold the video if details are wrong.
5. Download the MP4, SRT or source notes. The video includes selectable Nepali captions and a static illustrated card per story. The local directory includes a standalone review page, original timing, WAVs, source links, a metadata file for full editions and a SHA-256 manifest.

### Research and failure handling

An edition aims for ten stories: seven national, one international, one technology (or science, health, business and culture) and one sport. The mix, publishers and limits are set in `SECTIONS`, `TARGET` and `MINIMUM` at the top of desk.py. If a section has no qualifying story, a national story takes the slot. An edition with seven to nine stories is still produced. Fewer than seven is held.

The edition date is determined by the latest 06:00 cutoff in Asia/Kathmandu. Before that time a manual run uses the preceding edition.

**Reading publishers directly.** Bihani first reads the sites listed in `SOURCES` in newsroom.py. It uses a site's feed, and its front page when there is no feed or the feed is short. It opens each article from the last 48 hours and keeps its text and publish time on this Mac for checking. It follows robots.txt and does not work around blocks. Articles without a publish date are not used. A page that prints only a day is marked "date only". The model then groups reports of the same event, writes each story from at least two independent articles, and a second pass checks dates, numbers, names and attribution against the article text. Code checks quotes, numbers and copied text and sends any problem back for one correction. Yesterday's headlines are skipped unless there is a major development.

**Web search as the backup.** Any slot still open is filled by web search. Each section searches its own list of publishers. [Web search documentation](https://developers.openai.com/api/docs/guides/tools-web-search) describes the domain filter and source trace. Search may miss pages or reporting, and some publishers block automated search. National runs up to four search rounds and the others up to two.

One site failing does not stop the others. The dashboard lists publishers that could not be read. If a site changes its design, edit its entry in `SOURCES`.

Each claim needs two publisher groups and distinct declared reporting origins. The validator rejects duplicate URLs, known sister outlets counted as independent, repeated wire aliases, unknown origins and timezone-free or post-cutoff timestamps. Each claim needs a source within 24 hours and none older than 72 hours. A separate web search reviews every eligible candidate against its sources. Links must appear in both retrieval traces. The reader writes numbers and units as Nepali words. Text that cannot fit its banner is rejected before the fact check.

This is automated screening. The second pass uses the same model, and evidence, timestamps and source independence can be misidentified. A URL in the trace cannot prove a statement true. Editorial review remains essential. Consult the candidate rejection reasons when fewer than seven qualify. **Research again** starts a paid fresh search. The previous complete edition remains available if the new search falls short. If no qualifying bulletin exists, the player shows the labeled archive example. Samples cannot be uploaded.

A typical edition uses about 20 to 35 text-only requests, plus web searches for any open slots. MAX_EDITING_CALLS stops text-only requests at 70 and MAX_RESEARCH_CALLS stops web searches at 40. Rate limits, outages and dropped connections are retried, and a garbled reply is requested once more. Successful responses and narration are cached locally, so a repeated run resumes. A narration request whose reply is lost is repeated once, which may charge that script twice. Unchanged scripts, model and voice reuse existing audio. MAX_TTS_CHARS defaults to 5000 uncached characters per run. Set provider-side billing limits separately. Banners are laid out before speech. The renderer targets −16 LUFS, verifies audio/video duration, checks for clipping and decodes the assembled MP4.

## YouTube setup

1. Sign in to [Google Cloud](https://console.cloud.google.com/), create or select a project and [enable YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com).
2. Configure Google Auth Platform branding and audience. For an external app in testing, add the channel owner's Google account as a test user. Allow the youtube.upload and youtube.readonly scopes.
3. Create a [Desktop app OAuth client](https://console.cloud.google.com/auth/clients). Download its JSON. Do not use a service account, API key or web app client.
4. In **Settings → YouTube connection**, add the UC channel ID and select the JSON file. Save settings. Click **Connect YouTube**. Sign in to Google in the opened browser, select the intended channel and grant access. The app checks the authenticated channel against the configured ID. Reconnect if the token expires or access changes.
5. After reviewing the current bulletin, choose **Review private upload**. Check the title, description, source links, video and channel. Tick the confirmation box and choose **Upload privately**. A resumable upload explicitly sets private visibility, disables subscriber notifications and flags AI content. Google processes the video separately. Check playback, rights, audience and disclosure in YouTube Studio. Add the reviewed SRT separately if needed. Only the channel owner can decide on public release in Studio.

The app accepts one upload attempt per channel and edition after verification. Receipts live in ~/.bihani/receipts. A lost connection can leave an uncertain result. Inspect Studio for the exact date first. An upload that never opened a session leaves no receipt and can be retried. If the video is absent and Google confirms the request failed, archive that specific receipt before trying again. Never delete all receipts. [OAuth for desktop apps](https://developers.google.com/identity/protocols/oauth2/native-app) · [YouTube uploads](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert) · [Video status](https://developers.google.com/youtube/data/reference/rest/v3/videos).

## Daily operation

The timer is off initially. With both keys and a tested voice saved, enable the daily switch. The job starts around 06:00 Nepal time, equivalent to 00:15 UTC. This is a start time, and research can take half an hour or more. A Mac that wakes late still runs the edition until 12:00 Nepal time. A failed run is retried up to twice, at least 20 minutes apart, and continues from its saved progress. A held edition is not retried automatically. The dashboard permits a manual retry.

When **Send the daily bulletin to YouTube** is on and a channel is connected, the finished video is uploaded as private. It is never made public by this app. Watch it, check the sources, then publish it in YouTube Studio. If the upload fails, the video stays on the Mac.

Google signs out apps whose OAuth audience is in Testing after seven days, which stops daily uploads until you reconnect. Set the app's publishing status to In production to avoid this. Videos uploaded through an unaudited API project stay locked as private. Request a [compliance audit](https://support.google.com/youtube/contact/yt_api_form) before relying on public release.

To start a draft when Terminal is closed, move the project to a stable folder under your home directory before setup, run the launcher there once and save settings. In Terminal from the nepal-news subfolder run

```sh
.venv/bin/python clock.py install
```

The optional macOS LaunchAgent checks the clock every three minutes when you are signed in. It shares the dashboard's daily lock. Keep the computer awake, signed in, online and able to access Keychain. Disable the switch to pause. To remove the LaunchAgent run `.venv/bin/python clock.py uninstall` before moving the project.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| HTTP 402 from ElevenLabs | Check [available credits](https://elevenlabs.io/app/subscription) and the key’s credit limit. [Free API accounts cannot use Voice Library voices](https://elevenlabs.io/pricing/api). Try the MP3 workflow if the web editor works. |
| HTTP 401 or 403 | Check the provider shown, key, endpoint permission, model and voice access. No need to share the key. |
| Research held | Inspect the rejected stories and dated research folder. Research again starts a new attempt. |
| Speech request interrupted | Check the provider request log before removing the specific pending marker named in the error. Retry only if you accept any additional charge. |
| Wrong channel | Choose Reconnect YouTube and select the intended channel, including the correct Brand Account. |
| Port already in use | Stop the previous Terminal process or set BIHANI_PORT to an unused port before launching. |
| A video is missing | Open ~/.bihani/editions in Finder using Go → Go to Folder. Each date holds versions. Samples are separate. |

## Developer notes

After installation, run from nepal-news

```sh
.venv/bin/python -m unittest -v
BIHANI_INTEGRATION=1 .venv/bin/python -m unittest -v
.venv/bin/python pipeline.py demo
.venv/bin/python pipeline.py generate
.venv/bin/python pipeline.py daily
```

The first two commands run offline tests. Integration mode encodes ten temporary fixture clips, checks retries and simulates the private YouTube upload. The third command rebuilds the offline example. The last two use your saved credentials and can incur charges. `daily` also uploads privately when that switch is on. Other pipeline.py tasks include prepare, render, audition, fresh and connect. Use studio.py for the web app. The earlier run.py and morning.py utilities are retained for compatibility, with their own out directory. Do not run both scheduling systems.

This is a single-computer application. Assets include original symbolic illustrations and the bundled [Noto font license](assets/Noto-COPYRIGHT.txt). The [archive example](example/edition.json) uses the Piper Chitwan voice. The reports agree on the innings figures and differ on the player's age, so the age is omitted. The example is manually dated and does not stand in for a live verification run.
