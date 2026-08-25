import { useEffect, useState } from 'react';
import Sidebar from './components/Sidebar';
import DropZone from './components/DropZone';
import TaskList from './components/TaskList';
import DetailPanel from './components/DetailPanel';
import { health, getDefaultCacheDir } from './api/engine';
import type { TaskItem } from './types';
import './App.css';

export default function App() {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [engineOk, setEngineOk] = useState<boolean | null>(null);
  const [defaultCache, setDefaultCache] = useState<string | null>(null);
  const [batchRunning, setBatchRunning] = useState(false);

  useEffect(() => {
    health().then((h) => setEngineOk(h.ok));
    getDefaultCacheDir().then((r) => setDefaultCache(r.path));
  }, []);

  const addTasks = (items: TaskItem[]) => {
    setTasks((prev) => [...prev, ...items]);
  };

  const updateTask = (id: string, patch: Partial<TaskItem>) => {
    setTasks((prev) => prev.map((t) => (t.id === id ? { ...t, ...patch } : t)));
  };

  const selected = tasks.find((t) => t.id === selectedId) ?? null;

  return (
    <div className="app">
      <Sidebar engineOk={engineOk} />
      <section className="main">
        <div className="head">
          <div>
            <h1>视频可用性转换</h1>
            <div className="sub">把 B站/网页缓存的 m4s 分片，合并成剪辑软件可直接用的 MP4</div>
          </div>
          {engineOk === false && (
            <span className="engine-warn">引擎未启动：请运行 python engine/clipflow_engine.py</span>
          )}
        </div>

        <DropZone
          defaultCache={defaultCache}
          onScan={(scans) => addTasks(scans)}
          batchRunning={batchRunning}
          setBatchRunning={setBatchRunning}
        />

        <div className="section-title">任务列表</div>
        <TaskList
          tasks={tasks}
          selectedId={selectedId}
          onSelect={setSelectedId}
          onUpdate={updateTask}
        />
      </section>

      <DetailPanel task={selected} />
    </div>
  );
}
