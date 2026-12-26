"""API: yükləmə, müştərilər, trigger-lər, layihələr, render."""
import base64
import hashlib
import json
import os
import queue
import re
import secrets
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image

from . import media, orders
from .timing import schedule

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.getenv("DATA_DIR", ROOT / "data"))
for d in ("uploads", "assets", "projects"):
    (DATA / d).mkdir(parents=True, exist_ok=True)
MAX_UPLOAD = 2 * 1024 ** 3
db = sqlite3.connect(DATA / "db.sqlite", check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS doc(kind TEXT, id TEXT PRIMARY KEY, body TEXT, ts REAL)")
lock = threading.Lock()
jobs: queue.Queue = queue.Queue()


def put(kind, doc):
    with lock:
        db.execute("INSERT INTO doc VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                   (kind, doc["id"], json.dumps(doc, ensure_ascii=False), time.time()))
        db.commit()
    return doc


def get(kind, id_):
    with lock:
        row = db.execute("SELECT body FROM doc WHERE kind=? AND id=?", (kind, id_)).fetchone()
    if not row:
        raise HTTPException(404, "Tapılmadı")
    return json.loads(row[0])


def all_(kind):
    with lock:
        rows = db.execute("SELECT body FROM doc WHERE kind=? ORDER BY ts DESC", (kind,)).fetchall()
    return [json.loads(r[0]) for r in rows]


def new_id():
    return uuid.uuid4().hex[:12]


def safe_id(s):
    if not re.fullmatch(r"[0-9a-f]{12}", s or ""):
        raise HTTPException(400, "Yanlış id")
    return s


def asset_path(id_):
    return DATA / "assets" / f"{safe_id(id_)}.png"


def timeline(p):
    items = list(p["items"])
    for t in all_("trigger"):
        items.append({"id": "t" + t["id"], "asset": t["asset"], "phrases": t["phrases"], "kind": "image",
                      "position": "bottom", "repeat": True, "duration": 3, **p["overrides"].get("t" + t["id"], {})})
    if p.get("client"):
        try:
            c = get("client", p["client"])
            if c.get("logo"):
                items.append({"id": "logo", "asset": c["logo"], "phrases": [c["name"], *c["aliases"]],
                              "kind": "logo", "position": "top", "repeat": True, "duration": 3,
                              **p["overrides"].get("logo", {})})
        except HTTPException:
            pass
    items = [i for i in items if not i.get("off")]
    overlays, missing = schedule(items, p["words"], p["duration"])
    own = {i["id"] for i in p["items"]} | {"logo"}
    return {"overlays": overlays, "missing": [m for m in missing if m in own]}


def current_video(folder):
    voiced = folder / "voiced.mp4"
    return voiced if voiced.exists() else folder / "base.mp4"


def job(kind, pid):
    p = get("project", pid)
    folder = DATA / "projects" / pid
    base = folder / "base.mp4"
    if kind in ("prepare", "voice"):
        if kind == "prepare":
            media.normalize(DATA / "uploads" / p["upload"], base, p["format"], p["fit"])
        voiced = folder / "voiced.mp4"
        voiced.unlink(missing_ok=True)
        if (folder / "voice").exists():
            media.add_voice(base, folder / "voice", voiced)
        source = current_video(folder)
        p["duration"] = media.probe(source)["duration"]
        names = [x for t in all_("trigger") for x in t["phrases"]]  # modelə gözlənilən sözlər
        if p.get("client"):
            c = get("client", p["client"])
            names = [c["name"], *c["aliases"], *names]
        hint = ", ".join(names[:30])
        p["words"], p["detected"] = media.transcribe(source, p["language"], hint)
        p["status"] = "ready"
        (DATA / "uploads" / p["upload"]).unlink(missing_ok=True)
    else:
        overlays = timeline(p)["overlays"]
        for o in overlays:
            o["path"] = asset_path(o["asset"])
        music = folder / "music" if (folder / "music").exists() else None
        media.render(current_video(folder), folder / "out.mp4", folder, p["format"], p["words"], overlays,
                     p["style"], p["captions"], p["outro"], music, p.get("music_volume", 20))
        p = get("project", pid)
        p["status"] = "done"
    put("project", p)


def worker():
    while True:
        kind, pid = jobs.get()
        try:
            job(kind, pid)
        except Exception as e:  # istifadəçiyə göstərilir
            p = get("project", pid)
            p.update(status="error", error=str(e)[-400:])
            put("project", p)


app = FastAPI(title="Reklam Studio")
threading.Thread(target=worker, daemon=True).start()
for stale in all_("project"):  # server yenidən başlayanda yarımçıq işlər
    if stale["status"] in ("preparing", "rendering"):
        put("project", {**stale, "status": "error", "error": "Server yenidən başladı, təkrar cəhd edin"})


# quraşdırma üçün lazım olan fayllar: brauzer onları parolsuz istəyir, içlərində məlumat yoxdur
PUBLIC = {"/manifest.json", "/icon.png", "/icon-192.png", "/logo.svg"}


def same(a, b):
    return secrets.compare_digest(a.encode(), b.encode())


@app.middleware("http")
async def auth(request: Request, call_next):
    password = os.getenv("APP_PASSWORD")
    if not password or request.url.path in PUBLIC:
        return await call_next(request)
    token = hashlib.sha256(("studio:" + password).encode()).hexdigest()
    key = request.query_params.get("key")
    if key and request.url.path == "/" and same(key, password):  # dəvət linki
        response = RedirectResponse("/", status_code=303)
        response.set_cookie("studio", token, max_age=365 * 86400, httponly=True, samesite="lax",
                            secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https")
        return response
    if same(request.cookies.get("studio", ""), token):
        return await call_next(request)
    try:
        given = base64.b64decode(request.headers.get("authorization", "")[6:]).decode().split(":", 1)[1]
    except Exception:
        given = ""
    if not same(given, password):
        return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Reklam Studio"'})
    return await call_next(request)


# ---- hissə-hissə yükləmə (internet kəsiləndə davam edir) ----
@app.post("/api/uploads")
def upload_init():
    id_ = new_id()
    (DATA / "uploads" / id_).touch()
    return {"id": id_}


@app.get("/api/uploads/{id_}")
def upload_offset(id_: str):
    f = DATA / "uploads" / safe_id(id_)
    return {"offset": f.stat().st_size if f.exists() else 0}


@app.put("/api/uploads/{id_}")
async def upload_chunk(id_: str, offset: int, request: Request):
    f = DATA / "uploads" / safe_id(id_)
    if not f.exists():
        raise HTTPException(404, "Yükləmə tapılmadı")
    if offset != f.stat().st_size:
        raise HTTPException(409, "offset")
    body = await request.body()
    if offset + len(body) > MAX_UPLOAD:
        raise HTTPException(413, "Fayl çox böyükdür")
    with f.open("ab") as out:
        out.write(body)
    return {"offset": f.stat().st_size}


@app.post("/api/assets")
def add_asset(file: UploadFile):
    id_ = new_id()
    try:
        img = Image.open(file.file)
        from PIL import ImageOps
        img = ImageOps.exif_transpose(img).convert("RGBA")
        img.thumbnail((1600, 1600))
        img.save(asset_path(id_))
    except Exception:
        raise HTTPException(400, "Şəkil oxunmadı (JPG, PNG və ya WEBP göndərin)")
    return {"id": id_}


@app.get("/api/assets/{id_}")
def show_asset(id_: str):
    return FileResponse(asset_path(id_))


def clean_list(values):
    return [v.strip() for v in values if isinstance(v, str) and v.strip()]


@app.get("/api/clients")
def clients():
    return all_("client")


@app.post("/api/clients")
def add_client(body: dict):
    if not str(body.get("name", "")).strip():
        raise HTTPException(400, "Ad lazımdır")
    return put("client", {"id": new_id(), "name": body["name"].strip(), "aliases": clean_list(body.get("aliases", [])),
                          "logo": body.get("logo"), "phone": str(body.get("phone", ""))})


@app.get("/api/triggers")
def triggers():
    return all_("trigger")


@app.post("/api/triggers")
def add_trigger(body: dict):
    phrases = clean_list(body.get("phrases", []))
    if not phrases:
        raise HTTPException(400, "Açar söz lazımdır")
    asset_path(body.get("asset"))
    return put("trigger", {"id": new_id(), "phrases": phrases, "asset": body["asset"]})


def save_order(body, old):
    try:
        doc = orders.clean(body, old)
    except (ValueError, TypeError) as e:
        known = ("Ad lazımdır", "Yanlış qiymət", "Yanlış status")
        raise HTTPException(400, str(e) if str(e) in known else "Yanlış məlumat")
    return put("order", doc)


@app.get("/api/orders")
def list_orders():
    items = all_("order")
    return {"items": sorted(items, key=lambda o: (o["status"] == "paylasilib", o["publish"] or o["deadline"] or "9999")),
            "report": orders.report(items)}


@app.post("/api/orders")
def add_order(body: dict):
    return save_order(body, {"id": new_id()})


@app.put("/api/orders/{id_}")
def edit_order(id_: str, body: dict):
    return save_order(body, get("order", safe_id(id_)))


@app.delete("/api/{kind}/{id_}")
def delete(kind: str, id_: str):
    if kind not in ("clients", "triggers", "orders"):
        raise HTTPException(404)
    with lock:
        db.execute("DELETE FROM doc WHERE kind=? AND id=?", (kind[:-1], id_))
        db.commit()
    return {}


@app.get("/api/projects")
def projects():
    return [{k: p.get(k) for k in ("id", "title", "status", "format")} for p in all_("project")]


@app.post("/api/projects")
def add_project(body: dict):
    upload = safe_id(body.get("upload"))
    src = DATA / "uploads" / upload
    try:
        media.probe(src)
    except Exception:
        raise HTTPException(400, "Video oxunmadı")
    if body.get("format") not in media.SIZES:
        raise HTTPException(400, "Format 9:16 və ya 16:9 olmalıdır")
    pid = new_id()
    (DATA / "projects" / pid).mkdir()
    p = put("project", {"id": pid, "title": str(body.get("title") or "Video")[:80], "upload": upload,
                        "client": body.get("client") or None, "format": body["format"],
                        "fit": "crop" if body.get("fit") == "crop" else "blur",
                        "language": body.get("language") if body.get("language") in ("az", "ru") else None,
                        "style": "klassik", "music_volume": 20, "captions": True, "outro": "", "items": [], "overrides": {},
                        "words": [], "duration": 0, "status": "preparing"})
    jobs.put(("prepare", pid))
    return p


@app.get("/api/projects/{pid}")
def project(pid: str):
    p = get("project", safe_id(pid))
    if p["status"] != "preparing" and p["duration"]:
        p.update(timeline(p))
    folder = DATA / "projects" / pid
    p["has_voice"], p["has_music"] = (folder / "voice").exists(), (folder / "music").exists()
    return p


@app.put("/api/projects/{pid}")
def update_project(pid: str, body: dict):
    p = get("project", safe_id(pid))
    if "music_volume" in body:
        try:
            body["music_volume"] = min(max(int(body["music_volume"]), 0), 100)
        except (TypeError, ValueError):
            raise HTTPException(400, "Yanlış səs səviyyəsi")
    for key in ("words", "items", "overrides", "style", "captions", "outro", "music_volume"):
        if key in body:
            p[key] = body[key]
    for item in p["items"]:
        asset_path(item.get("asset"))
    put("project", p)
    return project(pid)


def save_audio(file, dst):
    tmp = dst.with_suffix(".tmp")
    data = file.file.read(50 * 1024 * 1024 + 1)
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(413, "Fayl çox böyükdür")
    tmp.write_bytes(data)
    if not media.has_audio(tmp):
        tmp.unlink()
        raise HTTPException(400, "Audio oxunmadı (MP3 göndərin)")
    tmp.replace(dst)


def idle_project(pid):
    p = get("project", safe_id(pid))
    if p["status"] in ("preparing", "rendering"):
        raise HTTPException(409, "Əvvəlki iş bitməyib")
    if not (DATA / "projects" / pid / "base.mp4").exists():
        raise HTTPException(409, "Video hazır deyil")
    return p


def redo_speech(p):
    put("project", {**p, "status": "preparing", "error": None})
    jobs.put(("voice", p["id"]))
    return {}


@app.post("/api/projects/{pid}/voice")
def add_voice(pid: str, file: UploadFile):
    p = idle_project(pid)
    save_audio(file, DATA / "projects" / pid / "voice")
    return redo_speech(p)


@app.delete("/api/projects/{pid}/voice")
def remove_voice(pid: str):
    p = idle_project(pid)
    (DATA / "projects" / pid / "voice").unlink(missing_ok=True)
    return redo_speech(p)


@app.post("/api/projects/{pid}/music")
def add_music(pid: str, file: UploadFile):
    get("project", safe_id(pid))
    save_audio(file, DATA / "projects" / pid / "music")
    return {}


@app.delete("/api/projects/{pid}/music")
def remove_music(pid: str):
    get("project", safe_id(pid))
    (DATA / "projects" / pid / "music").unlink(missing_ok=True)
    return {}


@app.get("/api/projects/{pid}/music")
def play_music(pid: str):
    f = DATA / "projects" / safe_id(pid) / "music"
    if not f.exists():
        raise HTTPException(404)
    return FileResponse(f, media_type="audio/mpeg")


@app.post("/api/projects/{pid}/render")
def start_render(pid: str):
    p = get("project", safe_id(pid))
    if p["status"] in ("preparing", "rendering"):
        raise HTTPException(409, "Əvvəlki iş bitməyib")
    if not (DATA / "projects" / pid / "base.mp4").exists():
        raise HTTPException(409, "Video hazır deyil")
    put("project", {**p, "status": "rendering", "error": None})
    jobs.put(("render", pid))
    return {}


@app.get("/api/projects/{pid}/{name}")
def video(pid: str, name: str, download: bool = False):
    if name not in ("current.mp4", "out.mp4"):
        raise HTTPException(404)
    folder = DATA / "projects" / safe_id(pid)
    f = current_video(folder) if name == "current.mp4" else folder / name
    if not f.exists():
        raise HTTPException(404)
    return FileResponse(f, media_type="video/mp4", filename=f"reklam-{pid}.mp4" if download else None)


app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="static")
