"""Memory profile of a build under a hard cap.

    python tools_profile.py '{"buildings_src":"yandex", ...}' [cap_gb]
"""
import json
import sys
import threading
import time

import psutil

from core import memguard

opts = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
cap = float(sys.argv[2]) if len(sys.argv) > 2 else 12
print("cap set:", memguard.limit_current_process(int(cap * 2 ** 30)), cap, "GB", flush=True)
p = psutil.Process()
p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if sys.platform == "win32" else 10)
state = {"stage": "start", "peak": {}, "t0": time.time()}


def sampler():
    while True:
        r = p.memory_info().rss / 2 ** 30
        st = state["stage"]
        state["peak"][st] = max(state["peak"].get(st, 0), r)
        time.sleep(0.1)


threading.Thread(target=sampler, daemon=True).start()


def prog(stage, msg, pct=None):
    prev = state["stage"]
    print(f"{time.time() - state['t0']:6.1f}s  rss {p.memory_info().rss / 2 ** 30:5.2f} GB  "
          f"(peak in prev '{prev}': {state['peak'].get(prev, 0):.2f})  [{stage}] {msg}", flush=True)
    state["stage"] = f"{stage}:{msg[:40]}"


from core.build import Builder  # noqa: E402

o = {"center_lat": 53.9062, "center_lon": 27.5532, "width_m": 1200}
o.update(opts)
try:
    b = Builder(o, progress=prog).run()
    print("OK", b.report["mesh"], flush=True)
except MemoryError as e:
    print("MEMORY CAP HIT at stage", state["stage"], flush=True)
print("PEAKS (GB):", json.dumps({k: round(v, 2) for k, v in state["peak"].items()}, ensure_ascii=False, indent=0))
