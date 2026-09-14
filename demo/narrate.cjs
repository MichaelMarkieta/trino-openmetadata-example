// Add locally generated stock-voice narration to the existing finished edit.
// Cached clips are keyed by their text, model, voice and speaking speed.
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {execFile} = require('node:child_process');
const {promisify} = require('node:util');
const {KokoroTTS} = require('kokoro-js');
const {env, StyleTextToSpeech2Model, AutoTokenizer, RawAudio} = require('@huggingface/transformers');
const ffmpeg = require('ffmpeg-static');
const ffprobe = require('ffprobe-static').path;
const exec = promisify(execFile);
const ROOT = path.resolve(__dirname, '..');
const CACHE = path.join(ROOT, '.runtime/video-captures/narration');
const OUT = path.join(__dirname, 'voiceover');
const MODEL = 'onnx-community/Kokoro-82M-v1.0-ONNX';
const VOICE = 'af_heart';
const SPEED = 1.03;
const RATE = 24000;
const readJSON = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const writeJSON = (file, data) => fs.writeFileSync(file, JSON.stringify(data, null, 2) + '\n');
const timestamp = text => text.split(/[:,]/).map(Number).reduce((n,v,i) => n + v * [3600,60,1,0.001][i], 0);
function srtTime(seconds) {
  const ms = Math.round(seconds * 1000);
  const pad = (n,width=2) => String(n).padStart(width,'0');
  return `${pad(Math.floor(ms/3600000))}:${pad(Math.floor(ms/60000)%60)}:${pad(Math.floor(ms/1000)%60)},${pad(ms%1000,3)}`;
}
function speak(text) {
  return text.replace(/OpenMetadata/g, 'Open Metadata')
    .replace(/PostgreSQL/g, 'Postgres Q L').replace(/MySQL/g, 'My S Q L')
    .replace(/\bSQL\b/g, 'S Q L').replace(/\bTrino\b/g, 'Tree-no')
    .replace(/MinIO/g, 'Min eye oh').replace(/lab\.py/g, 'lab dot pie')
    .replace(/\bIDs\b/g, 'eye dees').replace(/\bID\b/g, 'eye dee');
}
function trimEdges(samples) {
  // Retain 70 ms of quiet at both ends, and preserve all internal pauses.
  const threshold = 0.002;
  let first = samples.findIndex(x => Math.abs(x) > threshold);
  let last = samples.length - 1;
  while (last > first && Math.abs(samples[last]) <= threshold) --last;
  if (first < 0) throw new Error('Speech model returned silence.');
  first = Math.max(0, first - Math.round(0.07 * RATE));
  last = Math.min(samples.length, last + Math.round(0.07 * RATE));
  return samples.slice(first, last);
}
async function probe(file) {
  return JSON.parse((await exec(ffprobe, ['-v','error','-show_format','-show_streams','-of','json',file])).stdout);
}
async function ff(args) {
  return exec(ffmpeg, ['-hide_banner','-nostdin','-y', ...args], {maxBuffer:8*1024*1024});
}

