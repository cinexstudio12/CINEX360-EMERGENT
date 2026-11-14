import { useCallback, useEffect, useState } from "react";
import { Check, Copy, Download, ImagePlus, Instagram, Sparkles, Trash2, Upload, Wand2 } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Empty, Panel, Pill, Seg } from "../ui";
import { api, apiError, assetUrl } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/time";

// Content: Instagram post drafts (written by AI, approved by the owner) and the photo library.

export const SECTIONS = [["posts", "Posts"], ["photos", "Photos"]];
export const KIND_LABEL = { upload: "Your photo", quick_fix: "Quick fix", enhanced: "AI-enhanced", generated: "AI-generated" };
export const postText = (p) => p.caption + (p.hashtags?.length ? "\n\n" + p.hashtags.map((h) => `#${h}`).join(" ") : "");

const ContentLive = () => {
  const d = useDemo();
  const [section, setSection] = useState(SECTIONS.some(([s]) => s === d.tab) ? d.tab : "posts");
  useEffect(() => { if (SECTIONS.some(([s]) => s === d.tab)) setSection(d.tab); }, [d.tab]);
  return (
    <div className="space-y-6" data-testid="content-live">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Content</h1><p className="text-sm muted mt-1">Posts for Instagram, written with you, and the photos to go with them.</p></div>
        <Seg options={SECTIONS} value={section} onChange={setSection} testId="content-section" />
      </div>
      {section === "posts" ? <Posts /> : <Photos />}
    </div>
  );
};

// --- Posts --------------------------------------------------------------------------------------

const Posts = () => {
  const d = useDemo();
  const [data, setData] = useState(null);
  const [photos, setPhotos] = useState([]);
  const [occasions, setOccasions] = useState([]);
  const [form, setForm] = useState({ occasion: "", idea: "", media_ids: [] });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const load = useCallback(() => {
    api.get("/content").then((r) => setData(r.data)).catch(() => setData(false));
    api.get("/media").then((r) => setPhotos(r.data.items)).catch(() => {});
    api.get("/calendar", { params: { days: 45 } }).then((r) => setOccasions(r.data.items.filter((x) => ["public_holiday", "festival", "occasion"].includes(x.type) && x.relevant))).catch(() => {});
  }, []);
  useEffect(load, [load]);

  const write = async (e) => {
    e.preventDefault(); setBusy(true); setErr("");
    try {
      await api.post("/content/drafts", { occasion: form.occasion || null, idea: form.idea || null, count: 3, media_ids: form.media_ids });
      setForm({ occasion: "", idea: "", media_ids: [] }); load();
    } catch (ex) { setErr(apiError(ex)); }
    setBusy(false);
  };

  const groups = data ? [["draft", "Drafts to review"], ["approved", "Approved: ready to post"], ["scheduled", "Scheduled"], ["published", "Posted"]]
    .map(([s, t]) => [s, t, data.items.filter((p) => p.status === s)]).filter(([, , items]) => items.length) : [];
  return (
    <>
      {data && !data.instagram_connected && (
        <p className="text-xs muted flex items-center gap-2" data-testid="instagram-note"><Instagram size={14} /> Instagram isn't connected yet (waiting for Meta's approval). Approved posts give you the caption and photo to post yourself.</p>
      )}
      <Panel title="Write new drafts" sub={data && !data.ai ? "AI writing isn't switched on yet, so drafts use simple templates." : "Three different drafts to choose from."}>
        <form onSubmit={write} className="grid sm:grid-cols-2 gap-3 text-sm" data-testid="content-form">
          <label className="block"><span className="text-xs muted">For an occasion (optional)</span>
            <select className="input mt-1" value={form.occasion} onChange={(e) => setForm({ ...form, occasion: e.target.value })} data-testid="content-occasion">
              <option value="">Everyday post</option>
              {occasions.map((o) => <option key={o.key} value={o.key}>{`${o.title} (${fmtDate(o.date)})`}</option>)}
            </select></label>
          <label className="block"><span className="text-xs muted">Your idea (optional)</span>
            <input className="input mt-1" placeholder="e.g. new chendol, lunch set S$9.90" value={form.idea} onChange={(e) => setForm({ ...form, idea: e.target.value })} data-testid="content-idea" /></label>
          {photos.length > 0 && (
            <div className="sm:col-span-2"><p className="text-xs muted mb-2">Photo (optional)</p>
              <div className="flex gap-2 overflow-x-auto pb-1">{photos.slice(0, 12).map((ph) => {
                const on = form.media_ids.includes(ph.id);
                return <button type="button" key={ph.id} onClick={() => setForm({ ...form, media_ids: on ? [] : [ph.id] })} className={`shrink-0 rounded-lg overflow-hidden border-2 ${on ? "border-[var(--gold)]" : "border-transparent"}`} data-testid="content-photo-pick"><img src={assetUrl(ph.url)} alt="" className="w-16 h-16 object-cover" /></button>;
              })}</div></div>
          )}
          {err && <p className="sm:col-span-2 text-[var(--err)]" role="alert">{err}</p>}
          <button className="btn-gold btn-md justify-self-start" disabled={busy} data-testid="content-write"><Sparkles size={15} /> {busy ? "Writing…" : "Write 3 drafts"}</button>
        </form>
      </Panel>
      {data === null ? <Empty text="Loading…" /> : data === false ? <Empty text="Couldn't load posts." /> : groups.length === 0 ? <Panel><Empty text="No posts yet. Write your first drafts above." /></Panel> : (
        groups.map(([s, title, items]) => (
          <Panel key={s} title={title} testId={`content-group-${s}`}>
            <div className="grid lg:grid-cols-2 gap-4">{items.map((p) => <PostCard key={p.id} post={p} photos={photos} onChange={load} notify={d.notify} />)}</div>
          </Panel>
        ))
      )}
    </>
  );
};

