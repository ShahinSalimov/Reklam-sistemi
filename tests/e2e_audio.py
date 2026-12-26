"""Səs əvəzi və musiqi səviyyəsi (e2e.py-dən sonra, eyni iş qovluğu ilə): python tests/e2e_audio.py URL QOVLUQ"""
import re
import subprocess as sp
import sys
import time

import httpx

BASE, W = sys.argv[1], sys.argv[2]
api = httpx.Client(base_url=BASE + "/api", timeout=600)


def ff(*a):
    return sp.run(["ffmpeg", "-y", "-v", "error", *a], check=True)


def wait(pid):
    while True:
        p = api.get(f"/projects/{pid}").json()
        if p["status"] == "error":
            sys.exit("XƏTA: " + p["error"])
        if p["status"] in ("ready", "done"):
            return p
        time.sleep(2)


def level(path, start, length):
    """3 kHz zolağında (musiqi tonu) orta səviyyə, dB."""
    r = sp.run(["ffmpeg", "-ss", str(start), "-t", str(length), "-i", path, "-af",
                "bandpass=f=3000:width_type=h:w=40,bandpass=f=3000:width_type=h:w=40,volumedetect", "-vn", "-f", "null", "-"],
               capture_output=True, text=True, check=True)
    return float(re.search(r"mean_volume: (-?[\d.]+)", r.stderr)[1])


def send(pid, kind, path):
    return api.post(f"/projects/{pid}/{kind}", files={"file": (kind + ".mp3", open(path, "rb").read())})


ff("-f", "lavfi", "-i", "color=c=gray:s=720x1280:d=4", "-f", "lavfi", "-i", "sine=f=200:d=4", "-shortest", f"{W}/short.mp4")
ff("-i", f"{W}/ru.wav", f"{W}/voice.mp3")
ff("-f", "lavfi", "-i", "sine=f=3000:d=30", f"{W}/tone.mp3")
up = api.post("/uploads").json()["id"]
api.put(f"/uploads/{up}", params={"offset": 0}, content=open(f"{W}/short.mp4", "rb").read()).raise_for_status()
pid = api.post("/projects", json={"upload": up, "format": "9:16", "language": "ru"}).json()["id"]
first = wait(pid)
results = []


def check(name, ok, info=""):
    results.append(ok)
    print(("OK   " if ok else "XƏTA ") + name, info)


check("pis fayl rədd olunur", api.post(f"/projects/{pid}/voice", files={"file": ("a.mp3", b"not audio")}).status_code == 400)
send(pid, "voice", f"{W}/voice.mp3").raise_for_status()
p = wait(pid)
text = " ".join(w["w"] for w in p["words"]).lower()
check("yeni səsdən subtitr", "банковские" in text and p["has_voice"], text[:70])
check("video səsin uzunluğuna uzadılır", p["duration"] > first["duration"] + 5, f"{first['duration']:.1f} -> {p['duration']:.1f} s")
send(pid, "music", f"{W}/tone.mp3").raise_for_status()
levels, out = {}, f"{W}/audio_out.mp4"
for volume in (0, 20, 80):
    api.put(f"/projects/{pid}", json={"music_volume": volume, "captions": False}).raise_for_status()
    api.post(f"/projects/{pid}/render").raise_for_status()
    wait(pid)
    open(out, "wb").write(api.get(f"/projects/{pid}/out.mp4").content)
    levels[volume] = level(out, 0.2, 1.0)  # danışıqdan əvvəlki sükut
check("sürüşgəc musiqini dəyişir", levels[0] < levels[20] - 20 and levels[80] > levels[20] + 8, str(levels))
speech_at = p["words"][0]["s"]
during, quiet = level(out, speech_at + 0.3, 1.0), levels[80]
check("danışıqda musiqi alçalır", during < quiet - 6, f"sükutda {quiet} dB, danışıqda {during} dB")
api.delete(f"/projects/{pid}/voice").raise_for_status()
p = wait(pid)
check("orijinal səsə qayıtmaq", not p["has_voice"] and abs(p["duration"] - first["duration"]) < 0.1)
api.delete(f"/projects/{pid}/music").raise_for_status()
check("musiqi silinir", not api.get(f"/projects/{pid}").json()["has_music"])
sys.exit(0 if all(results) else 1)
