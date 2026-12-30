# बिहानको खबर

A local Nepali morning bulletin. One story for voice auditions. Five independently checked candidates are required for the daily draft. No YouTube client, public posting or active scheduler is included.

## Listen first

Open [the short recording](example/01.wav). The example uses Piper Chitwan in Nepali at a slightly slower reading pace. It is an archive sample for listening, dated 30 December 2026. The two reports [The Kathmandu Post](https://kathmandupost.com/cricket/2026/12/29/a-dream-debut-for-teenager-vishal-kshetri-in-jay-trophy) and [cricnepal](https://www.cricnepal.com/day-1-vishal-kshetri-takes-6-fer-on-jay-trophy-debut) agree on the six wickets, Sharki’s 51 and Army’s 241. They disagree on Kshetri’s age, which is omitted. One report only displays a date and an update time, so this archive sample uses manual checks. A live story needs unambiguous publication times.

## Mac quick start

Use Python 3.11 or newer, Node 20 or newer, and FFmpeg with ffprobe and libx264. On macOS install missing tools using Homebrew. Install [Noto Sans Devanagari](https://fonts.google.com/noto/specimen/Noto+Sans+Devanagari) in Font Book for consistent shaping. Kohinoor Devanagari is also supported.

From this directory run

```sh
python3 -m venv .venv
source .venv/bin/activate
npm ci
python run.py check
python -m unittest -v
python run.py demo
```

The demo uses the bundled recording. It runs offline once installed. Open the printed review.html path. Click any sentence to replay it. Check the headline, the score and each source link. The same directory contains the video, audio, PNG, SRT, a file manifest and measured loudness.

## Audition one voice at a time

The `sample` command uses the same short script for every provider. It generates one story and never runs live news discovery. Keep keys in the environment, outside the repository. There is no .env loader. External providers receive the Nepali script. Their usage may incur charges.

### ElevenLabs

Pick a voice you have permission to use, preferably one with a native Nepali accent. Copy its ID from your voice library. In Mac Terminal with zsh, use hidden input for the key.

```sh
export NEWS_VOICE=elevenlabs
export ELEVENLABS_MODEL=eleven_v3
read "ELEVENLABS_VOICE_ID?Voice ID: "
export ELEVENLABS_VOICE_ID
read -s "ELEVENLABS_API_KEY?ElevenLabs API key: "
echo
export ELEVENLABS_API_KEY
python run.py sample
```

The default uses [v3 speech with character timestamps](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps) and language code `ne`. Optional `ELEVENLABS_MODEL=eleven_v4` selects the [dialogue endpoint](https://elevenlabs.io/docs/api-reference/text-to-dialogue/convert-with-timestamps) with one speaker if your account supports it. Verify [model availability](https://elevenlabs.io/docs/overview/models/) for your plan. Live provider access is untested here. The tests use a mocked response. Never enter an API key into a Git commit or message.

### Piper on the CPU

```sh
export NEWS_VOICE=piper
python -m pip install -r requirements-piper.txt
python run.py download-voice
python run.py sample
```

This downloads the [Chitwan medium model](https://huggingface.co/rhasspy/piper-voices/tree/main/ne/ne_NP/chitwan/medium) and config, verifies their SHA-256 digests, then runs locally. The model card lists a CC0 dataset. The model and engine are separate downloads. The demo recording was made with Piper 1.9.3. Synthesis can vary slightly across runs.

### Azure Speech

Set NEWS_VOICE=azure, AZURE_SPEECH_REGION and AZURE_SPEECH_KEY in your shell. Choose AZURE_VOICE from [Microsoft's Nepali voices](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=tts), either ne-NP-HemkalaNeural or ne-NP-SagarNeural. Use `python run.py sample`. This integration has not been tried against a live account. Its captions use estimated sentence timings.

## Decide on the reader

[NepTTS-Bench, Table I](https://arxiv.org/pdf/2611.03718) reports means of 3.55 for TingTing Asmita, 3.50 for Piper, 3.47 for ElevenLabs v3 and 3.47 for TingTing Subina. Their uncertainty intervals overlap. The study covers sentence reading. It does not establish a winner for news or identify our exact Chitwan configuration as the tested voice. The [TingTing catalog](https://www.tingting.io/experience-center) spells the name Ashmita. Its [developer documentation](https://www.tingting.io/for-developers) centers on calls and campaigns. Confirm an audio export API and broadcast rights before integrating it. Confirm relevant provider terms before any commercial use.

Have a native listener replay the sentences without seeing the provider name. Score pronunciation, pace, accent and listening comfort separately from 1 to 5. Reject any changed fact. Listen particularly to जय ट्रफी, क्षेत्री, भीम सार्की, एकाउन्न and दुई सय एकचालीस. Test place names, dates and rupee amounts before production. Review estimated captions by ear.

After the chosen `sample` has been played and checked, keep the same environment settings and run `python run.py approve-voice`. This records the local voice configuration and file hashes only. A change of provider, model or voice requires another audition. It never authorizes publication.

## Daily draft

Set OPENAI_API_KEY through your shell or secret manager. The model defaults to gpt-5.4 and can be changed using OPENAI_MODEL to a compatible [Responses API web search model](https://developers.openai.com/api/docs/guides/tools-web-search). This online stage has been tested with simulated responses only.

| Command | Result |
| --- | --- |
| `python run.py prepare` | Research and fact checks for today's Nepal edition after 06:00, without speech |
| `python run.py render` | Render today's unchanged checked copy with the approved voice |
| `python run.py daily` | Prepare and render a private draft, resuming completed work |
| `python morning.py` | Optional foreground process. Starts daily at 06:00 Asia/Kathmandu, 00:15 UTC. Ctrl-C stops it |

Use an awake machine and a persistent NEWS_OUT directory (default out). The scheduler accepts a start through 06:29 Nepal time. The time is the start of research. An edition takes additional time to finish. No background job is installed.

1. Research up to eight distinct candidates. Rank public impact, urgency, breadth and evidence across Nepali and English sources, including provincial coverage. Save the candidate data and retrieval links.
2. Require at least two publisher groups and reporting origins per claim. Deduplicate known sister outlets and wire aliases. Each claim needs a report in the past 24 hours. Supporting evidence must be no more than 72 hours old. Reject post-cutoff and ambiguous publication times.
3. Search afresh for each qualifying candidate. Require source links for every claim in both passes. Hold the edition below five. The second search uses the same model. Neither a URL nor agreement between reports proves correctness. A human editor must check dates, place names, numbers, primary records and relevant opposing accounts. Never publish unresolved or misleading allegations.
4. Inspect leads.json, audit files and desk.json inside the dated directory. Do not hand-edit checked.json. If a material correction is needed, archive the dated directory outside out and repeat the checks. Review low coverage and misleading syndication manually.
5. Cards are typeset before speech. Cricket has a symbolic illustration. Other topics use a numbered graphic unless a matching licensed PNG is available. Speech is cached by text and voice. Incomplete external speech calls leave a pending file. Inspect provider usage before removing that marker to retry. The default MAX_TTS_CHARS is 2600 uncached characters per run. Actual charges depend on provider usage.
6. Measure sentence boundaries, normalize speech toward −16 LUFS, append a short pause and encode at 1080p with selectable captions. Validate the full decode, duration, audio level and hashes. Open review.html to inspect the local draft. There is no upload command.

The output lock is for one machine. Keep the job on a single worker. The caches have no automatic expiry. Archive or delete old local drafts according to your retention needs. Live operations still require monitoring, source access, a corrections policy, editorial ownership and native listening tests.
