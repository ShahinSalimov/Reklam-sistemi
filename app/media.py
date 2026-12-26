"""FFmpeg və Whisper ilə video emalı."""
import json
import os
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from .timing import caption_lines, snap_to_speech

SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080)}
FPS = 30
STYLES = {  # ASS rəngləri &HAABBGGRR
    "klassik": {"primary": "&H00FFFFFF", "outline": "&H00000000", "border": 1, "back": "&H80000000"},
    "sari": {"primary": "&H0000E5FF", "outline": "&H00000000", "border": 1, "back": "&H80000000"},
    "qutu": {"primary": "&H00FFFFFF", "outline": "&H00A03A10", "border": 3, "back": "&H00A03A10"},
}
_model = None


def run(args):
    p = subprocess.run(args, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr[-800:])
    return p.stdout


def probe(path):
    data = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]))
    kinds = {s["codec_type"] for s in data["streams"]}
    if "video" not in kinds:
        raise ValueError("Faylda video yoxdur")
    return {"duration": float(data["format"]["duration"]), "audio": "audio" in kinds}


def normalize(src, dst, fmt, fit="blur"):
    """Telefon videosunu sabit 30 fps və seçilmiş formata salır.
    Sonrakı bütün vaxtlar (səs tanıma, şəkil, subtitr) bu fayla görədir - sürüşmə olmur."""
    w, h = SIZES[fmt]
    if fit == "crop":
        vf = f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    else:
        vf = (f"[0:v]split[a][b];[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=30[bg];"
              f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
    vf += f",fps={FPS}:start_time=0,setsar=1,format=yuv420p[v]"
    info = probe(src)
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src)]
    if info["audio"]:
        cmd += ["-filter_complex", vf, "-map", "[v]", "-map", "0:a:0", "-af", "aresample=async=1:first_pts=0"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-filter_complex", vf,
                "-map", "[v]", "-map", "1:a", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", str(dst)]
    run(cmd)


def add_voice(base, voice, dst):
    """Orijinal səsi yeni səslə əvəz edir. Səs videodan uzundursa, son kadr saxlanılır."""
    video, audio = probe(base)["duration"], float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                                        "-of", "csv=p=0", str(voice)]))
    length = max(video, audio)
    run(["ffmpeg", "-y", "-v", "error", "-i", str(base), "-i", str(voice), "-filter_complex",
         f"[0:v]tpad=stop_mode=clone:stop_duration={length - video:.3f}[v];[1:a:0]aresample=48000,apad[a]",
         "-map", "[v]", "-map", "[a]", "-t", f"{length:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
         "-c:a", "aac", "-ac", "2", "-movflags", "+faststart", str(dst)])


def has_audio(path):
    try:
        out = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type",
                   "-of", "csv=p=0", str(path)])
    except RuntimeError:
        return False
    return "audio" in out


def transcribe(video, language=None, hint=""):
    global _model
    from faster_whisper import WhisperModel

    wav = Path(video).with_suffix(".wav")
    run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", str(wav)])
    if _model is None:
        _model = WhisperModel(os.getenv("WHISPER_MODEL", "large-v3-turbo"), device="cpu", compute_type="int8")
    with wave.open(str(wav)) as f:  # massiv veririk: kitabxananın öz dekoderinə ehtiyac qalmır
        audio = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768
    segments, info = _model.transcribe(audio, language=language or None, word_timestamps=True,
                                       vad_filter=True, initial_prompt=hint or None,
                                       condition_on_previous_text=False)
    words = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)}
             for seg in segments for w in (seg.words or []) if w.word.strip()]
    wav.unlink(missing_ok=True)
    return snap_to_speech(words, audio, 16000), info.language


def make_card(src, dst, box_w, box_h, plain=False):
    """Şəkli düzgün istiqamətdə, yumru küncli kart halına salır."""
    img = ImageOps.exif_transpose(Image.open(src)).convert("RGBA")
    img.thumbnail((box_w, box_h), Image.LANCZOS)
    pad = 0 if plain else max(8, box_w // 40)
    card = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (255, 255, 255, 255 if pad else 0))
    card.paste(img, (pad, pad), img)
    mask = Image.new("L", card.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, card.width - 1, card.height - 1], radius=box_w // 14, fill=255)
    if not plain:
        card.putalpha(mask)
    card.save(dst)


