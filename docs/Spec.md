# ClipFlow 系统规格说明（Spec）v0.1

> 生成日期：2026-08-25 ｜ 角色：首席架构师 ｜ 基于：PRD v0.1 + 竞品分析
> 状态：待评审 ｜ 仓库：https://github.com/yuchi036/ClipFlow

---

## 1. 产品定义

- **一句话描述**：把「下下来却用不了」的 B站/网页视频（m4s 分片、缓存）一键转换为剪辑软件可直接使用的素材。
- **目标用户**：P0 内容创作者 / 剪辑实习生 / UP主；P1 课程与资料归档者；P2 收藏与离线观看用户。
- **核心问题**：B站等平台缓存/下载的视频为「音频轨 + 视频轨」分离的两个 `.m4s` 文件，并带有封装头，普通播放器/剪辑软件无法直接打开。

---

## 2. MVP 范围（锁定 —— P0）

| 优先级 | 功能 | 验收摘要 | 备注 |
|---|---|---|---|
| P0 | 多源输入 | 支持拖入文件夹 / 选择文件夹 / 扫描 B站 PC 缓存目录 | 递归批量 |
| P0 | m4s 解析 | 自适应剥离封装头（探测头部长度，非硬编码 9 字节）；按 ISO BMFF box 结构识别音频/视频轨 | 替代「按文件大小猜测」 |
| P0 | 音视频合并（mux） | 输出单个标准 MP4（H.264 + AAC，仅 copy 流，不重编码） | 速度优先、零画质损失 |
| P0 | 元信息命名 | 读取 B站缓存 `entry.json` / `video.info` 取标题作为输出文件名 | 失败则兜底时间戳命名 |
| P0 | 批量处理 | 一个目录含多个视频文件夹，递归逐一转换并汇总 | 进度 + 日志 |
| P0 | 跨平台桌面 GUI | Windows 10+ / macOS 12+ / Linux（AppImage） | 现代轻量 UI |
| P0 | 本地隐私 | 全程本地处理，不联网上传 | 离线可用 |
| P0 | 错误与日志 | 清晰失败原因、可重试、操作审计 | — |

---

## 3. 明确不做（Out-of-Scope，锁定）

| 不做的功能 | 原因 | 何时考虑 |
|---|---|---|
| URL 直链下载（解析 B站接口） | 接口易变、需账号 Cookie、合规边界复杂 | v1.0 |
| 转码 / 重编码（HEVC→H.264 等） | MVP 以 copy 流为主，重编码耗时且非刚需 | v0.5 |
| 弹幕嵌入 / 导出 ASS | 非最高频痛点 | v0.5 |
| 移动端（Android 缓存转换） | 桌面端优先 | v2.0 |
| 云端备份 / 账号系统 | 本地优先，隐私优先 | 视反馈 |

---

## 4. 技术架构（锁定 —— 版本锚定由架构师在安装时确认占位）

| 层 | 技术 | 占位版本 | 锁定原因 |
|---|---|---|---|
| 桌面壳 | Tauri | 2.x | 体积小、跨平台、安全沙箱；相比 Electron 更轻 |
| 前端框架 | React | 18.x | 生态成熟、组件化 |
| 构建 | Vite | 5.x | 快速 HMR |
| 语言 | TypeScript | 5.x | 类型安全 |
| UI 组件 | shadcn/ui（基于 Radix） | 最新 | 可锁定一套图标库 lucide-react（SVG，禁止 emoji） |
| 状态 | Zustand | 4.x | 轻量 |
| 核心引擎 | FFmpeg（静态分发）/ MP4Box（GPAC） | FFmpeg 7.x / MP4Box 2.x | mux 与规避音画不同步 |
| 解析 | 纯 Rust 读取 box 结构 | — | 识别轨类型、探测头部长度 |
| 本地存储 | SQLite（配置/历史） | — | 最近目录、输出预设、任务历史 |

> 规则：图标一律使用 lucide-react 矢量图标，禁止 emoji 作功能图标；不使用紫粉渐变主视觉；文案不写「Lorem ipsum」式占位。

### 4.1 模块划分

```
ClipFlow/
├── src/                  # 前端（React + TS）
│   ├── pages/            # 主窗口、设置、关于
│   ├── components/       # DropZone / FileTree / TaskList / SettingsPanel
│   ├── store/            # Zustand 状态
│   └── ipc/              # 与 Rust 侧的命令封装
├── src-tauri/           # Rust 侧
│   ├── commands/         # analyze_folder / convert / batch_convert ...
│   ├── core/             # m4s 解析、头部探测、mux 调用
│   └── assets/          # 随包分发的 ffmpeg / mp4box 二进制
├── docs/                # Spec / UI 设计 / PRD
└── assets/              # 原型与视觉资源
```