(async () => {
  fs.mkdirSync(CACHE, {recursive:true});
  fs.mkdirSync(OUT, {recursive:true});
  env.cacheDir = path.join(ROOT, '.runtime/video-tools/models');
  const cues = fs.readFileSync(path.join(__dirname,'captions.en.srt'),'utf8').trim().split(/\n\s*\n/).map(block => {
    const [id, range, ...text] = block.split('\n');
    const [start,end] = range.split(' --> ').map(timestamp);
    return {id:Number(id), start, end, caption:text.join(' ')};
  });
  const script = readJSON(path.join(__dirname,'narration.en.json'));
  if (script.length !== cues.length) throw new Error('Narration and caption counts differ.');
  const source = path.join(__dirname,'trino-openmetadata-demo.mp4');
  const sourceInfo = await probe(source);
  const duration = Number(sourceInfo.format.duration);
  const timeline = new Float32Array(Math.round(duration * RATE));
  let tts;
  const segments = [];
  for (const [i,cue] of cues.entries()) {
    const text = speak(script[i]);
    const key = createHash('sha256').update(JSON.stringify({MODEL,VOICE,SPEED,text})).digest('hex').slice(0,16);
    const clip = path.join(CACHE, `${String(cue.id).padStart(2,'0')}-${key}.wav`);
    if (!fs.existsSync(clip)) {
      if (!tts) {
        console.log('Loading local speech model.');
        const model = await StyleTextToSpeech2Model.from_pretrained(MODEL, {
          dtype:'q8', device:'cpu', session_options:{intraOpNumThreads:2,interOpNumThreads:1},
        });
        const tokenizer = await AutoTokenizer.from_pretrained(MODEL);
        tts = new KokoroTTS(model, tokenizer);
      }
      const speech = await tts.generate(text, {voice:VOICE, speed:SPEED});
      await new RawAudio(trimEdges(speech.audio), RATE).save(clip);
    }
    const rawSeconds = Number((await probe(clip)).format.duration);
    const available = cue.end - cue.start - 0.36;
    const tempo = Math.max(1, rawSeconds / available);
    if (tempo > 1.3) throw new Error(`Cue ${cue.id} needs shorter narration: ${rawSeconds}s for ${available}s.`);
    const pcm = await exec(ffmpeg, ['-v','error','-i',clip,'-af',`atempo=${tempo.toFixed(8)}`,'-ar',String(RATE),'-ac','1','-f','f32le','pipe:1'], {encoding:'buffer',maxBuffer:8*1024*1024});
    const buffer = pcm.stdout;
    const samples = new Float32Array(buffer.buffer,buffer.byteOffset,buffer.length / 4);
    const start = Math.round((cue.start + 0.14) * RATE);
    const end = start + samples.length;
    if (end > Math.round((cue.end - 0.10) * RATE)) throw new Error(`Cue ${cue.id} overlaps its boundary.`);
    timeline.set(samples, start);
    segments.push({...cue, narration:script[i], synthesisText:text, startSeconds:start/RATE, endSeconds:end/RATE, rawSeconds, tempo});
    console.log(`Narration ${cue.id}/${cues.length}: ${(samples.length/RATE).toFixed(2)}s in ${(cue.end-cue.start).toFixed(2)}s; tempo ${tempo.toFixed(3)}`);
  }
  if (tts) await tts.model.dispose();
  const raw = path.join(CACHE,'aligned.wav');
  await new RawAudio(timeline, RATE).save(raw);
  const loudness = await ff(['-i',raw,'-af','loudnorm=I=-16:TP=-1.5:LRA=7:print_format=json','-f','null','-']);
  const measured = JSON.parse(loudness.stderr.match(/\{\s*"input_i"[\s\S]*?\}/)[0]);
  const filter = `loudnorm=I=-16:TP=-1.5:LRA=7:measured_I=${measured.input_i}:measured_TP=${measured.input_tp}:measured_LRA=${measured.input_lra}:measured_thresh=${measured.input_thresh}:offset=${measured.target_offset}:linear=true:print_format=json`;
  const wav = path.join(OUT,'narration.en.wav');
  await ff(['-loglevel','error','-i',raw,'-af',filter,'-ar','48000','-ac','2','-c:a','pcm_s16le',wav]);
  const output = path.join(OUT,'trino-openmetadata-demo-voiceover.mp4');
  await ff(['-loglevel','error','-i',source,'-i',wav,'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k','-t',String(duration),'-movflags','+faststart','-metadata','title=MySQL + PostgreSQL to Iceberg with Trino | Narrated OpenMetadata Demo','-metadata','comment=English AI-generated narration, synchronized to the original captioned walkthrough.','-metadata:s:a:0','language=eng',output]);
  console.log('Verifying the full narrated export.');
  await ff(['-v','error','-i',output,'-f','null','-']);
  const finalInfo = await probe(output);
  const video = finalInfo.streams.find(s => s.codec_type === 'video');
  const audio = finalInfo.streams.find(s => s.codec_type === 'audio');
  if (video.width !== 1920 || video.height !== 1080 || audio.codec_name !== 'aac' || Math.abs(Number(finalInfo.format.duration)-duration) > 0.1) throw new Error('Unexpected export properties.');
  const hashes = [];
  for (const file of [source,output]) hashes.push((await ff(['-v','error','-i',file,'-map','0:v:0','-c','copy','-f','hash','-hash','sha256','-'])).stdout.trim());
  if (hashes[0] !== hashes[1]) throw new Error('The video stream changed.');
  const result = await ff(['-i',output,'-af','loudnorm=I=-16:TP=-1.5:LRA=7:print_format=json','-f','null','-']);
  const levels = JSON.parse(result.stderr.match(/\{\s*"input_i"[\s\S]*?\}/)[0]);
  if (Number(levels.input_i) < -18 || Number(levels.input_i) > -14 || Number(levels.input_tp) > -1) throw new Error('Audio level outside intended range.');
  const original = readJSON(path.join(__dirname,'video-info.json'));
  writeJSON(path.join(OUT,'video-info.json'), {...original, durationSeconds:Number(finalInfo.format.duration), fileBytes:Number(finalInfo.format.size), audioContent:'English AI-generated voiceover; no music', audioSampleRate:audio.sample_rate, audioChannels:audio.channels, narration:{model:MODEL,library:'kokoro-js 1.2.1',voice:VOICE,baseSpeed:SPEED,segments:segments.length,integratedLufs:Number(levels.input_i),truePeakDbtp:Number(levels.input_tp)}, identicalVideoStream:true, videoStreamHash:hashes[0], decodeVerified:true});
  writeJSON(path.join(OUT,'narration-timing.json'), segments);
  for (const name of ['thumbnail.png','recording-evidence.json']) fs.copyFileSync(path.join(__dirname,name),path.join(OUT,name));
  fs.writeFileSync(path.join(OUT,'captions.en.srt'), segments.map(s => `${s.id}\n${srtTime(s.startSeconds)} --> ${srtTime(s.endSeconds)}\n${s.narration}\n`).join('\n'));
  const description = fs.readFileSync(path.join(__dirname,'youtube-description.txt'),'utf8').replace('This is a captioned demonstration with no voiceover or music.','This demonstration has English AI-generated narration and visible English captions. No background music.');
  fs.writeFileSync(path.join(OUT,'youtube-description.txt'),description);
  fs.writeFileSync(path.join(OUT,'transcript.md'),'# English narration transcript\n\nAI-generated stock voice: Kokoro Heart (American English).\n\n'+segments.map(s => `**${Math.floor(s.start/60)}:${String(Math.floor(s.start%60)).padStart(2,'0')}** ${s.narration}\n`).join('\n'));
  const html = fs.readFileSync(path.join(__dirname,'index.html'),'utf8').replaceAll('trino-openmetadata-demo.mp4','trino-openmetadata-demo-voiceover.mp4').replace('English captions; no voiceover or music.','English voiceover and captions. AI-generated narration; no music.');
  fs.writeFileSync(path.join(OUT,'index.html'),html);
  const upload = fs.readFileSync(path.join(__dirname,'UPLOAD.txt'),'utf8').replaceAll('trino-openmetadata-demo.mp4','trino-openmetadata-demo-voiceover.mp4').replace('It has no voiceover or music. The AAC audio track contains silence.','It has English AI-generated narration (Kokoro Heart), synchronized to the scenes.\nThere is no background music. narration.en.wav is the separate audio master.').replace('transcript.md contains the caption script.','transcript.md contains the narration script. narration-timing.json records cue timing.');
  fs.writeFileSync(path.join(OUT,'UPLOAD.txt'),upload);
  console.log('NARRATED EXPORT COMPLETE', output, JSON.stringify(levels));
})().catch(error => { console.error(error); process.exitCode = 1; });
