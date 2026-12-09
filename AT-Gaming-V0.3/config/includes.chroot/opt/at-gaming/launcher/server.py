#!/usr/bin/env python3
"""AT Gaming launcher backend (Python standard library only).

Serves the web UI on 127.0.0.1, scans ROM folders, launches emulators and keeps
recent/favorite state. Layout of ROMs:  ~/ROMs/<system>/...   (or any mounted
drive that has a ROMs/ folder, or a partition labelled AT_ROMS / ROMS / GAMES).
"""
import glob
import hashlib
import json
import mimetypes
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

BASE = Path(__file__).resolve().parent
WEB = BASE / "web"
HOME = Path(os.environ.get("AT_HOME") or Path.home())
CONFIG_DIR = HOME / ".config" / "at-gaming"
DATA_DIR = HOME / ".local" / "share" / "at-gaming"
LOG_DIR = HOME / ".cache" / "at-gaming"
STATE_FILE = CONFIG_DIR / "state.json"
HOST = "127.0.0.1"
PORT = int(os.environ.get("AT_PORT", "8765"))

EMU_DIRS = [DATA_DIR / "emulators", Path("/opt/at-gaming/emulators")]
CORE_DIRS = [
    DATA_DIR / "cores",
    Path("/opt/at-gaming/cores"),
    Path("/usr/lib/x86_64-linux-gnu/libretro"),
    Path("/usr/lib/libretro"),
]
SKIP_DIRS = {"media", "images", "covers", "boxart", "downloaded_media", "snaps", "saves", "states"}
COVER_EXTS = (".png", ".jpg", ".jpeg", ".webp")
COVER_SUBDIRS = ("", "media", "images", "covers", "boxart", "downloaded_media")


def log(*a):
    print("[at-launcher]", *a, file=sys.stderr, flush=True)


# --------------------------------------------------------------------- config
def load_config():
    cfg = json.loads((BASE / "systems.json").read_text(encoding="utf-8"))
    user = CONFIG_DIR / "systems.json"
    if user.exists():
        try:
            u = json.loads(user.read_text(encoding="utf-8"))
            by_id = {s["id"]: s for s in cfg["systems"]}
            for s in u.get("systems", []):
                if s.get("id") in by_id:
                    by_id[s["id"]].update(s)
                else:
                    cfg["systems"].insert(max(len(cfg["systems"]) - 1, 0), s)
            if "settings" in u:
                cfg["settings"] = u["settings"]
        except Exception as e:  # bad user file must not break the launcher
            log("ignoring ~/.config/at-gaming/systems.json:", e)
    return cfg


CFG = load_config()
SYSTEMS = {s["id"]: s for s in CFG["systems"]}
VERSION = CFG.get("version", "V0.3")


# ---------------------------------------------------------------------- state
_state_lock = threading.Lock()


def load_state():
    try:
        st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        st = {}
    st.setdefault("recent", [])
    st.setdefault("favorites", [])
    return st


def save_state(st):
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(st), encoding="utf-8")
        os.replace(tmp, STATE_FILE)
    except OSError as e:
        log("could not save state:", e)


# ------------------------------------------------------------------ ROM roots
def rom_roots():
    env = os.environ.get("AT_ROM_ROOTS")
    if env:
        return [Path(p) for p in env.split(":") if p]
    roots = [HOME / "ROMs"]
    pats = ("/media/*/ROMs", "/media/*/*/ROMs", "/run/media/*/*/ROMs", "/mnt/*/ROMs",
            "/media/*/AT_ROMS", "/media/*/*/AT_ROMS", "/run/media/*/*/AT_ROMS")
    for pat in pats:
        roots += [Path(p) for p in sorted(glob.glob(pat))]
    return roots


_last_mount = 0.0


def automount():
    """Best effort: mount removable partitions labelled AT_ROMS / ROMS / GAMES."""
    global _last_mount
    if os.environ.get("AT_ROM_ROOTS") or time.time() - _last_mount < 5:
        return
    _last_mount = time.time()
    if not shutil.which("lsblk") or not shutil.which("udisksctl"):
        return
    try:
        out = subprocess.run(["lsblk", "-J", "-o", "NAME,LABEL,MOUNTPOINT,FSTYPE,TYPE,RM"],
                             capture_output=True, text=True, timeout=5).stdout
        stack = json.loads(out).get("blockdevices", [])
        while stack:
            d = stack.pop()
            stack.extend(d.get("children") or [])
            if (d.get("type") == "part" and d.get("fstype") and not d.get("mountpoint")
                    and (d.get("label") or "").upper() in ("AT_ROMS", "ROMS", "GAMES")):
                subprocess.run(["udisksctl", "mount", "-b", "/dev/" + d["name"]],
                               capture_output=True, timeout=20)
    except Exception as e:
        log("automount:", e)


