# Narrated video demo

[Download MP4](https://github.com/MichaelMarkieta/trino-openmetadata-example/releases/download/v0.1.0/trino-openmetadata-demo-voiceover.mp4) ·
[Download complete package](https://github.com/MichaelMarkieta/trino-openmetadata-example/releases/download/v0.1.0/youtube-upload-package-voiceover.zip)

Extract the complete package and open `index.html` to watch locally. Finished
media is distributed through GitHub Releases and is not included in a Git clone.

4:29 · 1920×1080 · 30 fps · English AI-generated narration and visible captions.

The narration uses the stock Kokoro Heart voice (American English). All 37 speech
segments fit inside their corresponding scenes. There is no background music.
The original video stream is preserved; only the audio track was replaced.

- `trino-openmetadata-demo-voiceover.mp4`: finished H.264 video with 48 kHz stereo AAC narration.
- `narration.en.wav`: separate 48 kHz stereo, 16-bit PCM audio master.
- `captions.en.srt`: timed subtitles matching the spoken script. The original concise captions remain visible in the video.
- `transcript.md`: readable narration script.
- `thumbnail.png` and `youtube-description.txt`: YouTube thumbnail, suggested title, description and chapter timestamps.
- `video-info.json` and `narration-timing.json`: export verification, audio levels and exact narration timing.
- `recording-evidence.json`: scenario results from the original recording.

The export was fully decoded, and its H.264 stream hash matches the original.
Chromium playback checks confirmed advancing video and non-silent audio at four
points across the timeline; see `playback-verification.json`.
Measured loudness is −16.09 LUFS, with a true peak of −4.19 dBTP.
This recording covers the original MySQL/PostgreSQL use case, before the CSV/Hop
extension. It has not been uploaded to YouTube.

See `UPLOAD.txt` for upload steps. To regenerate from the original MP4, run
`npm run narrate` in the parent `demo` directory.

Speech generation: [Kokoro JS](https://github.com/hexgrad/kokoro/tree/main/kokoro.js)
1.2.1; [Kokoro 82M ONNX model](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX),
q8, CPU; stock voice `af_heart`. Product-name pronunciation and written amounts
are expanded for speech in the generation script.