const PostCard = ({ post, photos, onChange, notify }) => {
  const [caption, setCaption] = useState(post.caption);
  const [tags, setTags] = useState(post.hashtags.join(" "));
  const [mediaIds, setMediaIds] = useState(post.media_ids);
  const [err, setErr] = useState("");
  const editable = post.status === "draft" || post.status === "approved";
  const dirty = caption !== post.caption || tags !== post.hashtags.join(" ") || mediaIds.join() !== post.media_ids.join();
  const photo = post.media[0];

  const call = async (fn) => { setErr(""); try { await fn(); onChange(); } catch (ex) { setErr(apiError(ex)); } };
  const save = () => api.put(`/content/${post.id}`, { caption, hashtags: tags.split(/[\s,]+/).filter(Boolean), media_ids: mediaIds });
  const approve = () => call(async () => { if (dirty) await save(); await api.post(`/content/${post.id}/approve`, {}); notify("Approved"); });
  const copy = () => navigator.clipboard?.writeText(postText(post)).then(() => notify("Caption copied"), () => {});

  return (
    <div className="card-2 p-4 flex flex-col gap-3" data-testid="post-card">
      <div className="flex items-center gap-2 text-xs">
        <Pill tone={post.status === "published" ? "ok" : post.status === "approved" ? "gold" : "muted"}>{post.status}</Pill>
        {post.source === "template" && <Pill>template</Pill>}
        {post.occasion && <span className="muted">{post.occasion.replace(/-\d{4}$/, "").replace(/-/g, " ")}</span>}
        <span className="muted ml-auto">{post.published_at ? `Posted ${fmtDateTime(post.published_at)}` : fmtDate(post.created_at)}</span>
      </div>
      {photo ? (
        <div className="relative"><img src={assetUrl(photo.url)} alt="" className="w-full max-h-64 object-cover rounded-lg" />{photo.ai_generated && <span className="absolute top-2 left-2"><Pill tone="gold">AI</Pill></span>}</div>
      ) : editable && photos.length > 0 ? (
        <select className="input text-xs" value="" onChange={(e) => setMediaIds(e.target.value ? [e.target.value] : [])} data-testid="post-photo-select">
          <option value="">Add a photo…</option>{photos.map((ph) => <option key={ph.id} value={ph.id}>{`${ph.title || KIND_LABEL[ph.kind]} (${fmtDate(ph.created_at)})`}</option>)}
        </select>
      ) : editable && <p className="text-xs text-[var(--warn)]">Instagram posts need a photo: add one in Photos.</p>}
      {editable ? (
        <>
          <textarea className="input h-28 py-2 text-sm" value={caption} onChange={(e) => setCaption(e.target.value)} maxLength={2200} data-testid="post-caption" />
          <input className="input text-xs" value={tags} onChange={(e) => setTags(e.target.value)} placeholder="hashtags" data-testid="post-tags" />
        </>
      ) : <p className="text-sm whitespace-pre-wrap">{postText(post)}</p>}
      {err && <p className="text-sm text-[var(--err)]" role="alert">{err}</p>}
      <div className="flex gap-2 flex-wrap">
        {post.status === "draft" && <>
          <button className="btn-gold btn-sm" onClick={approve} data-testid="post-approve"><Check size={13} /> Approve</button>
          {dirty && <button className="btn-ghost btn-sm" onClick={() => call(async () => { await save(); notify("Saved"); })} data-testid="post-save">Save</button>}
          <button className="btn-ghost btn-sm" onClick={() => call(() => api.post(`/content/${post.id}/skip`))} data-testid="post-skip">Skip</button>
        </>}
        {post.status === "approved" && <>
          <button className="btn-ghost btn-sm" onClick={copy} data-testid="post-copy"><Copy size={13} /> Copy caption</button>
          {photo && <a className="btn-ghost btn-sm" href={assetUrl(photo.url)} download={`cinex360-${post.id.slice(0, 8)}.jpg`}><Download size={13} /> Photo</a>}
          <button className="btn-gold btn-sm" onClick={() => call(async () => { if (dirty) await save(); await api.post(`/content/${post.id}/mark-posted`); notify("Marked as posted"); })} data-testid="post-mark-posted"><Instagram size={13} /> I've posted it</button>
        </>}
      </div>
    </div>
  );
};

