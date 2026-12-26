"""Real server üzərində sınaq: süni səsli video -> yükləmə -> tanıma -> render -> kadrlardan vaxtın ölçülməsi.
İşə salmaq: python tests/e2e.py http://127.0.0.1:8000 <iş qovluğu>   (espeak-ng lazımdır)"""
import io
import subprocess as sp
import sys
import time
import wave

import httpx
from PIL import Image

BASE, WORK = sys.argv[1], sys.argv[2]
api = httpx.Client(base_url=BASE + "/api", timeout=600)
CASES = {
    "az": {"lines": [("intro", "Salam, hamınız xoş gəlmisiniz."), ("logo", "Araz market sizi gözləyir."),
                     ("cards", "Bank kartları ilə ödəniş mümkündür.")],
           "client": ["Araz market", []], "trigger": ["bank kartları"]},
    "ru": {"lines": [("intro", "Здравствуйте, дорогие друзья."), ("logo", "Салон Лейла ждёт вас каждый день."),
                     ("cards", "Банковские карты принимаются.")],
           "client": ["Салон Лейла", []], "trigger": ["банковские карты"]},
}
COLORS = {"logo": (230, 20, 20), "cards": (20, 200, 40)}


def make_video(lang, lines):
    rate, pcm, truth = None, b"", {}
    for i, (key, text) in enumerate(lines):
        f = f"{WORK}/{lang}{i}.wav"
        sp.run(["espeak-ng", "-v", lang, "-s", "135", "-w", f, text], check=True)
        with wave.open(f) as w:
            rate = w.getframerate()
            data = w.readframes(w.getnframes())
        pcm += b"\0\0" * int(rate * 1.5)
        truth[key] = len(pcm) / 2 / rate
        pcm += data
    pcm += b"\0\0" * int(rate * 2)
    with wave.open(f"{WORK}/{lang}.wav", "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", "")); w.writeframes(pcm)
    dur = len(pcm) / 2 / rate
    sp.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c=gray:s=720x1280:r=29.97:d={dur}",
            "-i", f"{WORK}/{lang}.wav", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
            f"{WORK}/{lang}.mp4"], check=True)
    return f"{WORK}/{lang}.mp4", truth


def asset(color):
    buf = io.BytesIO(); Image.new("RGB", (600, 400), color).save(buf, "PNG")
    return api.post("/assets", files={"file": ("a.png", buf.getvalue())}).raise_for_status().json()["id"]


def wait(pid, states):
    while True:
        p = api.get(f"/projects/{pid}").json()
        if p["status"] == "error":
            sys.exit("XƏTA: " + p["error"])
        if p["status"] in states:
            return p
        time.sleep(2)


def first_seen(video, color, duration):
    """Rəngin ekranda ilk göründüyü an (10 kadr/s)."""
    raw = sp.run(["ffmpeg", "-v", "error", "-i", video, "-vf", "fps=30,scale=108:192", "-f", "rawvideo",
                  "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    size = 108 * 192 * 3
    for n in range(len(raw) // size):
        frame = raw[n * size:(n + 1) * size]
        hits = sum(1 for i in range(0, size, 3) if all(abs(frame[i + c] - color[c]) < 60 for c in range(3)))
        if hits > 60:
            return n / 30
    return None


failed = False
for lang, case in CASES.items():
    path, truth = make_video(lang, case["lines"])
    client = api.post("/clients", json={"name": case["client"][0], "aliases": case["client"][1], "logo": asset(COLORS["logo"])}).json()
    trig = api.post("/triggers", json={"phrases": case["trigger"], "asset": asset(COLORS["cards"])}).json()
    up = api.post("/uploads").json()["id"]
    data, off = open(path, "rb").read(), 0
    while off < len(data):  # hissə-hissə yükləmə
        off = api.put(f"/uploads/{up}", params={"offset": off}, content=data[off:off + 50000]).raise_for_status().json()["offset"]
    assert api.put(f"/uploads/{up}", params={"offset": 0}, content=b"x").status_code == 409
    p = api.post("/projects", json={"upload": up, "title": f"Test {lang}", "client": client["id"], "format": "9:16",
                                    "language": lang}).raise_for_status().json()
    p = wait(p["id"], {"ready"})
    print(f"\n[{lang}] tanınan mətn:", " ".join(w["w"] for w in p["words"]))
    api.post(f"/projects/{p['id']}/render").raise_for_status()
    p = wait(p["id"], {"done"})
    out = f"{WORK}/{lang}_out.mp4"
    open(out, "wb").write(api.get(f"/projects/{p['id']}/out.mp4").content)
    for key, color in COLORS.items():
        seen = first_seen(out, color, p["duration"])
        ok = seen is not None and abs(seen - truth[key]) <= 0.5
        failed |= not ok
        print(f"[{lang}] {key}: söz {truth[key]:.2f} s, şəkil {seen if seen is None else round(seen, 2)} s ->", "OK" if ok else "UYĞUN DEYİL")
    api.delete(f"/triggers/{trig['id']}"); api.delete(f"/clients/{client['id']}")
sys.exit(1 if failed else 0)
