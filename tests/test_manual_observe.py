"""Opt-in visible manual fixture smoke, not the isolated GUI release gate.

Only interacts with a disposable uniquely titled fixture created by this process.
No screenshots, external apps, global shortcuts, or background desktop access.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
from concurrent.futures import ThreadPoolExecutor
import json
import math
import statistics
from pathlib import Path
import subprocess
import tempfile
import time
import uuid

from test_gesture_contracts import (
    McpProcess, ROOT, CREATE_NO_WINDOW, assert_pipe_absent,
    initialize_legacy, query_pipe_name, require, sha256_file,
)
from test_gesture_gui import read_fixture, stop_owned


def status_of(data):
    return data.get("Status", data.get("status"))


def details_of(data):
    return data.get("Details", data.get("details", {})) or {}


def call(client, identifier, action, args, allow_error=False):
    reply = client.request(identifier, "tools/call", {
        "name": "fast_desktop_" + action, "arguments": args,
    }, timeout=12)
    result = reply.get("result", {})
    require(result.get("isError") is False or allow_error, f"{action} rejected")
    content = result.get("content", [])
    require(len(content) == 1 and content[0]["type"] == "text", "Invalid MCP payload")
    wire = content[0]["text"]
    return json.loads(wire), len(wire.encode("utf-8"))


def worker_children(parent):
    """Return only the owned daemon's fast-desktop child PIDs (not other apps)."""
    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = k.CreateToolhelp32Snapshot(2, 0)
    require(handle not in (None, ctypes.c_void_p(-1).value), "Process snapshot unavailable")
    try:
        e = Entry()
        e.dwSize = ctypes.sizeof(e)
        children = []
        valid = k.Process32FirstW(handle, ctypes.byref(e))
        while valid:
            if e.th32ParentProcessID == parent and e.szExeFile.lower() == "fast-desktop.exe":
                children.append(int(e.th32ProcessID))
            valid = k.Process32NextW(handle, ctypes.byref(e))
        return children
    finally:
        k.CloseHandle(handle)