---

## 5. 核心接口 / 命令定义（前端 ↔ Rust 引擎，契约锁定）

### 5.1 命令（Commands）

| 命令 | 入参 | 返回 | 说明 |
|---|---|---|---|
| `analyze_folder` | `{ path: string }` | `FolderScanResult` | 扫描目录，识别 m4s 配对与轨角色 |
| `get_default_cache_dir` | — | `{ path: string }` | 返回 B站默认缓存目录（按平台探测） |
| `read_metadata` | `{ jsonPath: string }` | `VideoMeta` | 读取标题等元信息 |
| `convert` | `{ job: ConvertJob }` | `JobResult` | 单个 mux 任务 |
| `batch_convert` | `{ jobs: ConvertJob[] }` | `BatchResult` | 批量转换 |

### 5.2 数据结构

```ts
type TrackRole = 'audio' | 'video';

interface MediaFile {
  role: TrackRole;
  path: string;
  size: number;
  codec?: string;          // 探测到的编码，如 h264 / aac
}

interface FolderScanResult {
  folder: string;
  files: MediaFile[];      // 识别出的音视频配对
  title?: string;          // 来自元信息
  valid: boolean;          // 是否可处理（恰好一对音视频）
  hint?: string;           // 不可用时给用户的提示
}

interface ConvertJob {
  inputDir: string;
  outputDir: string;
  outputName: string;      // 支持 {title} 模板
  preset: 'default' | 'premiere' | 'davinci' | 'jianying';
}

interface JobResult {
  status: 'ok' | 'error';
  outputPath?: string;
  durationMs?: number;
  error?: string;
}

interface BatchResult {
  total: number;
  ok: number;
  failed: number;
  items: JobResult[];
}
```

### 5.3 事件（进度）

- `convert-progress` → `{ jobId, percent, stage }`：前端据此更新进度条。
- `batch-progress` → `{ done, total }`。

---

## 6. 页面清单

| 页面 | 核心组件 | 对应引擎命令 | 备注 |
|---|---|---|---|
| 主窗口 | DropZone、FileTree、TaskList、ConvertBar | analyze_folder / convert / batch_convert | 拖入即扫描 |
| 设置 | 默认输出目录、缓存目录、输出预设、合规开关 | get_default_cache_dir | 持久化到 SQLite |
| 关于/合规 | 使用协议、免责声明 | — | 启动强提醒一次 |

---

##  ️ 7. 验收标准（EARS）

| 编号 | 功能 | 验收标准 |
|---|---|---|
| AC-01 | 扫描 | While 选择含一对 m4s 的文件夹，系统**必须**识别音频与视频轨并提示可处理 |
| AC-02 | 合并 | While 点击转换，系统**必须**将音视频合并为单个 MP4 文件 |
| AC-03 | 去头 | If 文件头部长度非 9 字节，系统**必须**自动探测并剥离正确长度 |
| AC-04 | 校验 | If 文件夹不含恰好一对 m4s，系统**必须**给出明确错误且不执行 |
| AC-05 | 批量 | While 批量模式，系统**必须**对目录下所有视频文件夹逐一处理并汇总成功/失败 |
| AC-06 | 命名 | If 存在元信息标题，系统**必须**以标题命名输出文件 |

---

## 8. 风险与应对

| 风险 | 等级 | 应对 |
|---|---|---|
| B站封装变体导致去头失败 | P1 | 自适应探测头长 + 用户可手动指定；记录失败样本迭代 |
| 音频/视频轨识别误判 | P1 | 优先 box 结构识别，大小启发式仅作兜底 |
| 大文件速度 | P2 | 仅 copy 流，不重编码 |
| 合规/版权 | P1 | 启动合规提示，明确「个人备份/学习/合理使用」，不绕过付费墙 |
| 跨平台二进制分发 | P2 | FFmpeg/MP4Box 随包分发并校验 hash |

---

## 9. 端到端验证（Spec 锁定）

```bash
# 1. 安装依赖（Tauri + React + FFmpeg 静态）
# 2. 启动开发
npm run tauri dev
# 3. 拖入一个含 2 个 m4s 的 B站缓存文件夹
#    → 断言：FileTree 显示音频/视频配对，ConvertBar 可用
# 4. 点击「转换」
#    → 断言：输出单个 .mp4，可正常播放与导入剪映
# 5. 批量：选择一个含多个视频文件夹的目录
#    → 断言：逐一处理，TaskList 汇总 ok/failed
```
