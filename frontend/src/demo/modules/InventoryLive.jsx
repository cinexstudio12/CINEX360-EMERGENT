import { useCallback, useEffect, useState } from "react";
import { Camera, Link2, Plus, RefreshCw, Send, Upload } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Empty, Modal, Panel, Pill, Seg, Table } from "../ui";
import { api, apiError } from "@/lib/api";
import { fmtDateTime } from "@/lib/time";

// Menu, recipes and stock reminders. Levels are worked out from recipes, so they're estimates: counts keep them right.

const KIND_LABEL = { opening: "Opening count", delivery: "Delivery", count: "Stock count", waste: "Waste", adjustment: "Adjustment", usage: "Used" };
const UNIT_CHOICES = { g: ["g", "kg"], ml: ["ml", "L"], pc: ["pc"] };

// Show base quantities in friendly units: 2500 g -> "2.5 kg"
export const fmtQty = (q, unit) => {
  if (q == null) return "—";
  const n = Number(q);
  if (unit === "g" && Math.abs(n) >= 1000) return `${+(n / 1000).toFixed(2)} kg`;
  if (unit === "ml" && Math.abs(n) >= 1000) return `${+(n / 1000).toFixed(2)} L`;
  return `${+n.toFixed(1)} ${unit === "pc" ? "pcs" : unit}`;
};

const InventoryLive = () => {
  const d = useDemo();
  const tabs = [["stock", "Stock"], ["menu", "Menu & recipes"], ["reorder", "Reorder"], ["settings", "Settings"]];
  const tab = tabs.some(([t]) => t === d.tab) ? d.tab : "stock";
  return (
    <div className="space-y-6" data-testid="inventory-live">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Inventory</h1><p className="text-sm muted mt-1">Stock worked out from your recipes, with reminders before you run out.</p></div>
        <Seg options={tabs} value={tab} onChange={d.setTab} testId="inventory-tab" />
      </div>
      {tab === "stock" && <Stock />}
      {tab === "menu" && <Menu />}
      {tab === "reorder" && <Reorder />}
      {tab === "settings" && <Settings />}
    </div>
  );
};

// --- Stock ----------------------------------------------------------------------------------

const Stock = () => {
  const [rows, setRows] = useState(null);
  const [moves, setMoves] = useState([]);
  const [adding, setAdding] = useState(false);
  const [moving, setMoving] = useState(null);
  const load = useCallback(() => {
    api.get("/inventory/ingredients").then((r) => setRows(r.data)).catch(() => setRows([]));
    api.get("/inventory/movements", { params: { limit: 30 } }).then((r) => setMoves(r.data)).catch(() => {});
  }, []);
  useEffect(load, [load]);
  return (
    <>
      <Panel title="Ingredients" sub="Stock is an estimate from recipes and sales. Count regularly to correct it."
             right={<button className="btn-gold btn-sm" onClick={() => setAdding(true)} data-testid="ingredient-add"><Plus size={14} /> Ingredient</button>}>
        {rows === null ? <Empty text="Loading…" /> : rows.length === 0 ? <Empty text="No ingredients yet. Add them here, or upload recipes under Menu & recipes." /> : (
          <Table testId="ingredient-table" cols={["Ingredient", "In stock", "Daily use", "Days left", "Supplier", ""]}
                 rows={rows.map((i) => ({ cells: [
                   <span className="font-semibold">{i.name}{i.reorder && <Pill tone="warn" className="ml-2">reorder</Pill>}</span>,
                   i.stock == null ? <span className="muted">not counted</span> : fmtQty(i.stock, i.unit),
                   i.daily_use ? fmtQty(i.daily_use, i.unit) : "—", i.days_left ?? "—", i.supplier || "—",
                   <button className="btn-ghost btn-sm" onClick={() => setMoving(i)} data-testid={`stock-move-${i.name}`}>Update stock</button>,
                 ] }))} />
        )}
      </Panel>
      <Panel title="Recent stock changes">
        {moves.length === 0 ? <Empty text="Nothing yet." /> : (
          <Table testId="movement-table" cols={["When", "Ingredient", "What", "Change", "Note"]}
                 rows={moves.map((m) => ({ cells: [fmtDateTime(m.occurred_at), m.ingredient, `${KIND_LABEL[m.kind]}${m.estimated ? " (estimate)" : ""}`,
                   m.counted != null ? `counted ${fmtQty(m.counted, m.unit)}` : `${m.delta > 0 ? "+" : ""}${fmtQty(m.delta, m.unit)}`, m.note || (m.reference?.startsWith("import:") ? "From POS sales" : "—")] }))} />
        )}
      </Panel>
      <IngredientModal open={adding} onClose={() => setAdding(false)} onSaved={() => { setAdding(false); load(); }} />
      <MovementModal ingredient={moving} onClose={() => setMoving(null)} onSaved={() => { setMoving(null); load(); }} />
    </>
  );
};

