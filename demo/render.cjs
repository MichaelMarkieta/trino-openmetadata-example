// Edit the selected real recording segments, burn readable captions, and export
// a 1080p H.264 MP4, an SRT file, a thumbnail, and timestamped upload notes.
const ffmpeg = require('ffmpeg-static');
const ffprobe = require('ffprobe-static').path;
const {execFile} = require('node:child_process');
const {promisify} = require('node:util');
const fs = require('node:fs');
const path = require('node:path');
const exec = promisify(execFile);
const ROOT = path.resolve(__dirname,'..');
const CAPTURE = path.join(ROOT,'.runtime/video-captures');
const EDIT = path.join(CAPTURE,'edit');
const manifest = JSON.parse(fs.readFileSync(path.join(CAPTURE,'manifest.json')));
fs.mkdirSync(EDIT,{recursive:true});
const pad = (v,n=2) => String(v).padStart(n,'0');
function time(seconds,srt=false) {
  const total=Math.round(seconds*(srt?1000:100));
  const unit=srt?1000:100;
  return `${pad(Math.floor(total/unit/3600))}:${pad(Math.floor(total/unit/60)%60)}:${pad(Math.floor(total/unit)%60)}${srt?',':'.'}${pad(total%unit,srt?3:2)}`;
}
const chapterTime = s => `${pad(Math.floor(s/60))}:${pad(Math.floor(s)%60)}`;
function wrap(text,limit=92) {
  const lines=[''];
  for(const word of text.split(/\s+/)) {
    if(lines.at(-1).length+word.length+1>limit) lines.push(word);
    else lines[lines.length-1]+=(lines.at(-1)?' ':'')+word;
  }
  return lines.join('\n');
}
const assHeader = `[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,31,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,2,75,75,32,1
Style: Chapter,DejaVu Sans,18,&H00CDB093,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,1,0,1,0,0,7,64,64,11,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
`;