# ------------------------------------------------------------------- scanning
def find_ci(base: Path, rel: str):
    cur = base
    for part in rel.split("/"):
        if not cur.is_dir():
            return None
        try:
            hit = next((c for c in cur.iterdir() if c.name.lower() == part.lower()), None)
        except OSError:
            return None
        if hit is None:
            return None
        cur = hit
    return cur


def read_sfo(path):
    """Parse a PARAM.SFO (PS3/PS4) and return its key/value dict."""
    try:
        b = Path(path).read_bytes()[:262144]
        if b[:4] != b"\0PSF":
            return {}
        kt, dt, n = struct.unpack_from("<III", b, 8)
        out = {}
        for i in range(n):
            ko, fmt, ln, _mx, do = struct.unpack_from("<HHIII", b, 20 + i * 16)
            ke = b.index(b"\0", kt + ko)
            key = b[kt + ko:ke].decode("ascii", "replace")
            raw = b[dt + do:dt + do + ln]
            if fmt in (0x0004, 0x0204):
                out[key] = raw.split(b"\0")[0].decode("utf-8", "replace")
            else:
                out[key] = int.from_bytes(raw[:4], "little")
        return out
    except Exception:
        return {}


def clean_title(stem):
    t = re.sub(r"[\(\[].*?[\)\]]", "", stem)
    t = t.replace("_", " ").replace(".", " ").strip()
    return re.sub(r"\s+", " ", t) or stem


def game_id(path_or_key):
    return hashlib.sha1(str(path_or_key).encode("utf-8", "replace")).hexdigest()[:12]


