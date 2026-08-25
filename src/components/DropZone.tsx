import { useState } from 'react';
import { scanFolder, convertJobs } from '../api/engine';
import type { TaskItem, FolderScanResult } from '../types';
import './DropZone.css';

interface DropZoneProps {
  defaultCache: string | null;
  onScan: (items: TaskItem[]) => void;
  batchRunning: boolean;
  setBatchRunning: (v: boolean) => void;
}

export default function DropZone({ defaultCache, onScan, batchRunning, setBatchRunning }: DropZoneProps) {
  const [path, setPath] = useState('');
  const [hot, setHot] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastResults, setLastResults] = useState<FolderScanResult[]>([]);

  const doScan = async (p: string) => {
    if (!p.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const { results } = await scanFolder(p.trim());
      setLastResults(results);
      const items: TaskItem[] = results.map((r, i) => ({
        id: `${Date.now()}-${i}`,
        inputDir: r.folder,
        title: r.title ?? r.folder.split(/[\\/]/).pop() ?? r.folder,
        status: 'pending',
        progress: 0,
        audio: r.files.find((f) => f.role === 'audio'),
        video: r.files.find((f) => f.role === 'video'),
        error: r.valid ? undefined : r.hint,
      }));
      onScan(items);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const doConvert = async () => {
    const jobs = lastResults
      .filter((r) => r.valid)
      .map((r) => ({
        inputDir: r.folder,
        outputDir: '',
        outputName: '{title}',
        preset: 'default' as const,
      }));
    if (jobs.length === 0) {
      setError('没有可转换的任务，请先扫描有效文件夹');
      return;
    }
    setBatchRunning(true);
    setError(null);
    try {
      await convertJobs(jobs);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBatchRunning(false);
    }
  };

  return (
    <div>
      <div
        className={`dropzone ${hot ? 'hot' : ''}`}
        onDragOver={(e) => {
          e.preventDefault();
          setHot(true);
        }}
        onDragLeave={() => setHot(false)}
        onDrop={(e) => {
          e.preventDefault();
          setHot(false);
          // 浏览器安全限制：Web 版拿不到绝对路径，提示在输入框填写
          setError('Web 版无法读取本地绝对路径，请在下方输入文件夹路径');
        }}
      >
        <div className="dz-title">拖入文件夹，或输入路径</div>
        <div className="dz-sub">支持含 2 个 .m4s 的 B站缓存文件夹，扫描自动识别音视频轨</div>
      </div>

      <div className="path-row">
        <input
          className="path-input"
          placeholder="输入文件夹路径，例如 C:\Users\Administrator\Videos\bilibili"
          value={path}
          onChange={(e) => setPath(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && doScan(path)}
        />
        <button className="btn ghost" onClick={() => defaultCache && setPath(defaultCache)} disabled={!defaultCache} title="填入探测到的默认缓存目录">
          默认缓存目录
        </button>
        <button className="btn" onClick={() => doScan(path)} disabled={busy || !path.trim()}>
          {busy ? '扫描中…' : '扫描'}
        </button>
        <button className="btn primary" onClick={doConvert} disabled={batchRunning}>
          {batchRunning ? '转换中…' : '全部转换'}
        </button>
      </div>

      {error && <div className="dz-error">{error}</div>}
    </div>
  );
}
