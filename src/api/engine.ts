// 引擎 API 封装 — 通过 Vite 代理 /api → 本地 Python 引擎 (127.0.0.1:8765)
// 契约对齐 docs/Spec.md §5
import type { FolderScanResult, ConvertJob, BatchResult } from '../types';

const BASE = '/api';

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`引擎错误 ${res.status}: ${text.slice(0, 200)}`);
  }
  return res.json() as Promise<T>;
}

export async function health(): Promise<{ ok: boolean; version?: string }> {
  try {
    return await post('/health', {});
  } catch {
    return { ok: false };
  }
}

export async function getDefaultCacheDir(): Promise<{ path: string | null }> {
  return post('/default_cache_dir', {});
}

export async function scanFolder(path: string): Promise<{ results: FolderScanResult[] }> {
  return post('/scan', { path });
}

export async function convertJobs(jobs: ConvertJob[]): Promise<BatchResult> {
  return post('/convert', { jobs });
}

export async function scanAndConvert(path: string, outputDir: string, preset = 'default'): Promise<BatchResult> {
  return post('/scan_and_convert', { path, outputDir, preset });
}
