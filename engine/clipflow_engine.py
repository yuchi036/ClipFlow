#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ClipFlow 核心引擎 — m4s 解析 + 音视频合并
=========================================
零第三方依赖（仅标准库），通过本地 HTTP 服务供前端调用。

API:
  POST /health            -> {"ok": true, "version": "0.1.0"}
  POST /default_cache_dir -> {"path": str|null}   探测 B站默认缓存目录
  POST /scan {"path"}     -> {"results": [FolderScanResult...]}  递归扫描
  POST /convert {"jobs"}  -> {"total","ok","failed","items"}     批量合并
  POST /scan_and_convert  -> 一步到位（扫描+转换）

运行: python engine/clipflow_engine.py [--port 8765] [--ffmpeg PATH]
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

VERSION = "0.1.0"

# ---------------------------------------------------------------------------
# ISO BMFF (MP4) 解析
# ---------------------------------------------------------------------------

MAGICS = (b"ftyp", b"moov", b"moof")


def _read(path: Path, n: int) -> bytes:
    with open(path, "rb") as f:
        return f.read(n)


def probe_header_len(path: Path, probe: int = 8192) -> int:
    """自适应探测封装头长度。

    B站 m4s 常见 9 字节封装头（残破 styp: size+type+1字节版本），剥离后才是
    标准 MP4 流。封装头长度不固定，逐字节搜索首个 ftyp/moov/moof 魔数，
    并验证其前 4 字节为合理的 box size 字段，得到内容起点。

    返回 0 表示无封装头；找不到魔数返回 -1（需手动指定）。
    """
    data = _read(path, probe)
    limit = min(len(data), 1024)
    for off in range(limit - 3):
        fourcc = data[off : off + 4]
        if fourcc not in MAGICS:
            continue
        # 验证魔数前 4 字节是合理的 box size（8 <= size <= 文件余量）
        if off >= 4:
            size = int.from_bytes(data[off - 4 : off], "big")
            if 8 <= size <= len(data) - off + 4:
                return off - 4
        return off
    return -1


def _iter_boxes(data: bytes, start: int):
    """迭代顶层 box: [size(4)][type(4)][payload]。yield (type, payload_start, payload_len)。"""
    pos = start
    n = len(data)
    while pos + 8 <= n:
        size = int.from_bytes(data[pos : pos + 4], "big")
        box_type = data[pos + 4 : pos + 8]
        header = 8
        if size == 1:  # 64-bit size
            if pos + 16 > n:
                break
            size = int.from_bytes(data[pos + 8 : pos + 16], "big")
            header = 16
        elif size == 0:  # 到文件末尾
            size = n - pos
        if size < header:
            break
        payload_start = pos + header
        payload_len = size - header
        yield box_type, payload_start, payload_len
        pos += size
        if pos >= n:
            break


def _find_box(data: bytes, start: int, target: bytes, depth: int = 0):
    """在 box 树中查找 target box 的 payload (start, len)。"""
    for box_type, ps, pl in _iter_boxes(data, start):
        if box_type == target:
            return ps, pl
    return None


def _find_handler_types(data: bytes, start: int) -> list:
    """递归查找所有 moov/trak/mdia/hdlr 的 handler_type（vide/soun/...）。"""
    handlers: list[str] = []
    for box_type, ps, pl in _iter_boxes(data, start):
        if box_type == b"moov":
            # moov 内找 trak
            for _, tps, tpl in _iter_boxes(data, ps):
                if tps + tpl > len(data):
                    break
                if box_type2 := data[tps : tps + 4] == b"trak":
                    # 进入 trak: mdia -> hdlr
                    h = _find_hdlr(data, tps)
                    if h:
                        handlers.append(h)
    return handlers


def _find_hdlr(data: bytes, trak_start: int) -> str | None:
    """在 trak box 内找 mdia/hdlr 的 handler_type。"""
    for bt, ps, pl in _iter_boxes(data, trak_start):
        if bt == b"mdia":
            for bt2, ps2, pl2 in _iter_boxes(data, ps):
                if bt2 == b"hdlr" and ps2 + 12 <= len(data):
                    # hdlr payload: version/flags(4) + pre_defined(4) + handler_type(4)
                    return data[ps2 + 8 : ps2 + 12].decode("latin-1", "replace")
    return None


