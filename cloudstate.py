"""Shared state in Upstash Redis (free tier) for the PC and GitHub Actions runs. No videos are stored here:
videos live only on the PC, which uploads them to YouTube itself.

Only active when CLOUD_STATE=1. Needs KV_REST_API_URL and KV_REST_API_TOKEN.
  pull_state()     start of a run: queue, history, schedule, YouTube sign-in, PC requests
  push_state()     end of a run: merges into the latest shared copy; only items THIS run changed overwrite
  ensure_media(q)  the Short's video on this machine (only the PC has videos)
Keys are "shorts:<relative path>", e.g. "shorts:auto/queue.json".
"""
import json, os, sys, urllib.request
from pathlib import Path

from common import DATA, QUEUE, STATE, load, save, log

ON = os.environ.get("CLOUD_STATE") == "1"
FILES = ["auto/queue.json", "auto/state.json", "auto/schedule.json", "youtube/token_agent.json",
         "auto/clip_requests.json", "auto/clip_status.json", "auto/pc_actions.json"]
REQUESTS = "auto/clip_requests.json"   # dashboard "check now" / "clip this link" -> picked up by the PC
STATUS = "auto/clip_status.json"       # written by the PC while it clips -> shown on the dashboard
PC_ACTIONS = "auto/pc_actions.json"    # dashboard actions that need the video file (remove music) -> PC
PULLED = DATA / ".pulled"              # copies as they were at pull time (to see what this run changed)


def _kv(*cmd):
    req = urllib.request.Request(os.environ["KV_REST_API_URL"], data=json.dumps(cmd).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {os.environ['KV_REST_API_TOKEN']}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())["result"]


def kv_get(rel):
    return _kv("GET", "shorts:" + rel)


def kv_set(rel, text):
    _kv("SET", "shorts:" + rel, text)


def remote_json(rel, default=None):
    v = kv_get(rel)
    return json.loads(v) if v else default


def put_json(rel, data):
    f = DATA / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    save(f, data)
    kv_set(rel, f.read_text(encoding="utf-8"))


def pull_state():
    if not ON:
        return
    for rel in FILES:
        v = kv_get(rel)
        for base in (DATA, PULLED):
            f = base / rel
            if v is None:
                f.unlink(missing_ok=True)
            else:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(v, encoding="utf-8")
    log("cloud: state pulled")


def ensure_media(q):
    f = DATA / q["file"]
    return f if f.exists() else None


def _merge_list(rel, key="id"):
    """Latest shared list + this run's own changes (new items, or items that differ from the pulled copy)."""
    mine = load(DATA / rel, [])
    before = {x[key]: x for x in load(PULLED / rel, [])}
    changed = {x[key]: x for x in mine if before.get(x[key]) != x}
    latest = remote_json(rel, [])
    merged = [changed.pop(x[key], x) for x in latest] + list(changed.values())
    return merged


def push_state():
    if not ON:
        return
    queue = _merge_list("auto/queue.json")
    save(QUEUE, queue)
    kv_set("auto/queue.json", QUEUE.read_text(encoding="utf-8"))

    mine, before = load(STATE, {"streams": {}, "runs": []}), load(PULLED / "auto/state.json", {"streams": {}, "runs": []})
    latest = remote_json("auto/state.json", {"streams": {}, "runs": []})
    for vid, s in mine.get("streams", {}).items():
        if before.get("streams", {}).get(vid) != s:
            latest.setdefault("streams", {})[vid] = s
    known = {json.dumps(r, sort_keys=True) for r in latest.get("runs", [])}
    new_runs = [r for r in mine.get("runs", []) if json.dumps(r, sort_keys=True) not in known
                and r not in before.get("runs", [])]
    latest["runs"] = (latest.get("runs", []) + new_runs)[-50:]
    save(STATE, latest)
    kv_set("auto/state.json", STATE.read_text(encoding="utf-8"))

    for rel in ("auto/schedule.json", "youtube/token_agent.json"):
        f = DATA / rel
        if f.exists() and f.read_text(encoding="utf-8") != ((PULLED / rel).read_text(encoding="utf-8") if (PULLED / rel).exists() else None):
            kv_set(rel, f.read_text(encoding="utf-8"))
    for rel in (REQUESTS, PC_ACTIONS):  # request lists: add what this run queued, drop what it handled
        mine_l, before_l = load(DATA / rel, []), load(PULLED / rel, [])
        added = [r for r in mine_l if r not in before_l]
        handled = [r for r in before_l if r not in mine_l]
        latest_l = [r for r in remote_json(rel, []) if r not in handled] + added
        if added or handled:
            put_json(rel, latest_l)
    log("cloud: state pushed")


if __name__ == "__main__":  # python cloudstate.py pull|push   |   put <key path> <local file>
    if sys.argv[1] == "put":
        kv_set(sys.argv[2], Path(sys.argv[3]).read_text(encoding="utf-8"))
        print(f"stored {sys.argv[2]}")
    else:
        {"pull": pull_state, "push": push_state}[sys.argv[1]]()
