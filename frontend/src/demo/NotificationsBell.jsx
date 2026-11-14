import { useCallback, useEffect, useRef, useState } from "react";
import { Bell } from "lucide-react";
import { useDemo } from "./DemoContext";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/time";

// In-app notifications (F19): today's actions, low credits, blocked campaigns. Checked every few minutes.

const NotificationsBell = () => {
  const d = useDemo();
  const [data, setData] = useState(null);
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const load = useCallback(() => { api.get("/notifications").then((r) => setData(r.data)).catch(() => {}); }, []);
  useEffect(() => { load(); const t = setInterval(load, 180000); return () => clearInterval(t); }, [load]);
  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const openItem = async (n) => {
    setOpen(false);
    if (!n.read) { await api.post("/notifications/read", { ids: [n.id] }).catch(() => {}); load(); }
    if (n.link?.module) d.go(n.link.module, n.link.tab || null);
  };
  const readAll = async () => { await api.post("/notifications/read", {}).catch(() => {}); load(); };

  return (
    <div className="relative" ref={ref}>
      <button className="relative p-2 rounded-full hover:bg-white/5" onClick={() => setOpen((o) => !o)} aria-label="Notifications" data-testid="notifications-bell">
        <Bell size={18} />
        {data?.unread > 0 && <span className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] px-1 rounded-full bg-[var(--gold)] text-black text-[10px] font-bold grid place-items-center" data-testid="notifications-count">{data.unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-80 max-w-[90vw] card-2 p-2 z-50 shadow-xl" data-testid="notifications-panel">
          <div className="flex items-center justify-between px-2 py-1.5"><p className="text-sm font-semibold">Notifications</p>
            {data?.unread > 0 && <button className="text-xs text-[var(--gold)]" onClick={readAll}>Mark all read</button>}</div>
          {!data?.items.length ? <p className="text-sm muted px-2 py-4">Nothing yet.</p> : data.items.map((n) => (
            <button key={n.id} onClick={() => openItem(n)} className={`w-full text-left rounded-lg px-2 py-2 hover:bg-white/5 ${n.read ? "opacity-60" : ""}`} data-testid="notification-item">
              <p className="text-sm font-medium flex items-center gap-2">{!n.read && <span className="w-1.5 h-1.5 rounded-full bg-[var(--gold)]" />}{n.title}</p>
              {n.body && <p className="text-xs muted line-clamp-2">{n.body}</p>}
              <p className="text-[10px] muted mt-0.5">{fmtDateTime(n.created_at)}</p>
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

export default NotificationsBell;
