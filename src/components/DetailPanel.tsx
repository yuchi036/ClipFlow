import type { TaskItem } from '../types';
import './DetailPanel.css';

interface DetailPanelProps {
  task: TaskItem | null;
}

function fmtSize(n?: number) {
  if (n == null) return '-';
  if (n > 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  if (n > 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${n} B`;
}

export default function DetailPanel({ task }: DetailPanelProps) {
  return (
    <aside className="detail">
      {task ? (
        <>
          <h3>选中文件</h3>
          <div className="row"><span>标题</span><span title={task.title}>{task.title}</span></div>
          <div className="row"><span>音频轨</span><span title={task.audio?.path}>{task.audio ? task.audio.path.split(/[\\/]/).pop() : '-'} {task.audio ? `(${fmtSize(task.audio.size)})` : ''}</span></div>
          <div className="row"><span>视频轨</span><span title={task.video?.path}>{task.video ? task.video.path.split(/[\\/]/).pop() : '-'} {task.video ? `(${fmtSize(task.video.size)})` : ''}</span></div>
          <div className="row"><span>状态</span><span>{task.status}</span></div>
          {task.error && (
            <div className="row"><span>错误</span><span className="err-text" title={task.error}>{task.error}</span></div>
          )}
          {task.outputPath && (
            <div className="row"><span>输出</span><span title={task.outputPath}>{task.outputPath}</span></div>
          )}
          <div className="preview">MP4 预览占位 · 本地处理 · 不上传</div>
        </>
      ) : (
        <>
          <h3>选中文件</h3>
          <div className="preview">未选择任务</div>
        </>
      )}
    </aside>
  );
}