const IngredientModal = ({ open, onClose, onSaved }) => {
  const empty = { name: "", unit: "kg", cost: "", wastage_pct: "0", supplier: "", supplier_email: "", reorder_point: "", lead_time_days: "2", pack_size: "" };
  const [f, setF] = useState(empty);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const num = (v) => (v === "" ? null : Number(v));
  const save = async (e) => {
    e.preventDefault(); setErr("");
    try {
      await api.post("/inventory/ingredients", { name: f.name, unit: f.unit, cost: num(f.cost), cost_unit: f.unit, wastage_pct: num(f.wastage_pct) || 0,
        supplier: f.supplier, supplier_email: f.supplier_email || null, reorder_point: num(f.reorder_point), lead_time_days: Number(f.lead_time_days || 0), pack_size: num(f.pack_size) });
      setF(empty); onSaved();
    } catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Modal open={open} onClose={onClose} title="Add an ingredient" testId="ingredient-modal">
      <form onSubmit={save} className="grid grid-cols-2 gap-3 text-sm">
        <label className="block col-span-2"><span className="text-xs muted">Name</span><input className="input mt-1" required value={f.name} onChange={set("name")} data-testid="ingredient-name" /></label>
        <label className="block"><span className="text-xs muted">Measured in</span>
          <select className="input mt-1" value={f.unit} onChange={set("unit")} data-testid="ingredient-unit">{["kg", "g", "L", "ml", "pc"].map((u) => <option key={u}>{u}</option>)}</select>
        </label>
        <label className="block"><span className="text-xs muted">Cost per {f.unit} (S$)</span><input className="input mt-1 num" type="number" step="0.0001" min="0" value={f.cost} onChange={set("cost")} /></label>
        <label className="block"><span className="text-xs muted">Wastage %</span><input className="input mt-1 num" type="number" min="0" max="89" value={f.wastage_pct} onChange={set("wastage_pct")} /></label>
        <label className="block"><span className="text-xs muted">Reorder below ({f.unit})</span><input className="input mt-1 num" type="number" step="0.001" min="0" value={f.reorder_point} onChange={set("reorder_point")} data-testid="ingredient-reorder" /></label>
        <label className="block"><span className="text-xs muted">Supplier</span><input className="input mt-1" value={f.supplier} onChange={set("supplier")} /></label>
        <label className="block"><span className="text-xs muted">Supplier email</span><input className="input mt-1" type="email" value={f.supplier_email} onChange={set("supplier_email")} /></label>
        <label className="block"><span className="text-xs muted">Delivery takes (days)</span><input className="input mt-1 num" type="number" min="0" value={f.lead_time_days} onChange={set("lead_time_days")} /></label>
        <label className="block"><span className="text-xs muted">Sold in packs of ({f.unit}, optional)</span><input className="input mt-1 num" type="number" step="0.001" min="0" value={f.pack_size} onChange={set("pack_size")} /></label>
        {err && <p className="col-span-2 text-[var(--err)]" role="alert">{err}</p>}
        <button className="btn-gold btn-md col-span-2" data-testid="ingredient-save">Save</button>
      </form>
    </Modal>
  );
};