(async()=>{
  if(manifest.scenes.length!==18 || !manifest.rawVideo || !manifest.states.recovered) throw new Error('The complete recording is required before rendering.');
  const probe=JSON.parse((await exec(ffprobe,['-v','error','-show_format','-show_streams','-of','json',manifest.rawVideo])).stdout);
  const rawDuration=Number(probe.format.duration);
  // Playwright starts its video clock at the first frame, shortly after page creation.
  const clockOffset=Math.max(0,manifest.elapsedRawSeconds-rawDuration);
  console.log('Raw video seconds:',rawDuration,'clock offset:',clockOffset.toFixed(3));
  const subtitles=[],chapters=[],clips=[];
  let timeline=0;
  for(const [index,scene] of manifest.scenes.entries()) {
    const duration=Math.round(scene.duration*30)/30;
    chapters.push({start:timeline,title:scene.chapter,id:scene.id});
    let ass=assHeader+`Dialogue: 0,${time(0)},${time(duration)},Chapter,,0,0,0,,TRINO + OPENMETADATA    /    ${pad(index+1)}  ${scene.chapter.replace(/[{}]/g,'')}\n`;
    for(const [i,caption] of scene.captions.entries()) {
      const start=duration*i/scene.captions.length;
      const end=duration*(i+1)/scene.captions.length;
      const text=wrap(caption);
      ass+=`Dialogue: 1,${time(start)},${time(end)},Caption,,0,0,0,,{\\fad(100,100)}${text.replace(/\n/g,'\\N')}\n`;
      subtitles.push({start:timeline+start,end:timeline+end,text});
    }
    const assFile=path.join(EDIT,scene.id+'.ass');
    const clip=path.join(EDIT,scene.id+'.mp4');
    fs.writeFileSync(assFile,ass);
    console.log('RENDER',scene.id,duration.toFixed(2)+'s');
    const filter=`scale=1792:918:flags=lanczos,pad=1920:1080:64:44:color=0x081322,setsar=1,fps=fps=30:start_time=0,tpad=stop_mode=clone:stop_duration=1,fade=t=in:st=0:d=0.18,fade=t=out:st=${duration-0.18}:d=0.18,subtitles=filename='${assFile}',format=yuv420p`;
    const input=scene.rawVideo||manifest.rawVideo;
    const offset=scene.rawVideo?scene.rawClockOffsetSeconds:clockOffset;
    await exec(ffmpeg,['-hide_banner','-loglevel','error','-y','-ss',String(Math.max(0,scene.start-offset)), '-i',input,'-frames:v',String(Math.round(duration*30)),'-an','-vf',filter,'-c:v','libx264','-preset','fast','-crf','18','-profile:v','high','-level:v','4.2','-g','60','-bf','2','-pix_fmt','yuv420p','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-threads','4',clip],{maxBuffer:5*1024*1024});
    clips.push(clip); timeline+=duration;
  }
  const srt=path.join(__dirname,'captions.en.srt');
  fs.writeFileSync(srt,subtitles.map((s,i)=>`${i+1}\n${time(s.start,true)} --> ${time(s.end,true)}\n${s.text}\n`).join('\n'));
  const concat=path.join(EDIT,'concat.txt');
  fs.writeFileSync(concat,clips.map(file=>`file '${file}'`).join('\n'));
  const output=path.join(__dirname,'trino-openmetadata-demo.mp4');
  await exec(ffmpeg,['-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',concat,'-f','lavfi','-i','anullsrc=channel_layout=stereo:sample_rate=48000','-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart','-metadata','title=MySQL + PostgreSQL to Iceberg with Trino | OpenMetadata Demo','-metadata','comment=Captioned demonstration with silent audio. Live browser recording and actual command output; ingestion waiting time edited out.',output]);
  await exec(ffmpeg,['-hide_banner','-loglevel','error','-y','-i',path.join(CAPTURE,'01-title.png'),'-vf','pad=1600:900:0:40:color=0x0b1628,scale=1280:720','-frames:v','1',path.join(__dirname,'thumbnail.png')]);
  const outputProbe=JSON.parse((await exec(ffprobe,['-v','error','-show_format','-show_streams','-of','json',output])).stdout);
  const video=outputProbe.streams.find(s=>s.codec_type==='video');
  const audio=outputProbe.streams.find(s=>s.codec_type==='audio');
  if(video.codec_name!=='h264'||video.width!==1920||video.height!==1080||video.pix_fmt!=='yuv420p'||audio.codec_name!=='aac') throw new Error('Unexpected export format.');
  if(Math.abs(Number(outputProbe.format.duration)-timeline)>1) throw new Error('Unexpected export duration.');
  // A complete decode catches truncated frames and corrupt muxing.
  await exec(ffmpeg,['-hide_banner','-loglevel','error','-i',output,'-f','null','-'],{maxBuffer:1024*1024});
  fs.writeFileSync(path.join(__dirname,'video-info.json'),JSON.stringify({durationSeconds:Number(outputProbe.format.duration),width:video.width,height:video.height,frameRate:video.avg_frame_rate,videoCodec:video.codec_name,audioCodec:audio.codec_name,audioContent:'silence; no voiceover or music',fileBytes:Number(outputProbe.format.size),captions:subtitles.length,chapters,decodeVerified:true,rawClockOffsetSeconds:clockOffset},null,2));
  fs.writeFileSync(path.join(__dirname,'youtube-description.txt'),`TITLE\nMySQL + PostgreSQL to Iceberg with Trino | OpenMetadata Lineage & Quality Demo\n\nDESCRIPTION\nA working local lab: operational MySQL orders and PostgreSQL customers are joined by Trino, persisted as Apache Iceberg gold tables in MinIO, and cataloged by OpenMetadata.\n\nWatch a new source order reach gold after a batch refresh. Then follow a deliberate source defect through the pipeline, see two quality tests and the data contract fail, and restore a passing baseline.\n\nThis is a captioned demonstration with no voiceover or music. Browser footage shows the running OpenMetadata instance. Terminal segments present fresh command output. Long transformation and ingestion waits are edited out. All data is synthetic; all amounts are SGD.\n\nCHAPTERS\n${chapters.map(c=>chapterTime(c.start)+' '+c.title).join('\n')}\n\nSTACK\nTrino 483 · OpenMetadata 2.0.1 · MySQL 8.4 · PostgreSQL 17 · Apache Iceberg · MinIO\n\nTRY IT\npython3 lab.py up\npython3 lab.py demo\npython3 lab.py verify --state baseline\n\nNOTES\nThis is a full batch refresh. Tests detect already-published bad data; no publication gate is implemented. The two gold tables commit separately. Trino query history is transient.\n\n#Trino #ApacheIceberg #OpenMetadata #DataEngineering #DataQuality\n`);
  fs.writeFileSync(path.join(__dirname,'transcript.md'),'# Demo transcript\n\n'+chapters.map((c,i)=>`## ${chapterTime(c.start)} ${c.title}\n\n${manifest.scenes[i].captions.join(' ')}\n`).join('\n'));
  console.log('EXPORT COMPLETE',output,chapterTime(timeline));
})().catch(error=>{console.error(error);process.exitCode=1});
