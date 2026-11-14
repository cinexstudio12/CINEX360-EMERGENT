import { useCallback, useEffect, useState } from "react";
import { Plus, Sparkles, Trash2 } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Empty, Panel, Pill } from "../ui";
import { api, apiError } from "@/lib/api";
import { todayInBusiness } from "@/lib/time";

// The next 30 days: festivals and holidays that matter to you, your own events, quiet days, and planned posts.

export const TYPE = {
  public_holiday: ["Public holiday", "gold"], festival: ["Festival", "gold"], occasion: ["Occasion", "muted"], quiet: ["Quiet day", "warn"],
  event: ["Your event", "ok"], closure: ["Closed", "err"], promo: ["Your promotion", "ok"], post: ["Post", "ok"], campaign: ["Campaign", "muted"],
};

// Group calendar items by week (Monday start), then by date
export const groupByWeek = (items) => {
  const weeks = [];
  for (const it of items) {
    const d = new Date(`${it.date}T00:00:00`);
    const monday = new Date(d);
    monday.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    // Local date parts: toISOString() would shift to UTC (the previous day in Singapore)
    const key = `${monday.getFullYear()}-${String(monday.getMonth() + 1).padStart(2, "0")}-${String(monday.getDate()).padStart(2, "0")}`;
    let w = weeks.find((x) => x.key === key);
    if (!w) { w = { key, days: [] }; weeks.push(w); }
    let day = w.days.find((x) => x.date === it.date);
    if (!day) { day = { date: it.date, items: [] }; w.days.push(day); }
    day.items.push(it);
  }
  return weeks;
};

const dayLabel = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-SG", { weekday: "short", day: "numeric", month: "short" });

const CalendarLive = () => {
  const d = useDemo();
  const [data, setData] = useState(null);
  const [showAll, setShowAll] = useState(false);
  const [busy, setBusy] = useState(null);
  const [form, setForm] = useState(null);
  const load = useCallback(() => {
    api.get("/calendar", { params: { days: 30 } }).then((r) => setData(r.data)).catch(() => setData(false));
  }, []);
  useEffect(load, [load]);

  const draft = async (it) => {
    setBusy(it.key);
    try { await api.post("/content/drafts", { occasion: it.key, count: 3 }); d.notify(`3 drafts written for ${it.title}`); d.go("content", "posts"); }
    catch (ex) { d.notify(apiError(ex)); }
    setBusy(null);
  };
  const remove = async (it) => { await api.delete(`/calendar/events/${it.id}`); load(); };

  const items = data ? data.items.filter((x) => showAll || x.relevant) : [];
  const hidden = data ? data.items.length - items.length : 0;
  return (
    <div className="space-y-6" data-testid="calendar-live">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Calendar</h1><p className="text-sm muted mt-1">The next 30 days, and what to plan for.</p></div>
        <button className="btn-gold btn-md" onClick={() => setForm({ event_date: todayInBusiness(), title: "", kind: "event", notes: "" })} data-testid="calendar-add"><Plus size={15} /> Add your event</button>
      </div>
      {form && <EventForm form={form} setForm={setForm} onSaved={() => { setForm(null); load(); }} />}
      {data === null ? <Empty text="Loading…" /> : data === false ? <Empty text="Couldn't load the calendar." /> : (
        <>
          {groupByWeek(items).map((w) => (
            <Panel key={w.key} title={`Week of ${dayLabel(w.key)}`}>
              <div className="space-y-3">
                {w.days.map((day) => (
                  <div key={day.date} className="flex gap-4" data-testid={`calendar-day-${day.date}`}>
                    <p className="w-24 shrink-0 text-xs muted pt-1">{dayLabel(day.date)}</p>
                    <div className="flex-1 space-y-2">
                      {day.items.map((it) => (
                        <div key={it.key} className="card-2 px-3 py-2 flex items-center gap-3 flex-wrap text-sm" data-testid={`calendar-item-${it.type}`}>
                          <Pill tone={TYPE[it.type]?.[1] || "muted"}>{TYPE[it.type]?.[0] || it.type}</Pill>
                          <span className="font-medium">{it.title}</span>
                          {(it.idea || it.reason || it.notes) && <span className="text-xs muted flex-1 min-w-[160px]">{it.idea || it.reason || it.notes}</span>}
                          {["public_holiday", "festival", "occasion"].includes(it.type) && (
                            <button className="btn-ghost btn-sm ml-auto" disabled={busy === it.key} onClick={() => draft(it)} data-testid={`calendar-draft-${it.key}`}>
                              <Sparkles size={13} /> {busy === it.key ? "Writing…" : "Draft a post"}
                            </button>
                          )}
                          {it.id && ["event", "closure", "promo"].includes(it.type) && <button className="ml-auto p-1.5 rounded hover:bg-white/5" onClick={() => remove(it)} aria-label="Remove"><Trash2 size={13} /></button>}
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </Panel>
          ))}
          {items.length === 0 && <Panel><Empty text="Nothing in the next 30 days." /></Panel>}
          {hidden > 0 && <button className="text-sm muted underline" onClick={() => setShowAll(true)} data-testid="calendar-show-all">Show {hidden} more that may not suit your cuisine</button>}
        </>
      )}
    </div>
  );
};

const EventForm = ({ form, setForm, onSaved }) => {
  const [err, setErr] = useState("");
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const save = async (e) => {
    e.preventDefault(); setErr("");
    try { await api.post("/calendar/events", { ...form, end_date: form.end_date || null, notes: form.notes || null }); onSaved(); }
    catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Panel title="Add your event">
      <form onSubmit={save} className="grid sm:grid-cols-4 gap-3 text-sm" data-testid="calendar-form">
        <label className="block sm:col-span-2"><span className="text-xs muted">What</span><input className="input mt-1" required value={form.title} onChange={set("title")} placeholder="e.g. Pasar malam outside, closed for renovation" data-testid="calendar-title" /></label>
        <label className="block"><span className="text-xs muted">Date</span><input className="input mt-1" type="date" required value={form.event_date} onChange={set("event_date")} data-testid="calendar-date" /></label>
        <label className="block"><span className="text-xs muted">Type</span>
          <select className="input mt-1" value={form.kind} onChange={set("kind")}><option value="event">Local event</option><option value="promo">Our promotion</option><option value="closure">We're closed</option></select></label>
        <label className="block sm:col-span-4"><span className="text-xs muted">Notes (optional)</span><input className="input mt-1" value={form.notes} onChange={set("notes")} /></label>
        {err && <p className="sm:col-span-4 text-[var(--err)]">{err}</p>}
        <div className="flex gap-2"><button className="btn-gold btn-md" data-testid="calendar-save">Save</button><button type="button" className="btn-ghost btn-md" onClick={() => setForm(null)}>Cancel</button></div>
      </form>
    </Panel>
  );
};

export default CalendarLive;
