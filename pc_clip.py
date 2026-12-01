"""The PC's hourly run (Task Scheduler, via auto/pc_clip.ps1).

YouTube only accepts stream downloads from the home connection, and videos stay on this PC (nothing big goes
to the cloud), so the PC: finds + clips new GTA 6 streams, uploads Shorts to YouTube (scheduled), and does
"remove music" fixes. GitHub Actions keeps the dashboard and YouTube statuses up to date 24/7.
Shared state (queue, history, requests) lives in Upstash Redis; see cloudstate.py.
"""
import os, sys, threading
from pathlib import Path

os.environ.setdefault("CLOUD_STATE", "1")
os.environ.setdefault("SHORTS_DATA", str(Path(__file__).resolve().parent.parent / "cloud_data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cloudstate  # noqa: E402
from common import DATA, load, log, now, running, save  # noqa: E402


def status(**kw):
    try:
        cloudstate.put_json(cloudstate.STATUS, {"updated": now(), **kw})
    except Exception as e:
        log(f"pc: could not report status: {e}")


def main():
    if running():
        log("pc: a clip run is already going")
        return
    cloudstate.pull_state()
    import auto_clip  # after pull: it reads config + cookies at import
    import agent
    run_start = now()
    req_file = DATA / cloudstate.REQUESTS
    reqs = load(req_file, [])
    jobs = [r.get("url") for r in reqs] or [None]
    trigger = "dashboard" if reqs else "schedule"
    status(running=True, started=run_start, trigger=trigger, url=jobs[0], step="starting")

    stop = threading.Event()

    def heartbeat():  # the dashboard shows what the PC is doing
        while not stop.wait(240):
            lock = load(auto_clip.LOCK, {})
            status(running=True, started=run_start, trigger=trigger, url=lock.get("url"), step=lock.get("step", "clipping"))
    threading.Thread(target=heartbeat, daemon=True).start()

    try:
        status(running=True, started=run_start, trigger=trigger, step="uploading waiting Shorts")
        try:
            agent.main([])  # upload what's already waiting first: clipping a long stream can take an hour+
        except Exception as e:
            log(f"pc: upload before clipping failed: {e}")
        for url in dict.fromkeys(jobs):
            sys.argv = ["auto_clip.py", "--trigger", trigger] + (["--url", url] if url else [])
            try:
                auto_clip.main()
            finally:  # handled (even if it failed): don't repeat it every hour
                save(req_file, [r for r in load(req_file, []) if r.get("url") != url])
        status(running=True, started=run_start, trigger=trigger, step="uploading to YouTube")
        agent.main([])  # uploads new Shorts, does PC-only fixes, refreshes the dashboard
    finally:
        stop.set()
        cloudstate.push_state()
        status(running=False, finished=now())


if __name__ == "__main__":
    main()