const MovementModal = ({ ingredient, onClose, onSaved }) => {
  const [f, setF] = useState({ kind: "count", quantity: "", unit: "", note: "" });
  const [err, setErr] = useState("");
  useEffect(() => { if (ingredient) setF({ kind: ingredient.stock == null ? "opening" : "count", quantity: "", unit: UNIT_CHOICES[ingredient.unit].slice(-1)[0], note: "" }); }, [ingredient]);
  if (!ingredient) return null;
  const save = async (e) => {
    e.preventDefault(); setErr("");
    try { await api.post("/inventory/movements", { ingredient_id: ingredient.id, kind: f.kind, quantity: Number(f.quantity), unit: f.unit, note: f.note || null }); onSaved(); }
    catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Modal open onClose={onClose} title={`Update ${ingredient.name}`} testId="movement-modal">
      <form onSubmit={save} className="space-y-3 text-sm">
        <Seg options={[["count", "Count"], ["delivery", "Delivery"], ["waste", "Waste"], ...(ingredient.stock == null ? [["opening", "Opening"]] : [])]} value={f.kind} onChange={(k) => setF({ ...f, kind: k })} testId="movement-kind" />
        <p className="text-xs muted">{f.kind === "count" || f.kind === "opening" ? "How much is on the shelf right now?" : f.kind === "delivery" ? "How much arrived?" : "How much was thrown away?"}</p>
        <div className="flex gap-2">
          <input className="input num" type="number" step="0.001" min="0" required value={f.quantity} onChange={(e) => setF({ ...f, quantity: e.target.value })} data-testid="movement-qty" />
          <select className="input w-24" value={f.unit} onChange={(e) => setF({ ...f, unit: e.target.value })}>{UNIT_CHOICES[ingredient.unit].map((u) => <option key={u}>{u}</option>)}</select>
        </div>
        <input className="input" placeholder="Note (optional)" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />
        {err && <p className="text-[var(--err)]" role="alert">{err}</p>}
        <button className="btn-gold btn-md w-full" data-testid="movement-save">Save</button>
      </form>
    </Modal>
  );
};

// --- Menu & recipes -------------------------------------------------------------------------------

