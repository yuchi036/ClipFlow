# ClipFlow

> 把「下下来却用不了」的 B站/网页视频（m4s 分片、缓存）一键转换为剪辑软件可直接使用的素材。

## 问题背景

B站等平台缓存/下载的视频为「音频轨 + 视频轨」分离的两个 `.m4s` 文件，并带有封装头，普通播放器和剪辑软件（剪映、Premiere、DaVinci）无法直接打开。剪辑实习生和内容创作者需要频繁手动用 FFmpeg 命令行合并，门槛高、易出错。

ClipFlow 解决这个痛点：**输入文件夹路径，一键合并为标准 MP4，直接可用。**

## 核心功能（MVP 已实现）

- **m4s 解析**：自适应剥离封装头（探测头部长度，非硬编码 9 字节），按 ISO BMFF box 结构识别音频/视频轨
- **音视频合并**：输出单个标准 MP4（H.264 + AAC，仅 copy 流，零画质损失、速度快）
- **批量处理**：递归扫描目录，逐一转换并汇总成功/失败
- **元信息命名**：自动读取 B站缓存 `entry.json` 标题作为输出文件名（失败兜底目录名）
- **本地隐私**：全程本地处理，不联网上传
- **Web 版 UI**：拖拽视觉 + 路径输入 + 任务列表 + 状态徽章/进度条（深色主题，对齐 UI 设计方案）

## 快速开始（开发环境）

```bash
# 1. 下载 FFmpeg 静态二进制到 binaries/ffmpeg/bin/（或加入 PATH）
#    Windows: https://www.gyan.dev/ffmpeg/builds/ 或 BtbN/FFmpeg-Builds
#    macOS:   brew install ffmpeg
#    Linux:   apt install ffmpeg

# 2. 启动核心引擎（Python 3.10+，零第三方依赖）
python engine/clipflow_engine.py          # 监听 127.0.0.1:8765

# 3. 启动前端（Node 18+）
npm install
npm run dev                               # http://localhost:5173

# 4. 在页面输入 m4s 缓存文件夹路径 → 扫描 → 全部转换
```

## 测试

```bash
# 解析单元测试（合成样本：9 字节头探测 / 轨识别 / 元信息 / 目录扫描）
python engine/test_engine.py

# 端到端测试（真实 fMP4 样本 + HTTP API + ffprobe 验证输出流）
python engine/test_e2e.py
```

`testdata/` 内含演示用合成 m4s 样本（真实音视频流 + 9 字节封装头），可直接用于体验。

## 引擎 API

本地 HTTP 服务（127.0.0.1:8765），契约见 `docs/Spec.md` §5：

| 接口 | 说明 |
|---|---|
| `POST /health` | 健康检查 |
| `POST /default_cache_dir` | 探测 B站默认缓存目录 |
| `POST /scan` | 递归扫描目录，识别音视频配对 |
| `POST /convert` | 批量合并任务 |
| `POST /scan_and_convert` | 扫描 + 转换一步到位 |

## 技术架构

| 层 | 技术 | 状态 |
|---|---|---|
| 前端 | React 18 + TypeScript + Vite | ✅ 已实现（Web 版） |
| 核心引擎 | Python（标准库）m4s 解析 + FFmpeg mux | ✅ 已实现 |
| 桌面壳 | Tauri 2.x（待接入，前端已解耦） | 📋 规划中 |
| UI | 自研组件（设计 Token 对齐 UI设计.md） | ✅ 已实现 |
| 本地存储 | SQLite（设置/历史） | 📋 规划中 |

> 架构说明：前端通过 HTTP 与引擎解耦（Vite 代理 `/api` → 引擎 8765 端口）。将来接入 Tauri 时，仅需将 `src/api/engine.ts` 的 fetch 调用替换为 Tauri Command 封装，前端组件无需改动。

## 项目结构

```
ClipFlow/
├── docs/
│   ├── PRD.md            # 产品设计方案
│   ├── Spec.md           # 系统规格说明
│   ├── UI设计.md         # UI 设计方案
│   └── 竞品分析报告.md    # 竞品分析
├── assets/
│   └── ui_prototype.html # 交互原型
├── engine/
│   ├── clipflow_engine.py # 核心引擎（解析 + 合并 + HTTP 服务）
│   ├── test_engine.py     # 解析单元测试
│   └── test_e2e.py        # 端到端测试
├── src/                  # 前端（React + TS）
│   ├── api/              # 引擎 API 封装
│   ├── components/       # Sidebar / DropZone / TaskList / DetailPanel
│   └── styles/           # 设计 Token
├── testdata/             # 演示用合成 m4s 样本
└── README.md
```

## 已知限制（Roadmap）

- 不负责下载：URL 直链下载规划在 v1.0（接口易变、合规边界复杂）
- 不重编码：HEVC→H.264 转码规划在 v0.5（编辑软件兼容性场景）
- Web 版受浏览器安全限制无法直接读取绝对路径，需手动输入文件夹路径；桌面版（Tauri）将支持原生文件夹选择

## 合规声明

ClipFlow 仅限个人备份、学习和合理使用。不绕过任何付费墙，不鼓励再分发受版权保护的内容。使用本工具处理的内容需符合当地法律法规。

## License

MIT