def terminate_owned_worker(parent, pid):
    require(worker_children(parent)==[pid], "Owned observer no longer uniquely identified")
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = k.OpenProcess(0x00100001, False, pid)
    require(bool(handle), "Could not open owned test worker")
    try:
        require(worker_children(parent)==[pid], "Owned worker identity changed")
        require(k.TerminateProcess(handle, 7), "Worker crash simulation failed")
        require(k.WaitForSingleObject(handle,2000)==0, "Worker did not exit")
    finally:
        k.CloseHandle(handle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ack-visible-demo", action="store_true")
    parser.add_argument("--check-warm-worker", action="store_true")
    parser.add_argument("--exact-selector", action="store_true")
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    if not args.ack_visible_demo:
        parser.error("Explicit authorization for a visible owned fixture is required.")
    require(not args.evidence.exists(), "Do not overwrite previous evidence")
    exe = args.exe.resolve(strict=True)
    pipe = query_pipe_name(exe)
    assert_pipe_absent(pipe)
    report = {"scope": "owned visible fixture, two independent MCP clients; not isolated GUI certification",
              "binary_sha256": sha256_file(exe), "checks": {}, "result": "FAIL"}
    checks = report["checks"]
    daemon = app = None
    title = "FastDesktop_Manual_" + uuid.uuid4().hex
    try:
        with tempfile.TemporaryDirectory(prefix="fast-desktop-manual-") as directory:
            state = Path(directory) / "state.json"
            try:
                daemon = subprocess.Popen([str(exe), "daemon"], stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
                # Explicitly show the owned interactive fixture normally (not topmost).
                startup = subprocess.STARTUPINFO()
                startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startup.wShowWindow = 1  # SW_SHOWNORMAL
                app = subprocess.Popen(["powershell.exe", "-NoProfile", "-STA", "-File",
                    str(ROOT / "tests/ManualFixture.ps1"), "-DemoTitle", title,
                    "-StatePath", str(state)], stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    startupinfo=startup)
                data = read_fixture(state, app.pid, title)
                with McpProcess(exe) as a, McpProcess(exe) as b:
                    initialize_legacy(a)
                    initialize_legacy(b)
                    ready, _ = call(a, "ready", "status", {})
                    require(ready.get("pid") == daemon.pid, "Wrong daemon")
                    checks["owned_daemon"] = True

                    def owned(client, identifier):
                        windows, _ = call(client, identifier, "list_windows", {})
                        matches = [w for w in windows if w.get("Title") == title and
                                   w.get("ProcessId") == app.pid and w.get("Hwnd") == data["hwnd"]]
                        require(len(matches) == 1, "Fixture not uniquely identified")
                        return matches[0]

                    deadline = time.monotonic() + 5
                    while True:
                        try:
                            owned(a, "find")
                            break
                        except AssertionError:
                            if time.monotonic() >= deadline:
                                raise
                            time.sleep(.15)
                    target = {"window": f"hwnd:{data['hwnd']}:{app.pid}" if args.exact_selector else title}
                    focus, _ = call(a, "focus", "focus", {"query": title}, allow_error=True)
                    require(status_of(focus) == "VERIFIED" and details_of(focus).get("hwnd") == data["hwnd"],
                            "Normal activation denied; no input sent. Rerun with the fixture active.")
                    checks["foreground"] = True

                    def observe(client, ident):
                        started = time.perf_counter()
                        result, size = call(client, ident, "inspect_window", target)
                        elapsed = (time.perf_counter()-started)*1000
                        view = details_of(result)
                        require(status_of(result) == "VERIFIED" and view.get("hwnd") == data["hwnd"]
                                and view.get("processId") == app.pid, "Wrong observation identity")
                        require(view.get("maxNodes") == 24 and view.get("maxDepth") == 3,
                                "Unexpected default observation bounds")
                        require("SYNTHETIC_EDIT_CANARY" not in json.dumps(view)
                                and "SYNTHETIC_PASSWORD_CANARY" not in json.dumps(view), "Private canary leak")
                        button = [e for e in view["elements"] if e.get("name") == "Run demo"]
                        require(len(button) == 1, "Unambiguous test control missing")
                        return view, button[0], size, result["DurationMs"], elapsed

                    cold=observe(a,"cold")
                    report["cold_observe_ms"]={"action":cold[3],"mcp_round_trip":cold[4]}
                    observer_pid=None
                    if args.check_warm_worker:
                        children=worker_children(daemon.pid)
                        require(len(children)==1,"Read-only observer not retained")
                        observer_pid=children[0]
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        one = pool.submit(observe, a, "observe-a")
                        two = pool.submit(observe, b, "observe-b")
                        va, ba, sa, _, _ = one.result()
                        vb, bb, sb, _, _ = two.result()
                    require(ba["enabled"] and bb["enabled"], "Control not enabled")
                    checks["two_clients_read_same_fixture"] = True
                    checks["private_canaries_absent"] = True
                    report["payload_bytes"] = [sa, sb]
                    report["visited_nodes"] = [va["visitedNodes"], vb["visitedNodes"]]
                    samples=[observe(a,"warm-"+str(i)) for i in range(30)]
                    def stats(values):
                        values=sorted(values)
                        return {"p50_ms":statistics.median(values),"p95_ms":values[math.ceil(.95*len(values))-1]}
                    report["warm_observe"]={"samples":len(samples),
                        "action":stats([v[3] for v in samples]),"mcp_round_trip":stats([v[4] for v in samples])}
                    if args.check_warm_worker:
                        require(worker_children(daemon.pid)==[observer_pid],"Worker not reused")
                        checks["observer_reused"] = True
                        # Exceed the worker's maximum request budget; no stale tree cache.
                        for i in range(130):
                            observe(a,"rotation-"+str(i))
                        replacement=worker_children(daemon.pid)
                        require(len(replacement)==1 and observer_pid not in replacement,"Worker not recycled")
                        checks["observer_recycled"] = True
                        terminate_owned_worker(daemon.pid,replacement[0])
                        observe(a,"recovered-after-worker-exit")
                        replacement2=worker_children(daemon.pid)
                        require(len(replacement2)==1 and replacement2!=replacement,"Worker not recreated")
                        checks["observer_restart_after_exit"] = True
                        # Deterministically stall ONLY the verified child of
                        # our owned test daemon. psutil is an optional local
                        # QA dependency, not a product runtime dependency.
                        import psutil
                        stalled_child=psutil.Process(replacement2[0])
                        require(stalled_child.ppid()==daemon.pid and
                                stalled_child.name().lower()=="fast-desktop.exe","Wrong test child")
                        stalled_child.suspend()
                        try:
                            began=time.monotonic()
                            stalled,_=call(a,"stall","inspect_window",{**target,"timeoutMs":300},allow_error=True)
                            report["stalled_observe"]={"status":status_of(stalled),"elapsed_ms":(time.monotonic()-began)*1000}
                            require(status_of(stalled)=="FAILED" and
                                    stalled.get("ErrorCode")=="OBSERVATION_UNAVAILABLE","Stalled observer yielded a snapshot")
                            require(report["stalled_observe"]["elapsed_ms"]<1300,"Deadline recovery exceeded bound")
                            require(not worker_children(daemon.pid),"Timed-out observer survived")
                            checks["stalled_observer_terminated"] = True
                        finally:
                            # Never leave an owned suspended process behind
                            # even if the implementation fails this assertion.
                            if stalled_child.is_running() and stalled_child.ppid()==daemon.pid:
                                stalled_child.resume()
                        observe(a,"after-stall")
                        checks["fresh_observation_after_stall"] = True
                    click, _ = call(a, "click", "click_element",
                                    {"window": title, "element": ba["name"]}, allow_error=True)
                    report["click_status"] = status_of(click)
                    report["click_error"] = click.get("ErrorCode", click.get("errorCode"))
                    if status_of(click) not in ("DISPATCHED", "VERIFIED"):
                        report["click_count_after_rejection"] = read_fixture(state, app.pid, title)["clicks"]
                        raise AssertionError("Click not dispatched; do not replay: " + str(report["click_error"]))
                    read_fixture(state, app.pid, title, predicate=lambda d: d["clicks"] == 1)
                    checks["independent_single_click"] = True
                    _, after, _, _, _ = observe(b, "after")
                    require(after["enabled"] is False, "Other client did not observe disabled button")
                    checks["other_client_verified_effect"] = True

                    (Path(directory) / "minimize.signal").touch()
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline:
                        w = owned(a, "minimized")
                        if w["IsMinimized"] and not w["IsForeground"]:
                            break
                        time.sleep(.15)
                    else:
                        raise AssertionError("Fixture did not self-minimize")
                    for action, payload in (("inspect_window", target),
                                            ("click_element", {"window": title, "element": ba["name"]})):
                        rejected, _ = call(b, "lost-" + action, action, payload, allow_error=True)
                        require(rejected.get("ErrorCode") == "TARGET_NOT_FOREGROUND", "Background action not rejected")
                    read_fixture(state, app.pid, title, predicate=lambda d: d["clicks"] == 1)
                    checks["background_read_and_click_rejected"] = True
                    restore, _ = call(a, "restore", "focus", {"query": title}, allow_error=True)
                    if status_of(restore) == "VERIFIED":
                        w = owned(a, "restored")
                        require(w["IsForeground"] and not w["IsMinimized"], "Restore state mismatch")
                        observe(b, "restored-observe")
                        report["restore"] = "VERIFIED"
                    else:
                        require(restore.get("ErrorCode") in ("FOREGROUND_LOCK_PREVENTED", "TARGET_RESTORE_INCOMPLETE", "UNKNOWN_OUTCOME")
                                and details_of(restore).get("requiresUserActivation") is True,
                                "Unexpected restore response")
                        report["restore"] = "USER_ACTIVATION_REQUIRED"
                    checks["safe_restore_outcome"] = True
            finally:
                remaining=worker_children(daemon.pid) if daemon is not None and args.check_warm_worker else []
                stop_owned(app)
                stop_owned(daemon)
                if remaining:
                    deadline=time.monotonic()+3
                    while worker_children(daemon.pid) and time.monotonic()<deadline:
                        time.sleep(.05)
                    require(not worker_children(daemon.pid),"Observer orphaned after daemon stop")
                    checks["observer_job_cleanup"] = True
        assert_pipe_absent(pipe)
        checks["owned_processes_stopped"] = True
        report["result"] = "PASS"
    except Exception as exc:
        report["error"] = str(exc)
    finally:
        args.evidence.parent.mkdir(parents=True, exist_ok=True)
        with args.evidence.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(json.dumps(report, indent=2))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