const Menu = () => {
  const d = useDemo();
  const [items, setItems] = useState(null);
  const [ings, setIngs] = useState([]);
  const [open, setOpen] = useState(null);
  const [unmatched, setUnmatched] = useState([]);
  const [photo, setPhoto] = useState(null);
  const [msg, setMsg] = useState("");
  const load = useCallback(() => {
    api.get("/menu/items").then((r) => setItems(r.data)).catch(() => setItems([]));
    api.get("/inventory/ingredients").then((r) => setIngs(r.data)).catch(() => {});
    api.get("/menu/unmatched").then((r) => setUnmatched(r.data)).catch(() => {});
  }, []);
  useEffect(load, [load]);

  const upload = (path) => async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    setMsg("");
    const fd = new FormData();
    fd.append("file", file);
    try {
      const r = (await api.post(path, fd)).data;
      if (path === "/menu/photo") { setPhoto(r); return; }
      setMsg(path === "/menu/import" ? `${r.created} dishes added, ${r.updated} updated.` : `${r.lines_saved} recipe lines saved (${r.dishes_created} new dishes, ${r.ingredients_created} new ingredients).`
        + (r.problems?.length ? ` ${r.problems.length} rows skipped: ${r.problems.slice(0, 3).join("; ")}` : ""));
      load();
    } catch (ex) { setMsg(apiError(ex)); }
  };
  const link = async (name, itemId) => { await api.post(`/menu/items/${itemId}/aliases`, { alias: name }); d.notify(`"${name}" linked`); load(); };
  const recalc = async () => { const r = (await api.post("/inventory/usage/recalculate")).data; d.notify(`Usage worked out again: ${r.ingredients_deducted} ingredient entries`); load(); };

  return (
    <>
      <Panel title="Menu" right={
        <div className="flex gap-2 flex-wrap">
          <label className="btn-ghost btn-sm cursor-pointer"><Upload size={13} /> Menu CSV<input type="file" accept=".csv,.xlsx,.xls" className="hidden" onChange={upload("/menu/import")} data-testid="menu-import" /></label>
          <label className="btn-ghost btn-sm cursor-pointer"><Camera size={13} /> Menu photo<input type="file" accept="image/*" className="hidden" onChange={upload("/menu/photo")} /></label>
          <label className="btn-ghost btn-sm cursor-pointer"><Upload size={13} /> Recipes CSV<input type="file" accept=".csv,.xlsx,.xls" className="hidden" onChange={upload("/inventory/recipes/import")} data-testid="recipe-import" /></label>
        </div>}>
        <p className="text-xs muted mb-4">Menu CSV: Item, Category, Price. Recipes CSV: Dish, Ingredient, Quantity, Unit (one row per ingredient).</p>
        {msg && <p className="text-sm mb-4" data-testid="menu-message">{msg}</p>}
        {items === null ? <Empty text="Loading…" /> : items.length === 0 ? <Empty text="No dishes yet." /> : (
          <Table testId="menu-table" cols={["Dish", "Category", "Price", "Recipe", "Typical sales/day"]} onRow={(m) => setOpen(m)}
                 rows={items.map((m) => ({ raw: m, cells: [m.name, m.category || "—", m.price != null ? `S$${m.price.toFixed(2)}` : "—",
                   m.recipe_lines ? `${m.recipe_lines} ingredients` : <Pill tone="warn">no recipe</Pill>,
                   m.typical_weekday != null ? `${m.typical_weekday} / ${m.typical_weekend} wknd` : "—"] }))} />
        )}
      </Panel>
      {unmatched.length > 0 && (
        <Panel title="POS names we couldn't match" sub="Link each to a dish so its sales use up ingredients." right={<button className="btn-ghost btn-sm" onClick={recalc} data-testid="usage-recalc"><RefreshCw size={13} /> Work out usage again</button>}>
          <div className="space-y-2" data-testid="unmatched-list">
            {unmatched.slice(0, 20).map((u) => (
              <div key={u.name} className="flex flex-wrap items-center gap-3 text-sm">
                <span className="flex-1 min-w-[160px]"><b>{u.name}</b> <span className="muted">· {u.sold} sold</span></span>
                <select className="input w-auto" defaultValue={u.suggested_item_id || ""} id={`link-${u.name}`}>
                  <option value="">Pick a dish…</option>
                  {(items || []).map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
                </select>
                <button className="btn-ghost btn-sm" onClick={() => { const v = document.getElementById(`link-${u.name}`).value; if (v) link(u.name, v); }}><Link2 size={13} /> Link</button>
              </div>
            ))}
          </div>
        </Panel>
      )}
      <RecipeModal item={open} ingredients={ings} onClose={() => setOpen(null)} onSaved={() => { setOpen(null); load(); }} />
      <Modal open={!!photo} onClose={() => setPhoto(null)} title="Dishes read from the photo" wide testId="menu-photo-modal">
        {photo && (
          <div className="space-y-3 text-sm">
            {photo.notes && <p className="text-xs text-[var(--warn)]">{photo.notes}</p>}
            <ul className="max-h-80 overflow-y-auto space-y-1">{photo.items.map((x, i) => <li key={i}>{x.name}{x.category ? ` · ${x.category}` : ""}{x.price != null ? ` · S$${x.price}` : ""}</li>)}</ul>
            <button className="btn-gold btn-md" onClick={async () => { await api.post("/menu/items/bulk", { items: photo.items }); setPhoto(null); load(); }}>Add {photo.items.length} dishes</button>
          </div>
        )}
      </Modal>
    </>
  );
};