def _contains_codec(data: bytes, tags: tuple) -> bool:
    return any(t in data for t in tags)


def analyze_m4s(path: Path) -> dict:
    """分析单个 m4s 文件：角色、封装头长度、编码。返回 dict。"""
    size = os.path.getsize(path)
    header_len = probe_header_len(path)
    head = _read(path, 65536)  # 读 64KB 供解析

    result = {
        "path": str(path),
        "size": size,
        "role": "unknown",
        "header_len": header_len,
        "codec": None,
    }

    if header_len < 0:
        result["hint"] = "头部长度探测异常（未找到 ftyp/moov/moof），可手动指定后重试"
        return result

    start = header_len
    # 1) 优先 hdlr handler_type
    handlers = []
    for bt, ps, pl in _iter_boxes(head, start):
        if bt == b"moov":
            for bt2, tps, _ in _iter_boxes(head, ps):
                if bt2 == b"trak":
                    h = _find_hdlr(head, tps)
                    if h:
                        handlers.append(h)

    if "vide" in handlers:
        result["role"] = "video"
    elif "soun" in handlers:
        result["role"] = "audio"
    else:
        # 2) 无 moov（fmp4 流）：用 codec 标签启发式
        if _contains_codec(head, (b"avc1", b"avc3", b"hvc1", b"hev1", b"vp09", b"av01")):
            result["role"] = "video"
        elif _contains_codec(head, (b"mp4a", b"ac-3", b"ec-3", b"Opus", b"fLaC")):
            result["role"] = "audio"
        else:
            result["role"] = "unknown"

    # 3) 编码探测
    if _contains_codec(head, (b"hvc1", b"hev1")):
        result["codec"] = "h265"
    elif _contains_codec(head, (b"avc1", b"avc3")):
        result["codec"] = "h264"
    elif _contains_codec(head, (b"av01",)):
        result["codec"] = "av1"
    elif _contains_codec(head, (b"mp4a",)):
        result["codec"] = "aac"
    elif _contains_codec(head, (b"Opus",)):
        result["codec"] = "opus"

    return result


# ---------------------------------------------------------------------------
# 元信息读取（entry.json / video.info）
# ---------------------------------------------------------------------------

def read_title(folder: Path) -> str | None:
    for name in ("entry.json", "video.info"):
        p = folder / name
        if not p.exists():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        title = data.get("title") or (data.get("page_data") or {}).get("part")
        if title:
            return str(title).strip()
    return None


def sanitize_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip()[:120]


# ---------------------------------------------------------------------------
# 扫描
# ---------------------------------------------------------------------------

def scan_folder(root: str) -> list:
    """递归扫描目录，识别每个含 m4s 配对的视频文件夹。"""
    results: list = []
    root_p = Path(root)
    if not root_p.is_dir():
        return [{"folder": root, "files": [], "valid": False, "hint": "路径不存在或不是文件夹"}]

    for dirpath, _dirnames, filenames in os.walk(root_p):
        m4s_files = [f for f in filenames if f.lower().endswith(".m4s")]
        if not m4s_files:
            continue
        dp = Path(dirpath)
        analyzed = [analyze_m4s(dp / f) for f in m4s_files]
        audios = [a for a in analyzed if a["role"] == "audio"]
        videos = [v for v in analyzed if v["role"] == "video"]

        title = read_title(dp)
        if audios and videos:
            # 若多个同角色，取最大的（通常为主轨）
            audio = max(audios, key=lambda x: x["size"])
            video = max(videos, key=lambda x: x["size"])
            results.append(
                {
                    "folder": str(dp),
                    "files": [audio, video],
                    "title": title or dp.name,
                    "valid": True,
                    "hint": None,
                }
            )
        elif analyzed:
            results.append(
                {
                    "folder": str(dp),
                    "files": analyzed,
                    "title": title,
                    "valid": False,
                    "hint": "未识别到完整的音频+视频配对（需要恰好一对 m4s）",
                }
            )
    return results


