"""Child process for one build: hard memory cap, below-normal priority, progress to a JSONL file.

    python -m core.runjob <job_dir>      # job_dir/job.json -> progress.jsonl, result.json
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path


def main(job_dir: Path):
    from . import memguard
    cap = memguard.default_cap()
    capped = memguard.limit_current_process(cap)
    try:
        if sys.platform == "win32":
            import psutil
            psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            import os
            os.nice(10)
    except Exception:  # noqa: BLE001
        pass
    job = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    o = job["opts"]
    prog_f = open(job_dir / "progress.jsonl", "a", encoding="utf-8")
    t0 = time.time()

    def prog(stage, msg, pct=None):
        rec = {"t": round(time.time() - t0, 1), "stage": stage, "msg": msg, "pct": pct,
               "rss_gb": round(memguard.rss_gb(), 2)}
        prog_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        prog_f.flush()

    prog("start", f"Memory cap {cap / 2 ** 30:.0f} GB" if capped else
         "No hard memory cap on this OS", 1)
    prog("start", "Below-normal priority", 1)
    result = {"ok": False}
    try:
        from . import export, options
        from .build import Builder
        b = Builder(o, progress=prog).run()
        colors = {l["key"]: (o.get("colors") or {}).get(l["key"], l["color"]) for l in options.LAYERS}
        names = {l["key"]: l["name"]["en"] for l in options.LAYERS}
        files = export.export_all(b, job_dir, colors, names, log=lambda m: prog("export", m, 95))
        result = {"ok": True, "files": files, "report": b.report}
        prog("done", "Done", 100)
    except MemoryError:
        result = {"ok": False, "error": f"Build stopped at the {cap / 2 ** 30:.0f} GB memory cap. "
                                        f"Reduce the frame, the detail level or the trees."}
        prog("error", result["error"])
    except Exception as e:  # noqa: BLE001
        result = {"ok": False, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()}
        prog("error", result["error"])
    (job_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, default=str), encoding="utf-8")
    prog_f.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