def card_size(position, w, h):
    portrait = h > w
    if position == "top":
        return (int(w * (.42 if portrait else .2)), int(h * .14)) if portrait else (int(w * .2), int(h * .2))
    if position == "bottom":
        return (int(w * .8), int(h * .16)) if portrait else (int(w * .4), int(h * .22))
    return (int(w * .40), int(h * .24)) if portrait else (int(w * .26), int(h * .46))


def place(position, w, h, start):
    """overlay x,y ifadəsi: 0.3 saniyəlik sürüşmə animasiyası ilə."""
    portrait = h > w
    m = int(w * .035)
    k = f"min(1\\,max(0\\,(t-{start})/0.3))"
    side_y = int(h * (.16 if portrait else .20))
    if position == "left":
        return f"-w+(w+{m})*{k}", str(side_y)
    if position == "right":
        return f"W-(w+{m})*{k}", str(side_y)
    if position == "top":
        return "(W-w)/2", f"-h+(h+{int(h * .03)})*{k}"
    return "(W-w)/2", f"H-h*{k}-{int(h * (.24 if portrait else .2))}*{k}"


def ass_time(t):
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def ass_text(s):
    return s.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def write_ass(path, words, fmt, style, duration, outro=""):
    w, h = SIZES[fmt]
    st = STYLES.get(style, STYLES["klassik"])
    size = 72 if h > w else 60
    margin_v = int(h * (.13 if h > w else .07))
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,{size},{st['primary']},{st['primary']},{st['outline']},{st['back']},1,0,0,0,100,100,0,0,{st['border']},5,1,2,60,60,{margin_v},1
Style: Outro,DejaVu Sans,{size},&H00FFFFFF,&H00FFFFFF,&H00202020,&H00202020,1,0,0,0,100,100,0,0,3,18,0,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = caption_lines(words)
    events = []
    for i, line in enumerate(lines):
        start = line[0]["s"]
        nxt = lines[i + 1][0]["s"] if i + 1 < len(lines) else duration
        end = min(line[-1]["e"] + .25, nxt)
        events.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Cap,,0,0,0,,{ass_text(' '.join(x['w'] for x in line))}")
    if outro.strip():
        events.append(f"Dialogue: 1,{ass_time(max(duration - 3, 0))},{ass_time(duration)},Outro,,0,0,0,,{{\\fad(300,0)}}{ass_text(outro.strip())}")
    Path(path).write_text(head + "\n".join(events) + "\n", encoding="utf-8")


def render(base, dst, workdir, fmt, words, overlays, style="klassik", captions=True, outro="", music=None, music_volume=20):
    """overlays: [{start,end,position,kind,path}]"""
    w, h = SIZES[fmt]
    duration = probe(base)["duration"]
    workdir = Path(workdir)
    ass = workdir / "captions.ass"
    write_ass(ass, words if captions else [], fmt, style, duration, outro)
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(base)]
    chains, last = [], "0:v"
    for i, o in enumerate(overlays):
        card = workdir / f"card{i}.png"
        make_card(o["path"], card, *card_size(o["position"], w, h), plain=o.get("kind") == "logo")
        cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{duration:.2f}", "-i", str(card)]
        x, y = place(o["position"], w, h, o["start"])
        fade_out = max(o["end"] - 0.2, o["start"])
        chains.append(f"[{i + 1}:v]format=rgba,fade=in:st={o['start']}:d=0.2:alpha=1,"
                      f"fade=out:st={fade_out}:d=0.2:alpha=1[c{i}]")
        chains.append(f"[{last}][c{i}]overlay=x='{x}':y='{y}':eof_action=pass:"
                      f"enable='gte(t,{o['start']})*lt(t,{o['end']})'[v{i}]")
        last = f"v{i}"
    escaped = str(ass).replace("\\", "/").replace(":", "\\:")
    chains.append(f"[{last}]ass={escaped}[vout]")
    amap = "0:a"
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
        # musiqi: istifadəçinin səviyyəsi + danışıq gedəndə avtomatik alçalma + sonda sönmə
        chains.append(f"[{len(overlays) + 1}:a]aresample=48000,aformat=channel_layouts=stereo,volume={music_volume / 100:.2f},"
                      f"afade=out:st={max(duration - 1.5, 0):.2f}:d=1.5[m];[0:a]asplit[speech][key];"
                      "[m][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[duck];"
                      "[speech][duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=false[aout]")
        amap = "[aout]"
    cmd += ["-filter_complex", ";".join(chains), "-map", "[vout]", "-map", amap, "-t", f"{duration:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart", str(dst)]
    run(cmd)