# ---------------------------------------------------------------------------
# 合并（FFmpeg mux）
# ---------------------------------------------------------------------------

def find_ffmpeg(env_path: str | None = None) -> str | None:
    candidates = []
    if env_path:
        candidates.append(env_path)
    # 相对项目路径
    here = Path(__file__).resolve().parent.parent
    for sub in ("binaries/ffmpeg/bin/ffmpeg.exe", "binaries/ffmpeg/bin/ffmpeg", "binaries/ffmpeg/ffmpeg.exe"):
        candidates.append(str(here / sub))
    # PATH
    found = shutil.which("ffmpeg")
    if found:
        candidates.append(found)
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def _strip_header(src: Path, header_len: int, dst: Path) -> None:
    """剥离封装头（header_len 字节）写入临时文件。header_len<=0 时直接复制。"""
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        if header_len > 0:
            fin.seek(header_len)
        shutil.copyfileobj(fin, fout, 1024 * 1024)


def convert_job(job: dict, ffmpeg: str, tmp_dir: Path) -> dict:
    """单个合并任务：剥离头 -> ffmpeg -c copy mux -> 输出 MP4。"""
    start = time.time()
    input_dir = Path(job["inputDir"])
    try:
        analyzed = [analyze_m4s(input_dir / f) for f in os.listdir(input_dir) if f.lower().endswith(".m4s")]
    except OSError as e:
        return {"status": "error", "error": f"读取目录失败: {e}"}

    audios = [a for a in analyzed if a["role"] == "audio"]
    videos = [v for v in analyzed if v["role"] == "video"]
    if not audios or not videos:
        return {"status": "error", "error": "该文件夹不含完整音视频配对"}

    audio, video = max(audios, key=lambda x: x["size"]), max(videos, key=lambda x: x["size"])
    if video["header_len"] < 0 or audio["header_len"] < 0:
        return {"status": "error", "error": "m4s 头部长度探测异常，请手动指定"}

    # 输出路径
    output_dir = job.get("outputDir") or ""
    if output_dir:
        out_dir = Path(output_dir)
    else:
        out_dir = input_dir.parent / "ClipFlow_Output"
    out_dir.mkdir(parents=True, exist_ok=True)

    template = job.get("outputName") or "{title}"
    title = read_title(input_dir) or input_dir.name
    base = template.replace("{title}", sanitize_filename(title))
    out_path = out_dir / f"{base}.mp4"
    n = 1
    while out_path.exists():
        out_path = out_dir / f"{base}_{n}.mp4"
        n += 1

    # 剥离头 -> 临时文件
    tmp_v = tmp_dir / "video.m4s"
    tmp_a = tmp_dir / "audio.m4s"
    _strip_header(Path(video["path"]), video["header_len"], tmp_v)
    _strip_header(Path(audio["path"]), audio["header_len"], tmp_a)

    preset = job.get("preset") or "default"
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(tmp_v), "-i", str(tmp_a),
        "-c", "copy",
    ]
    if preset != "default":
        # 编辑软件预设：+faststart 便于流式播放/导入
        cmd += ["-movflags", "+faststart"]
    cmd.append(str(out_path))

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return {
            "status": "error",
            "error": f"FFmpeg 合并失败: {proc.stderr.strip()[:300]}",
        }

    return {
        "status": "ok",
        "outputPath": str(out_path),
        "durationMs": int((time.time() - start) * 1000),
    }


# ---------------------------------------------------------------------------
# B站缓存目录探测
# ---------------------------------------------------------------------------

def detect_bili_cache_dir() -> str | None:
    home = Path.home()
    candidates = [
        home / "Videos" / "bilibili",
        home / "Videos" / "Bilibili",
        home / "Videos" / "哔哩哔哩",
        home / "Downloads" / "bilibili",
        Path("D:/") / "bilibili",
        Path("E:/") / "bilibili",
    ]
    for c in candidates:
        if c.is_dir():
            return str(c)
    return None


