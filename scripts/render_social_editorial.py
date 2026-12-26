#!/usr/bin/env python3
"""Four-scene editorial renderer, with separate audiovisual rotation."""
import json, os, re, subprocess as sp, tempfile, pathlib, math, wave, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
STATE=ROOT/"audio/editorial-rotation.json"
VOICES=(
    ("davefx","es_ES-davefx-medium",None,None),
    ("sharvard-f","es_ES-sharvard-medium",1,None),
    ("alba","es_ES-alba-mejor_mos-medium",None,"Dancenteno/voz-alba-piper"),
    ("sabina","es_ES-sabina-mejor_mos-medium",None,"Dancenteno/voz-sabina-piper"),
)
TRACKS=("pop","electronica","lounge","dinamica")

def run(*a):
    try:
        sp.run(list(map(str,a)),check=True,stdout=sp.DEVNULL,stderr=sp.PIPE)
    except sp.CalledProcessError as e:
        print(e.stderr.decode(errors="replace")[-2000:],file=sys.stderr,flush=True)
        raise

def probe(path):
    return json.loads(sp.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)]))

def combination(index):
    i=index%16
    return VOICES[i%4],TRACKS[(i%4+i//4)%4]

def read_state():
    if not STATE.exists():return {"next":0}
    s=json.loads(STATE.read_text())
    if not isinstance(s.get("next"),int) or not 0<=s["next"]<16:
        raise ValueError("Invalid audiovisual rotation state")
    return s

def choose(s):
    # After an emergency fallback, skip any immediately repeated actual voice/track.
    for offset in range(16):
        i=(s["next"]+offset)%16
        v,t=combination(i)
        if v[0]!=s.get("voice") and t!=s.get("track"):return i,v,t
    raise ValueError("No audiovisual combination available")

def get_voice(profile):
    from piper_tts import PiperVoice, SynthesisConfig
    label,name,speaker,repo=profile
    cache=pathlib.Path("/tmp/ole-voice");cache.mkdir(exist_ok=True)
    path=cache/(name+".onnx")
    if not path.exists() or not pathlib.Path(str(path)+".json").exists():
        if repo:
            base=f"https://huggingface.co/{repo}/resolve/main/"
            for target in (path,pathlib.Path(str(path)+".json")):
                tmp=target.with_suffix(target.suffix+".part")
                run("curl","--fail","--location","--silent","--show-error","--connect-timeout","10","--max-time","75","--retry","1","--retry-max-time","75","--output",tmp,base+target.name)
                tmp.replace(target)
        else:
            run(sys.executable,"-m","piper_tts.download_voices",name,"--data-dir",cache)
    model=PiperVoice.load(str(path))
    cfg=SynthesisConfig(speaker_id=speaker) if speaker is not None else None
    def synthesize(text,w):
        if cfg is None:model.synthesize_wav(text,w)
        else:model.synthesize_wav(text,w,syn_config=cfg)
    return synthesize

def render(src,out,voice,synthesize,music):
    src=pathlib.Path(src).resolve();out=pathlib.Path(out).resolve()
    if not isinstance(voice,list) or len(voice)!=4 or any(not isinstance(x,str) or not x.strip() or len(x)>240 for x in voice):
        raise ValueError("Four non-empty narration segments required")
    st=next(s for s in probe(src)["streams"] if s["codec_type"]=="video")
    if (st["width"],st["height"])!=(1080,7680):
        raise ValueError("Expected 1080 x 7680 editorial storyboard")
    out.parent.mkdir(parents=True,exist_ok=True)
    total=0.0
    with tempfile.TemporaryDirectory() as d:
        d=pathlib.Path(d); parts=[]
        # Synthesize all four segments before encoding. A failed new voice can
        # revert to the proven voice without partially rendered output.
        for i,line in enumerate(voice):
            wav=d/f"voice{i}.wav"
            spoken=re.sub(r"(?<=\d)\s*kg\b"," kilos",line,flags=re.I)
            spoken=re.sub(r"(?<=\d),00(?=\s*€)","",spoken)
            spoken=re.sub(r"\s*€"," euros",spoken)
            with wave.open(str(wav),"wb") as w:
                synthesize(spoken,w)
        for i in range(4):
            wav=d/f"voice{i}.wav";mp=d/f"part{i}.mp4";frame=d/f"frame{i}.png"
            run("ffmpeg","-v","error","-y","-i",src,"-vf",f"crop=1080:1920:0:{1920*i}","-frames:v","1","-threads","1",frame)
            dur=float(probe(wav)["format"]["duration"])
            if not math.isfinite(dur) or dur<=0 or dur>20:raise ValueError("Invalid narration duration")
            scene=max(4.5,math.ceil((dur+0.40)*30)/30);total+=scene
            print(f"Scene {i+1}: voice {dur:.3f}s, video {scene:.3f}s",flush=True)
            vf="zoompan=z='1+0.00010*on':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=1080x1920:fps=30,format=yuv420p"
            run("ffmpeg","-v","error","-y","-loop","1","-framerate","30","-i",frame,
                "-i",wav,"-map","0:v:0","-map","1:a:0","-vf",vf,
                "-af","volume=-4dB,apad","-t",f"{scene:.6f}","-c:v","libx264","-preset","veryfast","-threads","2","-crf","20",
                "-r","30","-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-ar","48000","-ac","1","-movflags","+faststart",mp)
            parts.append(mp)
        manifest=d/"concat.txt";manifest.write_text("".join(f"file '{p.name}'\n" for p in parts))
        dry=d/"narrated.mp4"
        run("ffmpeg","-v","error","-y","-f","concat","-safe","1","-i",manifest,"-c","copy","-movflags","+faststart",dry)
        actual_music=mix(dry,out,music,total)
    verify(out,total)
    return actual_music

def mix(dry,out,music,total):
    import shutil
    if music is None or not music.is_file():
        print("::warning::Music unavailable; preserving narration-only render",flush=True)
        shutil.copyfile(dry,out);return False
    # A quiet bed throughout the four scenes; further attenuation when speech
    # is present. Never speed up or shorten voice. Loop only unusually long reels.
    duration=f"{total:.6f}"
    fg=(
        f"[0:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration={duration},asplit=2[voice][side];"
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=-12dB,atrim=duration={duration},"
        f"afade=t=in:st=0:d=0.2,afade=t=out:st={max(0,total-0.8):.6f}:d=0.8[bed];"
        "[bed][side]sidechaincompress=threshold=0.025:ratio=4:attack=15:release=450[duck];"
        "[voice][duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.93:level=false[a]"
    )
    try:
        run("ffmpeg","-v","error","-y","-i",dry,"-stream_loop","-1","-i",music,
            "-filter_complex",fg,"-map","0:v:0","-map","[a]","-c:v","copy","-c:a","aac","-b:a","160k","-ar","48000","-ac","2",
            "-t",duration,"-movflags","+faststart",out)
        verify(out,total)
        return True
    except Exception as e:
        print(f"::warning::Music mix failed; preserving existing narration-only format: {type(e).__name__}",flush=True)
        shutil.copyfile(dry,out);return False

def verify(out,total=None):
    streams=probe(out);v=next(s for s in streams["streams"] if s["codec_type"]=="video");a=next(s for s in streams["streams"] if s["codec_type"]=="audio")
    if v["codec_name"]!="h264" or a["codec_name"]!="aac" or (v["width"],v["height"])!=(1080,1920) or (total is not None and abs(float(streams["format"]["duration"])-total)>0.3):
        raise ValueError("Output format check failed")
    print("Validated H264/AAC portrait video, four scenes:",streams["format"]["duration"],"s",flush=True)

def main():
    src=os.environ["EDITORIAL_INPUT"];output=os.environ["EDITORIAL_OUTPUT"]
    if not re.fullmatch(r"inputs/social-[0-9a-f]{12}-[0-9a-f-]{36}\.jpg",src):raise ValueError("Invalid input path")
    if not re.fullmatch(r"social-[0-9a-f]{12}-[0-9a-f-]{36}\.mp4",output):raise ValueError("Invalid output name")
    out=ROOT/"renders"/output
    if out.exists():
        verify(out);print("Existing verified output; rotation unchanged",flush=True);return
    s=read_state();i,profile,track=choose(s)
    music=ROOT/"audio"/"editorial"/(track+".mp3")
    lines=json.loads(os.environ["EDITORIAL_NARRATION"])
    try:
        synth=get_voice(profile)
        actual=render(ROOT/src,out,lines,synth,music)
    except Exception:
        if profile==VOICES[0]:raise
        print("::warning::Alternate voice/render failed; retrying with verified existing male voice",flush=True)
        profile=VOICES[0]
        actual=render(ROOT/src,out,lines,get_voice(profile),music)
    print(f"Voice: {profile[0]} · Music: {track if actual else 'none'}",flush=True)
    if os.environ.get("EDITORIAL_PREVIEW","false").lower()!="true":
        new={"next":(i+1)%16,"voice":profile[0],"track":track if actual else None,"last_output":output}
        STATE.write_text(json.dumps(new,ensure_ascii=False,indent=2)+"\n")

if __name__=="__main__":main()