const RecipeModal = ({ item, ingredients, onClose, onSaved }) => {
  const [lines, setLines] = useState([]);
  const [meta, setMeta] = useState(null);
  const [cost, setCost] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!item) return;
    setErr("");
    setMeta({ name: item.name, category: item.category || "", price: item.price ?? "", aliases: item.aliases.join(", "), typical_weekday: item.typical_weekday ?? "", typical_weekend: item.typical_weekend ?? "" });
    api.get(`/menu/items/${item.id}/recipe`).then((r) => { setLines(r.data.lines.map((l) => ({ ingredient_id: l.ingredient_id, quantity: l.quantity, unit: l.unit }))); setCost(r.data); });
  }, [item]);
  if (!item || !meta) return null;
  const unitOf = (id) => ingredients.find((i) => i.id === id)?.unit || "g";
  const save = async () => {
    setErr("");
    const n = (v) => (v === "" ? null : Number(v));
    try {
      await api.put(`/menu/items/${item.id}`, { name: meta.name, category: meta.category || null, price: n(meta.price), active: true,
        aliases: meta.aliases.split(",").map((x) => x.trim()).filter(Boolean), typical_weekday: n(meta.typical_weekday), typical_weekend: n(meta.typical_weekend) });
      await api.put(`/menu/items/${item.id}/recipe`, lines.filter((l) => l.ingredient_id && l.quantity).map((l) => ({ ...l, quantity: Number(l.quantity) })));
      onSaved();
    } catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Modal open onClose={onClose} title={item.name} wide testId="recipe-modal">
      <div className="space-y-4 text-sm">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <label className="block col-span-2"><span className="text-xs muted">Name</span><input className="input mt-1" value={meta.name} onChange={(e) => setMeta({ ...meta, name: e.target.value })} /></label>
          <label className="block"><span className="text-xs muted">Price (S$)</span><input className="input mt-1 num" type="number" step="0.01" value={meta.price} onChange={(e) => setMeta({ ...meta, price: e.target.value })} /></label>
          <label className="block"><span className="text-xs muted">Category</span><input className="input mt-1" value={meta.category} onChange={(e) => setMeta({ ...meta, category: e.target.value })} /></label>
          <label className="block col-span-2"><span className="text-xs muted">Names in POS exports (comma separated)</span><input className="input mt-1" value={meta.aliases} onChange={(e) => setMeta({ ...meta, aliases: e.target.value })} /></label>
          <label className="block"><span className="text-xs muted">Usually sold / weekday</span><input className="input mt-1 num" type="number" min="0" value={meta.typical_weekday} onChange={(e) => setMeta({ ...meta, typical_weekday: e.target.value })} data-testid="typical-weekday" /></label>
          <label className="block"><span className="text-xs muted">/ weekend day</span><input className="input mt-1 num" type="number" min="0" value={meta.typical_weekend} onChange={(e) => setMeta({ ...meta, typical_weekend: e.target.value })} /></label>
        </div>
        <div>
          <p className="text-xs muted mb-2">Recipe for one portion {cost?.cost != null && `· cost S$${cost.cost.toFixed(2)}${cost.food_cost_pct != null ? ` (${cost.food_cost_pct}% of price)` : ""}`}</p>
          <div className="space-y-2" data-testid="recipe-lines">
            {lines.map((l, i) => (
              <div key={i} className="flex gap-2">
                <select className="input" value={l.ingredient_id} onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, ingredient_id: e.target.value, unit: unitOf(e.target.value) } : x)))}>
                  <option value="">Ingredient…</option>{ingredients.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
                </select>
                <input className="input w-28 num" type="number" step="0.001" min="0" value={l.quantity} onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, quantity: e.target.value } : x)))} />
                <select className="input w-20" value={l.unit} onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, unit: e.target.value } : x)))}>
                  {(UNIT_CHOICES[unitOf(l.ingredient_id)] || ["g"]).map((u) => <option key={u}>{u}</option>)}
                </select>
                <button className="btn-ghost btn-sm" onClick={() => setLines(lines.filter((_, j) => j !== i))} aria-label="Remove">×</button>
              </div>
            ))}
          </div>
          <button className="btn-ghost btn-sm mt-2" onClick={() => setLines([...lines, { ingredient_id: "", quantity: "", unit: "g" }])} data-testid="recipe-add-line"><Plus size={13} /> Ingredient</button>
        </div>
        {err && <p className="text-[var(--err)]" role="alert">{err}</p>}
        <button className="btn-gold btn-md" onClick={save} data-testid="recipe-save">Save</button>
      </div>
    </Modal>
  );
};

// --- Reorder ------------------------------------------------------------------------------------