# ---------------------------------------------------------------------------
# HTTP 服务
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    engine: "ClipFlowEngine" = None  # type: ignore

    def _send(self, obj: dict, status: int = 200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}") if length else {}
        except Exception:
            body = {}
        self.route(path, body)

    def route(self, path: str, body: dict):
        eng = self.engine
        if path == "/health":
            self._send({"ok": True, "version": VERSION})
        elif path == "/default_cache_dir":
            self._send({"path": detect_bili_cache_dir()})
        elif path == "/scan":
            p = body.get("path", "")
            if not p:
                self._send({"results": [], "error": "缺少 path"}, 400)
                return
            self._send({"results": scan_folder(p)})
        elif path == "/convert":
            jobs = body.get("jobs", [])
            if not isinstance(jobs, list) or not jobs:
                self._send({"total": 0, "ok": 0, "failed": 0, "items": []})
                return
            ffmpeg = find_ffmpeg(eng.ffmpeg_path)
            if not ffmpeg:
                self._send(
                    {
                        "total": len(jobs),
                        "ok": 0,
                        "failed": len(jobs),
                        "items": [
                            {"status": "error", "error": "未找到 FFmpeg：请将 ffmpeg.exe 放入 binaries/ffmpeg/bin/ 或安装后加入 PATH"}
                            for _ in jobs
                        ],
                    },
                    500,
                )
                return
            with tempfile.TemporaryDirectory(prefix="clipflow_") as td:
                tmp = Path(td)
                items = []
                for j in jobs:
                    items.append(convert_job(j, ffmpeg, tmp))
            ok = sum(1 for i in items if i["status"] == "ok")
            self._send({"total": len(items), "ok": ok, "failed": len(items) - ok, "items": items})
        elif path == "/scan_and_convert":
            p = body.get("path", "")
            if not p:
                self._send({"error": "缺少 path"}, 400)
                return
            results = scan_folder(p)
            jobs = [{"inputDir": r["folder"], "outputDir": body.get("outputDir", ""), "outputName": "{title}", "preset": body.get("preset", "default")} for r in results if r["valid"]]
            if not jobs:
                self._send({"total": 0, "ok": 0, "failed": 0, "items": [], "scan": results})
                return
            ffmpeg = find_ffmpeg(eng.ffmpeg_path)
            if not ffmpeg:
                self._send({"total": len(jobs), "ok": 0, "failed": len(jobs), "items": [{"status": "error", "error": "未找到 FFmpeg"}]}, 500)
                return
            with tempfile.TemporaryDirectory(prefix="clipflow_") as td:
                items = [convert_job(j, ffmpeg, Path(td)) for j in jobs]
            ok = sum(1 for i in items if i["status"] == "ok")
            self._send({"total": len(items), "ok": ok, "failed": len(items) - ok, "items": items, "scan": results})
        else:
            self._send({"error": f"未知接口: {path}"}, 404)

    def log_message(self, *args):
        pass


class ClipFlowEngine:
    def __init__(self, ffmpeg_path: str | None = None):
        self.ffmpeg_path = ffmpeg_path


def main():
    port = 8765
    ffmpeg_path = None
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--port" and i + 1 < len(args):
            port = int(args[i + 1])
            i += 2
        elif args[i] == "--ffmpeg" and i + 1 < len(args):
            ffmpeg_path = args[i + 1]
            i += 2
        else:
            i += 1

    ff = find_ffmpeg(ffmpeg_path)
    if ff:
        print(f"[ClipFlow] FFmpeg: {ff}")
    else:
        print("[ClipFlow] 警告: 未找到 FFmpeg，转换功能不可用（请放入 binaries/ffmpeg/bin/）")

    Handler.engine = ClipFlowEngine(ffmpeg_path)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"[ClipFlow] 引擎已启动: http://127.0.0.1:{port}")
    print(f"[ClipFlow] 按 Ctrl+C 停止")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[ClipFlow] 已停止")
        server.server_close()


if __name__ == "__main__":
    main()
