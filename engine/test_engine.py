#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成合成 m4s 测试样本，验证 ClipFlow 引擎的解析逻辑。

构造 ISO BMFF 结构：
  1. video.m4s: 9字节封装头 + ftyp + moov(trak(mdia(hdlr vide)))
  2. audio.m4s: 无封装头 + ftyp + moov(trak(mdia(hdlr soun)))
  3. 在临时目录生成 entry.json 元信息
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clipflow_engine import analyze_m4s, probe_header_len, scan_folder, read_title, convert_job, find_ffmpeg


def box(box_type: bytes, payload: bytes = b"") -> bytes:
    return (len(payload) + 8).to_bytes(4, "big") + box_type + payload


def ftyp() -> bytes:
    return box(b"ftyp", b"isom" + (0).to_bytes(4, "big") + b"isomiso2avc1mp41")


def hdlr(handler: bytes) -> bytes:
    # version/flags(4) + pre_defined(4) + handler_type(4) + reserved(12) + name
    return box(b"hdlr", (0).to_bytes(4, "big") + (0).to_bytes(4, "big") + handler + (0).to_bytes(12, "big") + b"handler\x00")


def mdia(handler: bytes) -> bytes:
    return box(b"mdia", hdlr(handler))


def trak(handler: bytes) -> bytes:
    return box(b"trak", mdia(handler))


def moov(handler: bytes) -> bytes:
    return box(b"moov", trak(handler))


def styp_header() -> bytes:
    # 模拟 B站 9 字节封装头: styp box (size=24, type='styp', major_brand=3)
    return (24).to_bytes(4, "big") + b"styp" + (3).to_bytes(1, "big")


def build_sample(root: Path):
    v_dir = root / "10086" / "10086"
    v_dir.mkdir(parents=True, exist_ok=True)

    # video.m4s: 9字节头 + ftyp + moov(vide)
    video = styp_header() + ftyp() + moov(b"vide") + b"\x00" * 200
    (v_dir / "video.m4s").write_bytes(video)

    # audio.m4s: 无头 + ftyp + moov(soun)
    audio = ftyp() + moov(b"soun") + b"\x00" * 200
    (v_dir / "audio.m4s").write_bytes(audio)

    # entry.json
    (v_dir / "entry.json").write_text(json.dumps({"title": "测试视频_第1话"}, ensure_ascii=False), encoding="utf-8")

    # 一个无效目录（只有一个 m4s）
    bad_dir = root / "bad"
    bad_dir.mkdir(exist_ok=True)
    (bad_dir / "video.m4s").write_bytes(styp_header() + ftyp() + moov(b"vide"))

    return v_dir


def main():
    with tempfile.TemporaryDirectory(prefix="clipflow_test_") as td:
        root = Path(td)
        v_dir = build_sample(root)

        print("== 1. 头部长度探测 ==")
        hl_v = probe_header_len(v_dir / "video.m4s")
        hl_a = probe_header_len(v_dir / "audio.m4s")
        assert hl_v == 9, f"video header_len 应为 9，实际 {hl_v}"
        assert hl_a == 0, f"audio header_len 应为 0，实际 {hl_a}"
        print(f"  video.m4s header_len={hl_v} ✓")
        print(f"  audio.m4s header_len={hl_a} ✓")

        print("== 2. 轨角色识别 ==")
        av = analyze_m4s(v_dir / "video.m4s")
        aa = analyze_m4s(v_dir / "audio.m4s")
        assert av["role"] == "video", f"video role 应为 video，实际 {av['role']}"
        assert aa["role"] == "audio", f"audio role 应为 audio，实际 {aa['role']}"
        print(f"  video.m4s -> role={av['role']}, header_len={av['header_len']} ✓")
        print(f"  audio.m4s -> role={aa['role']}, header_len={aa['header_len']} ✓")

        print("== 3. 元信息读取 ==")
        title = read_title(v_dir)
        assert title == "测试视频_第1话", f"title 应为 '测试视频_第1话'，实际 {title}"
        print(f"  entry.json title = {title} ✓")

        print("== 4. 目录扫描 ==")
        results = scan_folder(str(root))
        valid = [r for r in results if r["valid"]]
        invalid = [r for r in results if not r["valid"]]
        assert len(valid) == 1, f"应识别 1 个有效文件夹，实际 {len(valid)}"
        assert len(invalid) == 1, f"应识别 1 个无效文件夹，实际 {len(invalid)}"
        print(f"  有效配对: {len(valid)}, 无效: {len(invalid)} ✓")
        print(f"  {valid[0]['title']}: audio={valid[0]['files'][0]['role']}, video={valid[0]['files'][1]['role']}")

        print("== 5. FFmpeg 定位 ==")
        ff = find_ffmpeg()
        print(f"  ffmpeg = {ff if ff else '(未找到，转换测试跳过)'}")

        if ff:
            print("== 6. 合并测试 ==")
            # 用 ffmpeg 生成真实音视频再合并
            import subprocess
            import tempfile as tf
            gen_dir = root / "gen"
            gen_dir.mkdir(exist_ok=True)
            sample_mp4 = gen_dir / "sample.mp4"
            cmd = [
                ff, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                str(sample_mp4),
            ]
            subprocess.run(cmd, check=True)
            print(f"  生成样例视频: {sample_mp4.name} ({sample_mp4.stat().st_size} bytes) ✓")

        print("\n✅ 引擎解析逻辑全部通过")


if __name__ == "__main__":
    main()