const Reorder = () => {
  const d = useDemo();
  const [groups, setGroups] = useState(null);
  const [qty, setQty] = useState({});
  useEffect(() => { api.get("/inventory/reorder").then((r) => setGroups(r.data)).catch(() => setGroups([])); }, []);
  const send = async (g) => {
    try {
      const r = (await api.post("/inventory/orders/send", { lines: g.lines.map((l) => ({ ingredient_id: l.ingredient_id, quantity: Number(qty[l.ingredient_id] ?? l.suggested_quantity) })) })).data;
      d.notify(`Order emailed to ${r.sent_to}`);
    } catch (ex) { d.notify(apiError(ex)); }
  };
  if (groups === null) return <Empty text="Loading…" />;
  if (!groups.length) return <Panel><Empty text="Nothing to reorder right now. Ingredients appear here before they run out (once they've been counted)." /></Panel>;
  return groups.map((g) => (
    <Panel key={g.supplier || "none"} title={g.supplier || "No supplier set"} sub={g.estimated_cost ? `About S$${g.estimated_cost.toFixed(2)}` : undefined} testId="reorder-group"
           right={g.supplier_email && <button className="btn-gold btn-sm" onClick={() => send(g)} data-testid="reorder-send"><Send size={13} /> Email order</button>}>
      <Table cols={["Ingredient", "In stock", "Why", "Order (base unit)"]}
             rows={g.lines.map((l) => ({ cells: [l.name, fmtQty(l.stock, l.unit), l.days_left != null ? `${l.days_left} days left` : l.reason,
               <span className="flex items-center gap-2"><input className="input w-28 num" type="number" min="0" value={qty[l.ingredient_id] ?? l.suggested_quantity} onChange={(e) => setQty({ ...qty, [l.ingredient_id]: e.target.value })} />{l.unit}</span>] }))} />
    </Panel>
  ));
};

// --- Settings -----------------------------------------------------------------------------------

const Settings = () => {
  const d = useDemo();
  const [s, setS] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get("/inventory/settings").then((r) => setS({ ...r.data, reminder_emails: r.data.reminder_emails.join(", "), whatsapp_to: r.data.whatsapp_to || "" })); }, []);
  if (!s) return <Empty text="Loading…" />;
  const save = async () => {
    setErr("");
    try {
      await api.put("/inventory/settings", { mode: s.mode, safety_days: Number(s.safety_days), cover_days: Number(s.cover_days), outlet_id: s.outlet_id || null,
        reminder_emails: s.reminder_emails.split(",").map((x) => x.trim()).filter(Boolean), whatsapp_to: s.whatsapp_to || null });
      d.notify("Saved");
    } catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Panel title="How usage is worked out">
      <div className="space-y-3 text-sm">
        <label className="flex items-start gap-2"><input type="radio" checked={s.mode === "sales"} onChange={() => setS({ ...s, mode: "sales" })} data-testid="mode-sales" />
          <span><b>From sales</b><span className="block text-xs muted">Every POS import with item-level sales uses up its dishes' ingredients. Most accurate.</span></span></label>
        <label className="flex items-start gap-2"><input type="radio" checked={s.mode === "averages"} onChange={() => setS({ ...s, mode: "averages" })} data-testid="mode-averages" />
          <span><b>From typical sales</b><span className="block text-xs muted">Set how many of each dish you usually sell (Menu & recipes). Usage is estimated daily, with no uploads.</span></span></label>
        <div className="grid sm:grid-cols-2 gap-3 pt-2">
          <label className="block"><span className="text-xs muted">Extra days of safety stock</span><input className="input mt-1 num" type="number" min="0" value={s.safety_days} onChange={(e) => setS({ ...s, safety_days: e.target.value })} /></label>
          <label className="block"><span className="text-xs muted">Order enough for (days)</span><input className="input mt-1 num" type="number" min="1" value={s.cover_days} onChange={(e) => setS({ ...s, cover_days: e.target.value })} /></label>
          <label className="block"><span className="text-xs muted">Also email reminders to</span><input className="input mt-1" value={s.reminder_emails} onChange={(e) => setS({ ...s, reminder_emails: e.target.value })} /></label>
          <label className="block"><span className="text-xs muted">WhatsApp reminders to (optional)</span><input className="input mt-1" value={s.whatsapp_to} onChange={(e) => setS({ ...s, whatsapp_to: e.target.value })} /></label>
        </div>
        <p className="text-xs muted">Reminders go to owners and managers each morning when something will run out within its delivery time.</p>
        {err && <p className="text-[var(--err)]">{err}</p>}
        <button className="btn-gold btn-md" onClick={save} data-testid="inventory-settings-save">Save</button>
      </div>
    </Panel>
  );
};

export default InventoryLive;
