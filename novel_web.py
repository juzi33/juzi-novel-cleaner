# -*- coding: utf-8 -*-
"""橘子小说清理器 —— 本地 Web 界面（Tailwind + shadcn 风格前端）

启动后在 127.0.0.1 上开一个只对本机开放的临时端口，用默认浏览器打开页面。
所有文件操作都在本机 Python 侧完成，页面只负责显示和发指令：不联网、不上传、无账号。
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
import traceback
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import novel_cleaner as core

try:  # 打包后使用内嵌资源
    import web_assets
except Exception:  # 开发时读磁盘
    web_assets = None

ASSETS_DIR = os.path.join(core.app_dir(), "web")
CACHE_FILE = os.path.join(core.app_dir(), "扫描缓存.json")
CONFIG_FILE = os.path.join(core.app_dir(), "配置.json")

TASKS: dict[str, "Task"] = {}
TASKS_LOCK = threading.Lock()
UI_Q: "queue.Queue" = queue.Queue()
LAST_SEEN = {"t": time.time(), "seen": False}
STOP = threading.Event()
LAST: dict[str, dict | None] = {"ver": None, "dup": None}


def human_size(n: float) -> str:
    return core.human_size(n)


def now_text(ts: float) -> str:
    return core.human_time(ts)


# ------------------------------------------------------------------ 任务
class Task:
    def __init__(self, mode: str, total: int = 0, unit: str = "bytes", label: str = "已分析"):
        self.id = uuid.uuid4().hex[:12]
        self.mode = mode
        self.state = "running"
        self.done = 0
        self.total = total
        self.unit = unit
        self.label = label
        self.logs: list[str] = []
        self.cancel = threading.Event()
        self.groups = None
        self.text = None
        self.error = None
        self.dir = ""
        self.t0 = time.time()

    def add_log(self, line: str):
        self.logs.append(line)
        if len(self.logs) > 40:
            del self.logs[:-40]

    def as_json(self) -> dict:
        el = max(time.time() - self.t0, 0.2)
        eta = None
        if self.total and self.done and self.state == "running":
            rate = self.done / el
            if rate > 0:
                eta = int((self.total - self.done) / rate)
        return {
            "state": self.state,
            "done": self.done,
            "total": self.total,
            "unit": self.unit,
            "label": self.label,
            "eta": eta,
            "logs": self.logs[-12:],
            "groups": self.groups,
            "text": self.text,
            "error": self.error,
        }


def new_task(mode: str, **kw) -> Task:
    t = Task(mode, **kw)
    with TASKS_LOCK:
        TASKS[t.id] = t
    return t


# ------------------------------------------------------------------ 缓存 / 配置
_cache_lock = threading.Lock()


def load_cache() -> dict:
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            return {}
        # v4.4 起指标里多了 extra（番外篇数）、v4.5 起多了 dup_ratio（重复行占比）、
        # v4.5.1 起多了 han_ratio/latin_ratio（认拼音版），旧条目缺这些项就丢掉重算
        return {k: v for k, v in d.items()
                if isinstance(v, dict) and isinstance(v.get("m"), dict)
                and "extra" in v["m"] and "dup_ratio" in v["m"]
                and "han_ratio" in v["m"]}
    except Exception:
        return {}


def save_cache(cache: dict):
    try:
        with _cache_lock:
            tmp = CACHE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(cache, f, ensure_ascii=False)
            os.replace(tmp, CACHE_FILE)
    except Exception:
        pass


def load_opt() -> "core.Options":
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return core.Options.from_dict(json.load(f))
    except Exception:
        return core.Options()


def opt_to_json(opt: "core.Options") -> dict:
    d = opt.to_dict()
    d["extra_words"] = [w for w in opt.ad_words if w not in core.DEFAULT_AD_WORDS]
    return d


def save_opt(opt: "core.Options"):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(opt.to_dict(), f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ------------------------------------------------------------------ 扫描 / 清理
def ser_rows_ver(groups) -> list:
    out = []
    for g in groups:
        rows = []
        for r in g["rows"]:
            rows.append({
                "path": r["path"],
                "name": os.path.basename(r["path"]),
                "size": r.get("size", 0),
                "chars": r["chars"],
                "chapters": r["chapters"],
                "last_num": r["last_num"],
                "mtime": now_text(r.get("mtime", 0)),
                "keep": bool(r["keep"]),
                "auto_keep": bool(r["keep"]),
                "pending": bool(r.get("pending")),
                "auto_pending": bool(r.get("pending")),
                "reason": r.get("reason", ""),
                "sim_cover": r.get("sim_cover"),
                "sim_jac": r.get("sim_jac"),
                "sim_label": r.get("sim_label", ""),
            })
        author = g.get("author") or ""
        label = f"《{g['name']}》" + (f"  作者：{author}" if author else "") + f"  共 {len(rows)} 个版本"
        out.append({"label": label, "rows": rows, "low": bool(g.get("low")),
                    "manual": bool(g.get("manual"))})
    return out


def ser_rows_dup(groups) -> list:
    out = []
    for i, g in enumerate(groups):
        rows = []
        for r in g["rows"]:
            rows.append({
                "path": r["path"],
                "name": os.path.basename(r["path"]),
                "size": r.get("size", 0),
                "mtime": now_text(r.get("mtime", 0)),
                "keep": bool(r["keep"]),
                "auto_keep": bool(r["keep"]),
                "reason": "",
            })
        sizes = [r["size"] for r in rows] or [0]
        if len(set(sizes)) == 1:
            head = f"组 {i + 1}    {len(rows)} 个完全相同 · 每个 {human_size(sizes[0])}"
        else:
            head = f"组 {i + 1}    {len(rows)} 个正文相同 · {human_size(min(sizes))}~{human_size(max(sizes))}"
        out.append({"label": head, "rows": rows})
    return out


def run_ver_scan(task: Task, files: list, opt, cache: dict, deep: bool = False, auto: bool = False):
    try:
        plan = core.build_plan(files)
        task.total = plan[2]
        task.add_log(f"分好组：{plan[1]} 组有多版本，共 {len(plan[0])} 个文件（{human_size(plan[2])}）")

        def prog(done, total, path):
            task.done = done
            task.total = total
            if int(time.time() * 2) % 4 == 0:
                task.add_log(f"已分析 {human_size(done)} / {human_size(total)}：{os.path.basename(path)}")

        def cancel():
            return task.cancel.is_set() or STOP.is_set()

        groups = core.scan_versions(files, on_progress=prog, should_cancel=cancel,
                                    opt=opt, cache=cache, plan=plan, deep=deep, auto=auto)
        save_cache(cache)
        task.groups = ser_rows_ver(groups)
        task.done = task.total
        task.state = "done"
        task.add_log(f"完成：{len(groups)} 组")
        LAST["ver"] = {"dir": task.dir, "groups": task.groups,
                       "at": time.time(), "logs": task.logs[-3:]}
    except core.Cancelled:
        task.state = "cancelled"
        task.add_log("已取消，没有改动任何文件。")
    except Exception:
        task.state = "error"
        task.error = traceback.format_exc(limit=3)


def run_dup_scan(task: Task, files: list, opt, ignore_ads: bool):
    try:
        task.label = "已比对"
        task.total = len(files)

        def prog(done, total, path):
            task.done = done
            task.total = total
            if int(time.time() * 2) % 4 == 0:
                task.add_log(f"已比对 {done}/{total}：{os.path.basename(path)}")

        def cancel():
            return task.cancel.is_set() or STOP.is_set()

        raw = core.scan_duplicates(files, ignore_ads=ignore_ads, opt=opt,
                                   on_progress=prog, should_cancel=cancel)
        groups = []
        for g in raw:
            rows = [{"path": p, "keep": i == 0,
                     "size": os.path.getsize(p), "mtime": os.path.getmtime(p)}
                    for i, p in enumerate(g)]
            groups.append({"rows": rows})
        task.groups = ser_rows_dup(groups)
        task.state = "done"
        task.add_log(f"完成：{len(groups)} 组重复")
        LAST["dup"] = {"dir": task.dir, "groups": task.groups,
                       "at": time.time(), "logs": task.logs[-3:]}
    except core.Cancelled:
        task.state = "cancelled"
        task.add_log("已取消。")
    except Exception:
        task.state = "error"
        task.error = traceback.format_exc(limit=3)


def run_clean(task: Task, files: list, rules: dict, out_dir: str):
    try:
        opt = core.Options.from_dict(dict(rules))
        opt.ad_words = list(core.DEFAULT_AD_WORDS) + [w for w in rules.get("extra_words", []) if w]
        opt.keep_original_encoding = bool(rules.get("keep_original_encoding", True))
        task.unit = "files"
        task.total = len(files)
        task.label = "已清理"
        lines, saved = [], 0
        for i, f in enumerate(files, 1):
            if task.cancel.is_set() or STOP.is_set():
                raise core.Cancelled()
            try:
                text, enc = core.read_text(f)
                cleaned, _stats = core.clean_text(text, opt)
                dest_dir = out_dir or os.path.join(os.path.dirname(f), "清理结果")
                os.makedirs(dest_dir, exist_ok=True)
                name = os.path.splitext(os.path.basename(f))[0] + ".txt"
                dest = os.path.join(dest_dir, name)
                k = 1
                while os.path.exists(dest):
                    dest = os.path.join(dest_dir, f"{os.path.splitext(os.path.basename(f))[0]}({k}).txt")
                    k += 1
                with open(dest, "w", encoding=enc if opt.keep_original_encoding else "utf-8",
                          errors="replace") as fh:
                    fh.write(cleaned)
                saved += 1
                lines.append(f"✓ {os.path.basename(f)}  {len(text):,} → {len(cleaned):,} 字  ({enc})")
            except core.Cancelled:
                raise
            except Exception as e:
                lines.append(f"✗ {os.path.basename(f)}：{e}")
            task.done = i
            if i % 3 == 0:
                task.add_log(f"已处理 {i}/{len(files)}：{os.path.basename(f)}")
        task.text = "\n".join(lines[:400]) + ("\n…（更多结果已省略）" if len(lines) > 400 else "")
        task.done = task.total
        task.state = "done"
        task.add_log(f"完成：写入 {saved} 个文件")
    except core.Cancelled:
        task.state = "cancelled"
        task.text = "已取消，没有写入任何文件。"
    except Exception:
        task.state = "error"
        task.error = traceback.format_exc(limit=3)


def preview_clean(files: list, rules: dict, limit: int = 2600) -> str:
    opt = core.Options.from_dict(dict(rules))
    opt.ad_words = list(core.DEFAULT_AD_WORDS) + [w for w in rules.get("extra_words", []) if w]
    chunks = []
    for f in files[:3]:
        try:
            text, enc = core.read_text(f)
        except Exception as e:
            chunks.append(f"[读取失败] {os.path.basename(f)}：{e}")
            continue
        cleaned, stats = core.clean_text(text, opt)
        head = os.path.basename(f)
        chunks.append(
            f"── {head}  ({enc})  {len(text):,} 字 → {stats.get('chars_out', len(cleaned)):,} 字\n"
            f"【清理前】\n{text[:limit]}\n\n【清理后】\n{cleaned[:limit]}\n"
        )
    return "\n".join(chunks) if chunks else "没有可预览的文件。"


# ------------------------------------------------------------------ 原生对话框（主线程）
def _ask_folder(root=None) -> str:
    from tkinter import filedialog
    return filedialog.askdirectory(title="选择文件夹", parent=root) or ""


def _ask_files(root=None) -> list:
    from tkinter import filedialog
    return list(filedialog.askopenfilenames(
        title="选择要清理的文件",
        parent=root,
        filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")]))


def ui_main_loop():
    """主线程：隐藏的 Tk root + 对话框请求队列。"""
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    root.title("橘子小说清理器")
    # 让弹出来的选择窗口一定在最前面（否则可能藏在浏览器后面，用户以为没反应）
    try:
        root.attributes("-topmost", True)
    except Exception:
        pass
    while not STOP.is_set():
        try:
            kind, box = UI_Q.get(timeout=0.15)
        except queue.Empty:
            try:
                root.update()
            except Exception:
                pass
            continue
        try:
            try:
                root.attributes("-topmost", True)
                root.lift()
                root.focus_force()
            except Exception:
                pass
            if kind == "folder":
                p = _ask_folder(root)
                box["paths"] = [p] if p else []
            else:
                box["paths"] = [p for p in _ask_files(root) if p]
            try:
                root.attributes("-topmost", False)
            except Exception:
                pass
        except Exception:
            box["paths"] = []
            box["error"] = traceback.format_exc(limit=2)
        box["done"].set()
    try:
        root.destroy()
    except Exception:
        pass


DIALOG_LOCK = threading.Lock()


def ask_native(kind: str, timeout: float = 180.0) -> tuple:
    """返回 (paths, error)。同一时间只允许一个系统窗口，避免点第二次毫无反应。"""
    if not DIALOG_LOCK.acquire(blocking=False):
        return [], "已经有一个选择窗口打开了：看一下任务栏/屏幕底部，或者直接在上面粘贴文件夹路径。"
    try:
        box = {"paths": [], "done": threading.Event()}
        UI_Q.put((kind, box))
        if not box["done"].wait(timeout):
            # 把可能堆积的旧请求清掉，避免后面点了还是没反应
            try:
                while True:
                    UI_Q.get_nowait()
            except queue.Empty:
                pass
            return [], "系统选择窗口没有响应（可能被浏览器挡住了）。可以按 Alt+Tab 找出来，或直接在页面里粘贴文件夹路径。"
        return box.get("paths") or [], (box.get("error") or None)
    finally:
        DIALOG_LOCK.release()


# ------------------------------------------------------------------ HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "NovelToolbox/4.0"

    def log_message(self, *a):  # 安静
        pass

    # ---- 静态资源
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/progress":
            return self._progress()
        if path == "/api/state":
            data = opt_to_json(load_opt())
            data["last"] = LAST
            return self._json(data)
        if path in ("/", "/index.html"):
            return self._asset("index.html", "text/html; charset=utf-8")
        if path == "/app.js":
            return self._asset("app.js", "application/javascript; charset=utf-8")
        if path == "/styles.css":
            return self._asset("styles.css", "text/css; charset=utf-8")
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        self.send_error(404)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}") if length else {}
        except Exception:
            body = {}
        try:
            if path == "/api/pick":
                return self._pick(body)
            if path == "/api/scan":
                return self._scan(body)
            if path == "/api/cancel":
                return self._cancel(body)
            if path == "/api/exec":
                return self._exec(body)
            if path == "/api/clean/preview":
                return self._json({"text": preview_clean(body.get("paths") or [],
                                                         body.get("rules") or {})})
            if path == "/api/clean/run":
                return self._clean_run(body)
            if path == "/api/save-rules":
                opt = load_opt()
                for k, v in (body.get("rules") or {}).items():
                    if hasattr(opt, k) and isinstance(v, bool):
                        setattr(opt, k, v)
                extra = [w for w in (body.get("rules") or {}).get("extra_words", []) if w]
                opt.ad_words = list(core.DEFAULT_AD_WORDS) + extra
                save_opt(opt)
                return self._json({"ok": True})
            if path == "/api/ping":
                LAST_SEEN["t"] = time.time()
                LAST_SEEN["seen"] = True
                return self._json({"ok": True})
            if path == "/api/reveal":
                return self._reveal(body)
            if path == "/api/preview":
                return self._preview(body)
            if path == "/api/quit":
                threading.Thread(target=shutdown, daemon=True).start()
                return self._json({"ok": True})
        except Exception:
            return self._json({"error": traceback.format_exc(limit=4)}, 500)
        self.send_error(404)

    # ---- 具体处理
    def _asset(self, name, ctype):
        data = None
        if web_assets is not None and name in getattr(web_assets, "ASSETS", {}):
            data = web_assets.ASSETS[name].encode("utf-8")
        else:
            p = os.path.join(ASSETS_DIR, name)
            if os.path.exists(p):
                with open(p, "rb") as f:
                    data = f.read()
        if data is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _pick(self, body):
        kind = body.get("kind") or "folder"
        paths, err = ask_native("folder" if kind == "folder" else "files")
        if err and not paths:
            return self._json({"paths": [], "error": err.strip().splitlines()[-1][:300]})
        return self._json({"paths": paths})

    def _scan(self, body):
        mode = body.get("mode") or "ver"
        d = body.get("dir") or ""
        if not d or not os.path.isdir(d):
            return self._json({"error": "文件夹不存在"}, 400)
        files = core.collect_files([d])
        if not files:
            return self._json({"error": "这个文件夹里没有 txt 文件"}, 400)
        opt = load_opt()
        if mode == "ver":
            plan = core.build_plan(files)
            n, b = len(plan[0]), plan[2]
            if not body.get("confirm") and (b > 3 * 1024 ** 3 or n > 8000):
                return self._json({"need_confirm": True, "files": n, "bytes": b})
            task = new_task("ver")
            task.dir = d
            cache = load_cache()
            deep = bool(body.get("deep"))
            auto = bool(body.get("auto_low"))
            threading.Thread(target=run_ver_scan, args=(task, files, opt, cache, deep, auto), daemon=True).start()
        else:
            total = sum(os.path.getsize(f) for f in files)
            if not body.get("confirm") and total > 20 * 1024 ** 3:
                return self._json({"need_confirm": True, "files": len(files), "bytes": total})
            task = new_task("dup")
            task.dir = d
            threading.Thread(target=run_dup_scan,
                             args=(task, files, opt, bool(body.get("ignore_ads"))),
                             daemon=True).start()
        return self._json({"task": task.id})

    def _cancel(self, body):
        t = TASKS.get(body.get("task") or "")
        if t:
            t.cancel.set()
        return self._json({"ok": True})

    def _reveal(self, body):
        """在资源管理器里打开文件所在文件夹并选中它——不删不读，只是让用户自己看。"""
        p = str(body.get("path") or "").strip().strip('"')
        if not p or not os.path.exists(p):
            return self._json({"error": "这个文件已经不在了（可能被移走或改名）"}, 404)
        try:
            if os.name == "nt":
                # 路径里常有空格和中文，按 explorer 认的写法拼成一条：explorer /select,"<path>"
                subprocess.Popen(f'explorer /select,"{os.path.normpath(p)}"')
            else:
                subprocess.Popen(["open", "-R", p])
        except Exception as e:
            return self._json({"error": str(e)}, 500)
        return self._json({"ok": True})

    def _preview(self, body):
        """读一本书的开头/结尾各 15 行做对照预览，超长行截断，不整本塞进内存。"""
        p = str(body.get("path") or "").strip().strip('"')
        if not p or not os.path.exists(p):
            return self._json({"error": "这个文件已经不在了（可能被移走或改名）"}, 404)
        side = "tail" if body.get("side") == "tail" else "head"
        try:
            text, _enc = core.read_text(p)
        except Exception as e:
            return self._json({"error": str(e)}, 500)
        lines = [ln.rstrip() for ln in text.splitlines()]
        lines = [ln for ln in lines if ln.strip()]
        limit = 15
        picked = lines[-limit:] if side == "tail" else lines[:limit]
        picked = [ln[:200] + ("…" if len(ln) > 200 else "") for ln in picked]
        return self._json({
            "name": os.path.basename(p),
            "size": os.path.getsize(p),
            "chars": len(text),
            "side": side,
            "more_head": len(lines) > limit,
            "more_tail": len(lines) > limit,
            "lines": picked,
        })

    def _progress(self):
        qs = parse_qs(urlparse(self.path).query)
        tid = (qs.get("task") or [""])[0]
        t = TASKS.get(tid)
        if not t:
            return self._json({"state": "error", "error": "任务不存在"}, 404)
        return self._json(t.as_json())

    def _exec(self, body):
        paths = body.get("paths") or []
        way = body.get("way") or "backup"
        root = body.get("root") or ""
        try:
            ok, fails, dest = core.execute_removals(paths, way, root)
            return self._json({"ok": ok, "fails": fails, "dest": dest})
        except Exception:
            return self._json({"error": traceback.format_exc(limit=4)}, 500)

    def _clean_run(self, body):
        rules = body.get("rules") or {}
        opt = load_opt()
        for k, v in rules.items():
            if hasattr(opt, k) and isinstance(v, bool):
                setattr(opt, k, v)
        save_opt(opt)
        task = new_task("clean", total=len(body.get("paths") or []), unit="files", label="已清理")
        threading.Thread(target=run_clean,
                         args=(task, body.get("paths") or [], rules, body.get("out_dir") or ""),
                         daemon=True).start()
        return self._json({"task": task.id})


# ------------------------------------------------------------------ 生命周期
def watchdog():
    while not STOP.is_set():
        time.sleep(5)
        if LAST_SEEN["seen"] and time.time() - LAST_SEEN["t"] > 45:
            shutdown()
            return


def shutdown():
    STOP.set()
    time.sleep(0.3)
    os._exit(0)


def main():
    try:
        want_port = int(os.environ.get("NOVEL_PORT") or 0)
    except ValueError:
        want_port = 0
    server = ThreadingHTTPServer(("127.0.0.1", want_port), Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=watchdog, daemon=True).start()

    url = f"http://127.0.0.1:{port}/"
    print(f"[橘子小说清理器] {url}")
    if os.environ.get("NOVEL_NO_BROWSER") != "1":
        threading.Thread(target=lambda: (time.sleep(0.6), webbrowser.open(url)), daemon=True).start()

    try:
        ui_main_loop()
    except Exception:
        traceback.print_exc()
        # 没有 Tk 也能用，只是选文件夹时会失败
        while not STOP.is_set():
            time.sleep(0.5)


if __name__ == "__main__":
    main()