// --- Photos ---------------------------------------------------------------------------------------

const Photos = () => {
  const d = useDemo();
  const [lib, setLib] = useState(null);
  const [balance, setBalance] = useState(null);
  const [busy, setBusy] = useState(null);
  const [gen, setGen] = useState({ description: "", style: "photo", aspect: "square" });
  const [err, setErr] = useState("");
  const load = useCallback(() => {
    api.get("/media").then((r) => setLib(r.data)).catch(() => setLib(false));
    api.get("/credits").then((r) => setBalance(r.data.balance)).catch(() => {});
  }, []);
  useEffect(load, [load]);

  const run = async (key, fn, ok) => {
    setBusy(key); setErr("");
    try { await fn(); d.notify(ok); load(); } catch (ex) { setErr(apiError(ex)); }
    setBusy(null);
  };
  const upload = (e) => {
    const files = [...e.target.files];
    e.target.value = "";
    run("upload", async () => {
      for (const f of files) { const fd = new FormData(); fd.append("file", f); fd.append("title", f.name.replace(/\.[^.]+$/, "")); await api.post("/media", fd); }
    }, files.length > 1 ? `${files.length} photos added` : "Photo added");
  };

  if (lib === null) return <Empty text="Loading…" />;
  if (lib === false) return <Empty text="Couldn't load photos." />;
  return (
    <>
      <div className="flex items-center gap-3 flex-wrap">
        <label className="btn-gold btn-md cursor-pointer"><Upload size={15} /> {busy === "upload" ? "Uploading…" : "Upload photos"}
          <input type="file" accept="image/*" multiple className="hidden" onChange={upload} data-testid="photo-upload" /></label>
        <span className="text-sm muted" data-testid="credit-balance">{balance != null && `${balance} credits`}</span>
      </div>
      {err && <p className="text-sm text-[var(--err)]" role="alert" data-testid="photo-error">{err}</p>}

      <Panel title="Create an image with AI" sub={`Describe the picture you want: ${lib.prices.generate} credits. Images made by AI are labelled, and must not be passed off as a photo of a real dish.`}>
        <div className="grid sm:grid-cols-4 gap-3 text-sm">
          <label className="block sm:col-span-4"><span className="text-xs muted">Describe it</span>
            <textarea className="input mt-1 h-20 py-2" placeholder="e.g. A festive Deepavali table with colourful Indian sweets and diya lamps" value={gen.description} onChange={(e) => setGen({ ...gen, description: e.target.value })} data-testid="gen-description" /></label>
          <label className="block"><span className="text-xs muted">Style</span>
            <select className="input mt-1" value={gen.style} onChange={(e) => setGen({ ...gen, style: e.target.value })}>
              <option value="photo">Realistic photo</option><option value="flatlay">Top-down flat lay</option><option value="festive">Festive</option><option value="poster">Promo background</option></select></label>
          <label className="block"><span className="text-xs muted">Shape</span>
            <select className="input mt-1" value={gen.aspect} onChange={(e) => setGen({ ...gen, aspect: e.target.value })}>
              <option value="square">Square</option><option value="portrait">Portrait</option><option value="landscape">Landscape</option></select></label>
        </div>
        {!lib.ai_images && <p className="text-xs text-[var(--warn)] mt-3">AI images aren't switched on yet (the server needs an image service key). Upload and Quick fix work now.</p>}
        <button className="btn-gold btn-md mt-4" disabled={!lib.ai_images || gen.description.length < 5 || busy === "gen"} data-testid="gen-submit"
                onClick={() => run("gen", () => api.post("/media/generate", gen), "Image created")}><Wand2 size={15} /> {busy === "gen" ? "Creating…" : `Create (${lib.prices.generate} credits)`}</button>
      </Panel>

      <Panel title="Your photos">
        {lib.items.length === 0 ? <Empty text="No photos yet. Upload photos of your food and space from your phone." /> : (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3" data-testid="photo-grid">
            {lib.items.map((ph) => (
              <div key={ph.id} className="card-2 overflow-hidden flex flex-col" data-testid="photo-card">
                <div className="relative"><img src={assetUrl(ph.url)} alt={ph.title || ""} className="w-full aspect-square object-cover" />
                  <span className="absolute top-2 left-2"><Pill tone={ph.ai_generated ? "gold" : "muted"}>{KIND_LABEL[ph.kind]}</Pill></span></div>
                <div className="p-2 space-y-1.5">
                  <p className="text-xs truncate">{ph.title || "Untitled"}</p>
                  <div className="flex gap-1 flex-wrap">
                    <button className="btn-ghost btn-sm !px-2" disabled={!!busy} title="Free: brighter, sharper, cropped square for Instagram"
                            onClick={() => run(ph.id, () => api.post(`/media/${ph.id}/quick-fix`, { aspect: "square" }), "Quick fix done")} data-testid="photo-quick-fix"><ImagePlus size={13} /> Fix</button>
                    {lib.ai_images && ph.kind !== "generated" && <button className="btn-ghost btn-sm !px-2" disabled={!!busy} title={`AI enhance: better light and colour, same food (${lib.prices.enhance} credit)`}
                            onClick={() => run(ph.id, () => api.post(`/media/${ph.id}/enhance`, { aspect: "square" }), "Enhanced")}><Sparkles size={13} /> AI</button>}
                    <button className="btn-ghost btn-sm !px-2 ml-auto" disabled={!!busy} aria-label="Delete" onClick={() => run(ph.id, () => api.delete(`/media/${ph.id}`), "Deleted")}><Trash2 size={13} /></button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </>
  );
};

export default ContentLive;
