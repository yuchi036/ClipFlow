import type { TaskItem } from '../types';
import './TaskList.css';

interface TaskListProps {
  tasks: TaskItem[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onUpdate: (id: string, patch: Partial<TaskItem>) => void;
}

const BADGE: Record<TaskItem['status'], { cls: string; text: string }> = {
  pending: { cls: 'b-idle', text: '待处理' },
  running: { cls: 'b-run', text: '转换中' },
  ok: { cls: 'b-ok', text: '完成' },
  error: { cls: 'b-err', text: '失败' },
};

export default function TaskList({ tasks, selectedId, onSelect }: TaskListProps) {
  if (tasks.length === 0) {
    return <div className="empty">还没有任务 — 输入文件夹路径或拖入目录开始扫描</div>;
  }

  return (
    <div className="task-list">
      {tasks.map((t) => {
        const badge = BADGE[t.status];
        const progress = t.status === 'ok' ? 100 : t.status === 'error' ? Math.max(t.progress, 5) : t.progress;
        const barCls = t.status === 'ok' ? 'done' : t.status === 'error' ? 'err' : '';
        return (
          <div
            key={t.id}
            className={`task ${selectedId === t.id ? 'selected' : ''}`}
            onClick={() => onSelect(t.id)}
          >
            <div className="task-name" title={t.inputDir}>
              {t.title}
            </div>
            <span className={`badge ${badge.cls}`}>{badge.text}</span>
            <div className={`bar ${barCls}`}>
              <i style={{ width: `${progress}%` }} />
            </div>
            {t.error && <div className="task-err">{t.error}</div>}
          </div>
        );
      })}
    </div>
  );
}
