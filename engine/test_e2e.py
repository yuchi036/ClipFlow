#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""端到端测试：生成真实 fMP4 样本 -> 调用引擎 HTTP API -> 验证合并输出。"""
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8765"
FF = "E:/yc/ClipFlow/binaries/ffmpeg/bin/ffmpeg.exe"
FFPROBE = "E:/yc/ClipFlow/binaries/ffmpeg/bin/ffprobe.exe"


def post(path: str, body: dict) -> dict:
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    print("== 0. health ==")
    h = post("/health", {})
    assert h.get("ok"), f"health 失败: {h}"
    print(f"  ok, version={h['version']} ✓")

    print("== 0.5 default_cache_dir ==")
    d = post("/default_cache_dir", {})
    print(f"  探测到: {d['path']}")

    # 构造真实 fMP4 测试样本
    with tempfile.TemporaryDirectory(prefix="clipflow_e2e_") as td:
        root = Path(td)
        v_dir = root / "12345" / "12345"
        v_dir.mkdir(parents=True, exist_ok=True)

        # 真实视频轨（fragmented mp4）
        raw_v = v_dir / "_v_raw.m4s"
        subprocess.run(
            [FF, "-y", "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=2",
             "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
             "-f", "mp4", "-movflags", "frag_keyframe+empty_moov",
             str(raw_v)],
            check=True,
        )
        # 真实音频轨
        raw_a = v_dir / "_a_raw.m4s"
        subprocess.run(
            [FF, "-y", "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
             "-c:a", "aac", "-b:a", "64k",
             "-f", "mp4", "-movflags", "frag_keyframe+empty_moov",
             str(raw_a)],
            check=True,
        )

        # 给视频轨加 9 字节封装头（模拟 B站）
        styp = (24).to_bytes(4, "big") + b"styp" + (3).to_bytes(1, "big")
        with open(raw_v, "rb") as f:
            v_data = f.read()
        (v_dir / "video.m4s").write_bytes(styp + v_data)
        # 音频轨无头
        shutil.move(str(raw_a), str(v_dir / "audio.m4s"))
        raw_v.unlink()

        (v_dir / "entry.json").write_text(
            json.dumps({"title": "端到端测试_第二P"}, ensure_ascii=False), encoding="utf-8"
        )

        print(f"== 1. 样本生成 ==")
        print(f"  video.m4s (带9字节头): {(v_dir / 'video.m4s').stat().st_size} bytes")
        print(f"  audio.m4s (无头): {(v_dir / 'audio.m4s').stat().st_size} bytes")

        print("== 2. /scan ==")
        scan = post("/scan", {"path": str(root)})
        results = scan["results"]
        valid = [r for r in results if r["valid"]]
        assert len(valid) == 1, f"应识别 1 个有效文件夹: {results}"
        r0 = valid[0]
        print(f"  {r0['title']} valid=True")
        print(f"  files: {[(f['role'], f['path'].split(chr(92))[-1], f['size']) for f in r0['files']]}")
        assert r0["title"] == "端到端测试_第二P"

        print("== 3. /convert ==")
        job = {
            "inputDir": r0["folder"],
            "outputDir": str(root / "out"),
            "outputName": "{title}",
            "preset": "default",
        }
        conv = post("/convert", {"jobs": [job]})
        assert conv["total"] == 1 and conv["ok"] == 1, f"转换失败: {conv}"
        item = conv["items"][0]
        out_path = Path(item["outputPath"])
        assert out_path.exists() and out_path.stat().st_size > 0, "输出文件不存在或为空"
        print(f"  ✅ 输出: {out_path.name} ({out_path.stat().st_size} bytes, {item['durationMs']}ms)")

        print("== 4. 输出验证（ffprobe） ==")
        probe = subprocess.run(
            [FFPROBE, "-v", "error",
             "-show_entries", "stream=codec_type,codec_name",
             "-of", "json", str(out_path)],
            capture_output=True, text=True,
        )
        streams = json.loads(probe.stdout)["streams"]
        kinds = [(s["codec_type"], s["codec_name"]) for s in streams]
        print(f"  流信息: {kinds}")
        assert ("video", "h264") in kinds, f"缺少 h264 视频流: {kinds}"
        assert ("audio", "aac") in kinds, f"缺少 aac 音频流: {kinds}"
        print("  ✅ 输出为含 h264+aac 的单个 MP4")

        print("\n✅ 端到端测试全部通过")


if __name__ == "__main__":
    main()
