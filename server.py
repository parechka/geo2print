"""geo2print — local web tool: map frame -> printable city tile.

    python server.py            # http://127.0.0.1:8765
    python server.py --open     # ...and open it in the default browser

Every build runs in a separate child process with a hard memory cap (Windows Job Object,
Linux RLIMIT_AS) and low priority, so a runaway boolean can never freeze the machine.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
import uuid

import requests
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from core import memguard, options
from core.common import OUT, ROOT, UA

app = FastAPI(title="geo2print")
JOBS: dict[str, dict] = {}
QUEUE: "queue.Queue[str]" = queue.Queue()


def _tail(job, path, pos):
    if not path.exists():
        return pos
    with open(path, encoding="utf-8") as f:
        f.seek(pos)
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            job["log"].append(rec)
            if rec.get("pct") is not None:
                job["pct"] = rec["pct"]
            job["stage"] = rec.get("stage", job["stage"])
        return f.tell()


def worker():
    while True:
        jid = QUEUE.get()
        job = JOBS[jid]
        if job.get("cancel"):
            job["state"] = "cancelled"
            continue
        jdir = OUT / jid
        jdir.mkdir(parents=True, exist_ok=True)
        (jdir / "job.json").write_text(json.dumps({"opts": job["opts"]}, ensure_ascii=False), encoding="utf-8")
        job["state"] = "running"
        job["started"] = time.time()
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        proc = subprocess.Popen([sys.executable, "-m", "core.runjob", str(jdir)], cwd=ROOT,
                                stdout=subprocess.DEVNULL, stderr=open(jdir / "stderr.txt", "w"),
                                creationflags=flags)
        pos = 0
        while proc.poll() is None:
            pos = _tail(job, jdir / "progress.jsonl", pos)
            if job.get("cancel"):
                proc.kill()
                break
            time.sleep(0.3)
        pos = _tail(job, jdir / "progress.jsonl", pos)
        job["finished"] = time.time()
        if job.get("cancel"):
            job["state"] = "cancelled"
            continue
        rf = jdir / "result.json"
        if rf.exists():
            res = json.loads(rf.read_text(encoding="utf-8"))
            if res.get("ok"):
                res["sizes"] = {f: (jdir / f).stat().st_size for f in res.get("files", []) if (jdir / f).exists()}
                job["result"] = res
                job["state"] = "done"
                job["pct"] = 100
            else:
                job["state"] = "error"
                job["error"] = res.get("error")
        else:
            job["state"] = "error"
            job["error"] = (f"Build process ended unexpectedly (exit {proc.returncode}). Most likely it hit the "
                            f"{memguard.default_cap() / 2 ** 30:.0f} GB memory cap — reduce frame size, detail or trees.")


threading.Thread(target=worker, daemon=True).start()


@app.get("/api/schema")
def api_schema():
    return options.schema()


@app.post("/api/build")
def api_build(opts: dict):
    jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    JOBS[jid] = {"id": jid, "state": "queued", "opts": opts, "log": [], "pct": 0, "stage": "queued"}
    QUEUE.put(jid)
    return {"id": jid}


@app.get("/api/jobs/{jid}")
def api_job(jid: str, since: int = 0):
    j = JOBS.get(jid)
    if not j:
        raise HTTPException(404, "unknown job")
    out = {k: v for k, v in j.items() if k not in ("opts", "log")}
    out["log"] = j["log"][since:]
    out["log_len"] = len(j["log"])
    return out


@app.post("/api/jobs/{jid}/cancel")
def api_cancel(jid: str):
    if jid in JOBS:
        JOBS[jid]["cancel"] = True
    return {"ok": True}


@app.get("/api/jobs/{jid}/files/{name}")
def api_file(jid: str, name: str):
    base = (OUT / jid).resolve()
    p = (base / name).resolve()
    if not str(p).startswith(str(base)) or not p.exists():
        raise HTTPException(404, "no such file")
    return FileResponse(p, filename=f"geo2print_{jid}_{name}")


@app.get("/api/geocode")
def api_geocode(q: str, lang: str = "en"):
    r = requests.get("https://nominatim.openstreetmap.org/search",
                     params={"q": q, "format": "jsonv2", "limit": 6, "accept-language": lang},
                     headers={"User-Agent": UA}, timeout=20)
    r.raise_for_status()
    return [{"name": x.get("display_name"), "lat": float(x["lat"]), "lon": float(x["lon"]),
             "type": x.get("type")} for x in r.json()]


@app.get("/api/env")
def api_env():
    tot, _ = memguard.total_ram()
    return {"mem_cap_gb": round(memguard.default_cap() / 2 ** 30, 1),
            "ram_gb": round(tot / 2 ** 30, 1)}


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")

if __name__ == "__main__":
    port = int(os.environ.get("GEO2PRINT_PORT", "8765"))
    url = f"http://127.0.0.1:{port}"
    print(f"geo2print: {url}  (Ctrl+C to stop)", flush=True)
    if "--open" in sys.argv:
        import webbrowser
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
