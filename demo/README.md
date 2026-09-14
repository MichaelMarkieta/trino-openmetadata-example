# Video demo

[MP4 with English voiceover](https://github.com/MichaelMarkieta/trino-openmetadata-example/releases/download/v0.1.0/trino-openmetadata-demo-voiceover.mp4) ·
[Narrated YouTube upload package](https://github.com/MichaelMarkieta/trino-openmetadata-example/releases/download/v0.1.0/youtube-upload-package-voiceover.zip)

The narrated edition adds an English stock AI voice, synchronized to all 37
caption segments. It includes a separate WAV audio master and spoken subtitles.
The original silent edition is also available below.

[Download the silent MP4](https://github.com/MichaelMarkieta/trino-openmetadata-example/releases/download/v0.1.0/trino-openmetadata-demo.mp4) ·
[Silent YouTube upload package](https://github.com/MichaelMarkieta/trino-openmetadata-example/releases/download/v0.1.0/youtube-upload-package.zip)

Finished MP4/WAV/ZIP files are hosted in the
[GitHub release](https://github.com/MichaelMarkieta/trino-openmetadata-example/releases/tag/v0.1.0)
and excluded from Git history. Download and extract either upload package, then
open its `index.html` to watch locally. To use the players in a cloned repository,
place the silent MP4 in `demo/` and the narrated MP4 in `demo/voiceover/`.

These recordings cover the original MySQL/PostgreSQL gross-revenue use case.
The later [CSV and Apache Hop extension](../docs/csv-batch.md) is documented with
screenshots and runnable examples; it is not included in these recordings.

Duration: **4:29**. The export was fully decoded and played in Chromium; subtitle
timings and the package archive were verified. The lab was restored to baseline.

The finished package contains:

- `trino-openmetadata-demo.mp4`: 1920×1080, 30 fps, H.264 MP4 with burned-in English captions and a silent AAC track. No voiceover or music.
- `captions.en.srt`: separate timed subtitles for upload or editing.
- `thumbnail.png`: a 1280×720 title thumbnail.
- `youtube-description.txt`: suggested title, description, and chapter timestamps.
- `transcript.md`: the caption script.
- `recording-evidence.json`: results collected during this recording.
- `video-info.json`: export properties and decode verification.

The video combines a recording of the running OpenMetadata browser interface with
title/architecture cards and fresh CLI output. Long workflow waits are cut out.
The recording uses synthetic fixture data and finishes at the passing baseline.
It has not been uploaded to YouTube.

## Recreate the video

The lab must be running and pass `python3 lab.py verify --state baseline` first.
Recording runs `new-order`, `refresh`, `break-quality`, and `demo`, which reset and
modify this lab's synthetic source rows. It preserves Docker volumes.

```bash
cd demo
npm install
npx playwright install --with-deps chromium
npm run record
npm run render
npm run narrate
```

If the finished silent MP4 already exists, `npm run narrate` alone creates the
narrated copy without running or modifying the lab. Edit `narration.en.json` to
change the spoken script. Speech is generated locally using
[Kokoro JS](https://github.com/hexgrad/kokoro/tree/main/kokoro.js), the `af_heart`
stock voice, and the quantized Kokoro 82M model. The first run downloads the model;
later runs reuse the model and cached speech clips. The finished video keeps the
original H.264 video stream and replaces its silent track with 48 kHz stereo AAC
narration. Audio is normalized to approximately −16 LUFS.

An existing Chromium executable can be selected with `DEMO_CHROMIUM`.
Tool downloads, raw video, selected scene timings, screenshots, and workflow logs
are stored under `../.runtime/video-captures/`. Browser login is excluded from the
edited scenes. Only the final package should be shared; runtime files are local
working material.

The MP4 uses the container and video codec in YouTube's
[recommended upload settings](https://support.google.com/youtube/answer/1722171?hl=en).
The description provides chapter timestamps beginning at 00:00 with chapters at
least ten seconds long, following the
[chapter guidelines](https://support.google.com/youtube/answer/9884579?hl=en).
