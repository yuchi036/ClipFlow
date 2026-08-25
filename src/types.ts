// ClipFlow 类型定义 — 对齐 docs/Spec.md §5.2（前端 ↔ 引擎契约）

export type TrackRole = 'audio' | 'video';

export interface MediaFile {
  role: TrackRole;
  path: string;
  size: number;
  codec?: string; // 探测到的编码，如 h264 / aac
}

export interface FolderScanResult {
  folder: string;
  files: MediaFile[]; // 识别出的音视频配对
  title?: string; // 来自元信息
  valid: boolean; // 是否可处理（恰好一对音视频）
  hint?: string; // 不可用时给用户的提示
}

export type Preset = 'default' | 'premiere' | 'davinci' | 'jianying';

export interface ConvertJob {
  inputDir: string;
  outputDir: string;
  outputName: string; // 支持 {title} 模板
  preset: Preset;
}

export type JobStatus = 'pending' | 'running' | 'ok' | 'error';

export interface JobResult {
  status: 'ok' | 'error';
  outputPath?: string;
  durationMs?: number;
  error?: string;
}

export interface BatchResult {
  total: number;
  ok: number;
  failed: number;
  items: JobResult[];
}

// 前端任务列表项（运行时状态）
export interface TaskItem {
  id: string;
  inputDir: string;
  title: string;
  status: JobStatus;
  progress: number; // 0-100
  stage?: string;
  error?: string;
  outputPath?: string;
  audio?: MediaFile;
  video?: MediaFile;
}