def iter_entries(d, depth=2):
    try:
        items = sorted(d.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return
    for p in items:
        if p.name.startswith("."):
            continue
        yield p
        if depth > 1 and p.is_dir() and p.name.lower() not in SKIP_DIRS:
            yield from iter_entries(p, depth - 1)


def find_cover_for(system, path: Path, is_dir):
    rels = list(system.get("covers", []))
    if is_dir:
        for rel in rels + ["cover.png", "cover.jpg", "folder.png", "folder.jpg", "icon0.png"]:
            hit = find_ci(path, rel)
            if hit and hit.is_file():
                return hit
        return None
    stem = path.stem
    for sub in COVER_SUBDIRS:
        base = path.parent / sub if sub else path.parent
        for ext in COVER_EXTS:
            for cand in (base / (stem + ext), base / (stem + ext.upper())):
                if cand.is_file():
                    return cand
    return None


def scan_system(s):
    games, claimed, seen = [], [], set()
    exts = {e.lower() for e in s.get("extensions", [])}
    exts |= {e.lower() for e in s.get("cores_by_ext", {})}
    exts |= {e.lower() for e in s.get("launch_by_ext", {}) if e != "*"}
    markers = s.get("markers", [])
    for root in rom_roots():
        for dn in s.get("dirs", [s["id"]]):
            d = root / dn
            if not d.is_dir():
                continue
            for p in iter_entries(d, 2):
                if any(str(p).startswith(c + os.sep) for c in claimed):
                    continue
                if p in seen:
                    continue
                if p.is_dir() and markers:
                    hit = next((find_ci(p, m) for m in markers if find_ci(p, m)), None)
                    if hit is not None:
                        claimed.append(str(p))
                        seen.add(p)
                        title = None
                        if s.get("title_sfo"):
                            sfo = find_ci(p, s["title_sfo"])
                            if sfo:
                                title = read_sfo(sfo).get("TITLE")
                        cover = find_cover_for(s, p, True)
                        games.append(dict(id=game_id(p), system=s["id"], title=title or clean_title(p.name),
                                          path=str(p), marker=str(hit), ext="", cover=str(cover) if cover else None))
                elif p.is_file() and p.suffix.lower().lstrip(".") in exts:
                    seen.add(p)
                    cover = find_cover_for(s, p, False)
                    games.append(dict(id=game_id(p), system=s["id"], title=clean_title(p.stem),
                                      path=str(p), marker=str(p), ext=p.suffix.lower().lstrip("."),
                                      cover=str(cover) if cover else None))
    return games


# ---------------------------------------------------------------- launching
class LaunchError(Exception):
    pass


def find_exe(name):
    if os.path.isabs(name):
        return name if os.access(name, os.X_OK) else None
    for d in EMU_DIRS:
        c = d / name
        if c.is_file() and os.access(c, os.X_OK):
            return str(c)
    return shutil.which(name)


def find_core(name):
    for d in CORE_DIRS:
        c = d / f"{name}_libretro.so"
        if c.is_file():
            return str(c)
    return None


def expand(argv, system, game):
    out = []
    for a in argv:
        def core_sub(m):
            name = m.group(1) or system.get("cores_by_ext", {}).get(game["ext"])
            if not name:
                raise LaunchError(f"No libretro core is configured for .{game['ext']} files")
            p = find_core(name)
            if not p:
                raise LaunchError(f"Core '{name}' is not installed. Open Settings > Download / Update Emulators")
            return p
        a = re.sub(r"\{core(?::([^}]+))?\}", core_sub, a)
        a = a.replace("{path}", game["path"]).replace("{marker}", game["marker"])
        a = a.replace("{dir}", str(Path(game["path"]).parent))
        out.append(a)
    return out


def candidates_for(system, ext):
    by = system.get("launch_by_ext", {})
    return by.get(ext) or by.get("*") or system.get("launch", [])


def resolve_candidate(cand):
    """Return the argv template if its executable (and optional check) is available."""
    argv, check = (cand["argv"], cand.get("check")) if isinstance(cand, dict) else (cand, None)
    if not argv:
        return None
    exe = find_exe(argv[0]) if "{" not in argv[0] else argv[0]
    if exe is None:
        return None
    if check:
        try:
            if subprocess.run(check, capture_output=True, timeout=10).returncode != 0:
                return None
        except Exception:
            return None
    return argv


def build_command(game):
    system = SYSTEMS[game["system"]]
    if game.get("virtual"):
        cands = game["virtual_launch"]
    else:
        cands = candidates_for(system, game["ext"])
    first_name = None
    for cand in cands:
        argv = resolve_candidate(cand)
        if argv is None:
            first_name = first_name or (cand["argv"][0] if isinstance(cand, dict) else cand[0])
            continue
        argv = expand(argv, system, game)
        if "{" not in argv[0] and not os.path.isabs(argv[0]):
            argv[0] = find_exe(argv[0]) or argv[0]
        return argv
    raise LaunchError(f"'{first_name}' is not installed. Open Settings > Download / Update Emulators")


def launch_env():
    env = dict(os.environ)
    env.setdefault("DISPLAY", ":0")
    if not any(os.path.exists(p) for p in ("/usr/lib/x86_64-linux-gnu/libfuse.so.2", "/lib/x86_64-linux-gnu/libfuse.so.2")):
        env["APPIMAGE_EXTRACT_AND_RUN"] = "1"
    return env


class Runner:
    def __init__(self):
        self.lock = threading.Lock()
        self.current = None
        self.last_exit = None
        self.exit_seq = 0

    def running(self):
        with self.lock:
            c = self.current
            if c and c["proc"].poll() is None:
                return {"title": c["title"], "since": c["since"]}
        return None

    def start(self, argv, title, cwd=None):
        with self.lock:
            if self.current and self.current["proc"].poll() is None:
                raise LaunchError("Something is already running")
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            logf = open(LOG_DIR / "last-launch.log", "wb")
            logf.write((" ".join(argv) + "\n\n").encode("utf-8", "replace"))
            logf.flush()
            try:
                proc = subprocess.Popen(argv, cwd=cwd, env=launch_env(), stdin=subprocess.DEVNULL,
                                        stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
            except OSError as e:
                logf.close()
                raise LaunchError(f"Could not start: {e}")
            self.current = {"proc": proc, "title": title, "since": time.time()}
        threading.Thread(target=self._wait, args=(proc, title, logf), daemon=True).start()

    def _wait(self, proc, title, logf):
        code = proc.wait()
        logf.close()
        secs = time.time() - self.current["since"]
        tail = ""
        try:
            tail = (LOG_DIR / "last-launch.log").read_text(errors="replace")[-400:]
        except OSError:
            pass
        with self.lock:
            self.exit_seq += 1
            self.last_exit = {"seq": self.exit_seq, "title": title, "code": code, "secs": round(secs, 1),
                              "failed": code != 0 and secs < 20, "tail": tail}
        if shutil.which("xdotool"):
            try:
                subprocess.run(["xdotool", "search", "--onlyvisible", "--class", "chromium", "windowactivate"],
                               capture_output=True, timeout=3)
            except Exception:
                pass


RUNNER = Runner()


# -------------------------------------------------------------------- library
class Library:
    def __init__(self):
        self.lock = threading.RLock()
        self.stamp = 0.0
        self.games = {}   # system id -> [game]
        self.index = {}   # game id -> game

    def refresh(self, force=False):
        with self.lock:
            if not force and time.time() - self.stamp < 8:
                return
            automount()
            games, index = {}, {}
            for s in CFG["systems"]:
                if s.get("builtin"):
                    continue
                lst = scan_system(s)
                for v in s.get("virtual", []):
                    if any(resolve_candidate(c) for c in v["launch"]):
                        g = dict(id=game_id("virtual:" + s["id"] + v["title"]), system=s["id"], title=v["title"],
                                 path="", marker="", ext="", cover=None, virtual=True, virtual_launch=v["launch"])
                        lst.insert(0, g)
                games[s["id"]] = lst
                for g in lst:
                    index[g["id"]] = g
            self.games, self.index, self.stamp = games, index, time.time()

    def system_games(self, sid):
        self.refresh()
        return self.games.get(sid, [])

    def find(self, gid):
        self.refresh()
        return self.index.get(gid)


LIB = Library()


def public_game(g, favs):
    return {"id": g["id"], "title": g["title"], "system": g["system"], "cover": bool(g["cover"]),
            "favorite": g["id"] in favs}


def system_installed(s):
    if s.get("builtin"):
        return True
    cands = list(s.get("launch", []))
    for v in s.get("launch_by_ext", {}).values():
        cands += v
    return any(resolve_candidate(c) for c in cands) if cands else False


def is_live():
    """True when running from the installation medium (not installed on a disk)."""
    return bool(os.environ.get("AT_FORCE_LIVE")) or os.path.isdir("/run/live")


def visible_settings():
    live = is_live()
    return [i for i in CFG["settings"] if live or not i.get("only_live")]


# ---------------------------------------------------------------- net status
_net = {"t": 0.0, "v": "unknown"}


def net_status():
    if time.time() - _net["t"] < 5:
        return _net["v"]
    v = "unknown"
    if shutil.which("nmcli"):
        try:
            out = subprocess.run(["nmcli", "-t", "-f", "TYPE,STATE", "device"], capture_output=True,
                                 text=True, timeout=3).stdout
            v = "offline"
            for line in out.splitlines():
                t, _, st = line.partition(":")
                if st == "connected":
                    v = "ethernet" if t == "ethernet" else "wifi" if t == "wifi" else "online"
                    if v == "ethernet":
                        break
        except Exception:
            pass
    _net.update(t=time.time(), v=v)
    return v


# ------------------------------------------------------------------- HTTP API
class Handler(BaseHTTPRequestHandler):
    server_version = "ATLauncher/0.3"

    def log_message(self, fmt, *args):
        pass

    # helpers
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 65536:
            raise ValueError("body too large")
        raw = self.rfile.read(n) if n else b"{}"
        return json.loads(raw or b"{}")

    # GET
    def do_GET(self):
        if not self._host_ok():
            return self._json({"error": "bad host"}, 403)
        u = urlparse(self.path)
        path = u.path
        if path.startswith("/api/"):
            return self._api_get(path, parse_qs(u.query))
        return self._static(path)

    def _static(self, path):
        rel = "index.html" if path in ("", "/") else unquote(path.lstrip("/"))
        target = (WEB / rel).resolve()
        if WEB.resolve() not in target.parents or not target.is_file():
            return self._json({"error": "not found"}, 404)
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(str(target))[0] or "application/octet-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _api_get(self, path, q):
        if path == "/api/systems":
            LIB.refresh()
            out = []
            for s in CFG["systems"]:
                out.append({"id": s["id"], "name": s["name"], "subtitle": s.get("subtitle", ""),
                            "icon": s.get("icon", "sony"), "accent": s.get("accent", ""),
                            "builtin": s.get("builtin", ""), "count": len(LIB.games.get(s["id"], [])),
                            "installed": system_installed(s), "note": s.get("note", "")})
            return self._json(out)
        if path == "/api/games":
            sid = (q.get("system") or [""])[0]
            if sid not in SYSTEMS:
                return self._json({"error": "unknown system"}, 404)
            with _state_lock:
                favs = set(load_state()["favorites"])
            gs = [public_game(g, favs) for g in LIB.system_games(sid)]
            gs.sort(key=lambda g: (not g["favorite"], g["title"].lower()))
            return self._json(gs)
        if path in ("/api/recent", "/api/favorites"):
            LIB.refresh()
            with _state_lock:
                st = load_state()
            favs = set(st["favorites"])
            ids = st["recent"] if path == "/api/recent" else st["favorites"]
            return self._json([public_game(LIB.index[i], favs) for i in ids if i in LIB.index])
        if path.startswith("/api/cover/"):
            g = LIB.find(path.rsplit("/", 1)[1])
            if not g or not g["cover"] or not os.path.isfile(g["cover"]):
                return self._json({"error": "no cover"}, 404)
            data = Path(g["cover"]).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(g["cover"])[0] or "image/png")
            self.send_header("Cache-Control", "max-age=3600")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/api/hero":
            for d in (CONFIG_DIR, BASE, Path("/opt/at-gaming")):
                for ext in (".jpg", ".jpeg", ".png", ".webp"):
                    f = d / ("hero" + ext)
                    if f.is_file():
                        data = f.read_bytes()
                        self.send_response(200)
                        self.send_header("Content-Type", mimetypes.guess_type(str(f))[0] or "image/jpeg")
                        self.send_header("Cache-Control", "no-cache")
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                        return
            return self._json({"error": "no hero"}, 404)
        if path == "/api/status":
            run = RUNNER.running()
            return self._json({"version": VERSION, "network": net_status(), "running": run,
                               "last_exit": RUNNER.last_exit})
        if path == "/api/settings":
            return self._json([{"id": i["id"], "label": i["label"], "desc": i.get("desc", ""),
                                "confirm": bool(i.get("confirm"))} for i in visible_settings()])
        return self._json({"error": "not found"}, 404)

    # POST
    def do_POST(self):
        if not self._host_ok():
            return self._json({"error": "bad host"}, 403)
        # Custom header forces a CORS preflight for foreign web pages, which we never answer.
        if self.headers.get("X-AT-Launcher") != "1":
            return self._json({"error": "forbidden"}, 403)
        try:
            body = self._body()
        except Exception:
            return self._json({"error": "bad request"}, 400)
        path = urlparse(self.path).path

        if path == "/api/launch":
            g = LIB.find(str(body.get("id", "")))
            if not g:
                return self._json({"error": "Game not found. Try Rescan Games."}, 404)
            try:
                argv = build_command(g)
                RUNNER.start(argv, g["title"], cwd=g["path"] if g["path"] and os.path.isdir(g["path"]) else None)
            except LaunchError as e:
                return self._json({"error": str(e)}, 400)
            with _state_lock:
                st = load_state()
                st["recent"] = [g["id"]] + [i for i in st["recent"] if i != g["id"]]
                st["recent"] = st["recent"][:24]
                save_state(st)
            return self._json({"ok": True, "title": g["title"]})

        if path == "/api/favorite":
            gid = str(body.get("id", ""))
            with _state_lock:
                st = load_state()
                if gid in st["favorites"]:
                    st["favorites"].remove(gid)
                    fav = False
                else:
                    st["favorites"].append(gid)
                    fav = True
                save_state(st)
            return self._json({"ok": True, "favorite": fav})

        if path == "/api/rescan":
            LIB.refresh(force=True)
            return self._json({"ok": True})

        if path == "/api/action":
            item = next((i for i in visible_settings() if i["id"] == body.get("id")), None)
            if not item:
                return self._json({"error": "unknown action"}, 404)
            if item.get("internal") == "rescan":
                LIB.refresh(force=True)
                return self._json({"ok": True, "message": "Library refreshed"})
            need = item.get("requires") or item["cmd"][0]
            if shutil.which(need) is None:
                return self._json({"error": f"'{need}' is not installed in this build"}, 400)
            try:
                RUNNER.start(item["cmd"], item["label"])
            except LaunchError as e:
                return self._json({"error": str(e)}, 400)
            return self._json({"ok": True})

        return self._json({"error": "not found"}, 404)


def main():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer.allow_reuse_address = True
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    log(f"AT launcher {VERSION} listening on http://{HOST}:{PORT}/")
    threading.Thread(target=LIB.refresh, kwargs={"force": True}, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
