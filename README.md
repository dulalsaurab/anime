# Bihani · बिहानको खबर

Create a ten-story Nepali morning bulletin on your Mac: seven national stories, one international, one technology and one sport. Review the reporting, listen to each story and download a captioned video. YouTube is optional and every upload is private.

## Start on a Mac

Open Terminal in this folder and run

```sh
/bin/zsh -f Start.command
```

The launcher checks Python, Node and FFmpeg, installs local dependencies and opens the dashboard at [127.0.0.1:8745](http://127.0.0.1:8745/). Keep Terminal open. Ctrl-C stops the app.

1. **Open Settings.** Add a funded OpenAI API key for research and your ElevenLabs key and voice ID for narration. Keep secrets on your computer. The starter ZIP has a preset voice ID, with no API keys.
2. **Test one voice.** Select Voice test. Use Test ElevenLabs voice or attach the recording you downloaded from the ElevenLabs website. The bundled Piper example is free to play.
3. **Generate a bulletin.** Select Current edition and Generate bulletin. Alternatively, prepare only the scripts, then read them and attach one MP3 per story. Each edition uses the latest 06:00 Kathmandu cutoff.
4. **Check the result.** Play each story, inspect sources, then download the MP4. A manual private YouTube upload and the morning timer are both optional.

[Full setup and troubleshooting](nepal-news/README.md) · [One-story preview](nepal-news/assets/demo.mp4)

Use the existing Git history for updates. The repository contains example media, code and tests. Keep downloaded credential files, generated work and provider tokens outside Git.

## Push this checkout over SSH

The starter archive contains a committed main branch. With your GitHub SSH key configured, run from the extracted project folder

```sh
git remote -v
git push -u origin main
```

The configured destination is git@github.com:dulalsaurab/anime.git. A normal push rejects conflicting remote history. No credentials are needed inside the project for Git.
