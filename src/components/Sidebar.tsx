interface SidebarProps {
  engineOk: boolean | null;
}

const NAV = [
  { key: 'convert', label: '转换', icon: 'M4 7h16M4 12h16M4 17h10' },
  { key: 'batch', label: '批量', icon: 'M3 4h7v7H3zM14 4h7v7h-7zM3 14h7v6H3zM14 14h7v6h-7z' },
  { key: 'settings', label: '设置', icon: 'M12 12m-3 0a3 3 0 1 0 6 0a3 3 0 1 0-6 0M19 12a7 7 0 0 0-.1-1l2-1.5-2-3.5-2.3 1a7 7 0 0 0-1.7-1L14 2h-4l-.9 2.5a7 7 0 0 0-1.7 1l-2.3-1-2 3.5 2 1.5a7 7 0 0 0 0 2l-2 1.5 2 3.5 2.3-1a7 7 0 0 0 1.7 1L10 22h4l.9-2.5a7 7 0 0 0 1.7-1l2.3 1 2-3.5-2-1.5c.1-.3.1-.7.1-1Z' },
  { key: 'about', label: '关于', icon: 'M12 12m-9 0a9 9 0 1 0 18 0a9 9 0 1 0-18 0M12 11v5M12 8h.01' },
];

export default function Sidebar({ engineOk }: SidebarProps) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="logo">C</div>
        ClipFlow
      </div>
      {NAV.map((n) => (
        <div key={n.key} className={`nav-item ${n.key === 'convert' ? 'active' : ''}`}>
          <svg viewBox="0 0 24 24" fill="none" stroke={n.key === 'convert' ? '#E6E9EF' : '#9AA3B2'} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d={n.icon} />
          </svg>
          {n.label}
        </div>
      ))}
      <div className="sidebar-foot">
        <span className={`dot ${engineOk ? 'ok' : engineOk === false ? 'err' : ''}`} />
        {engineOk === null ? '连接引擎…' : engineOk ? '引擎已连接' : '引擎离线'}
      </div>
    </aside>
  );
}
