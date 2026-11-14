import { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, Check } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Empty, Panel } from "../ui";
import { api, apiError } from "@/lib/api";

// The 5-minute onboarding interview. Each step saves, so a half-finished interview isn't lost.

export const nice = (s) => s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
const DAY_LABEL = { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" };
const LANG = { en: "English", zh: "Chinese", ms: "Malay", ta: "Tamil" };
const VOICE_HELP = { warm: "Friendly, like talking to a regular", playful: "Fun, emojis, jokes", premium: "Polished and elegant",
  traditional: "Heritage, family recipes", straightforward: "Short and clear" };
export const STEPS = ["Your food", "Your dishes", "Your customers", "How you sound", "Your links"];

const Chips = ({ options, value, onChange, max, testId, label = nice }) => (
  <div className="flex flex-wrap gap-2" data-testid={testId}>
    {options.map((o) => {
      const on = value.includes(o);
      const toggle = () => onChange(on ? value.filter((x) => x !== o) : max && value.length >= max ? value : [...value, o]);
      return <button type="button" key={o} onClick={toggle} className={`rounded-full px-3 py-1.5 text-xs border ${on ? "bg-[var(--gold)] text-black border-[var(--gold)]" : "border-white/15 text-[var(--text-2)]"}`} data-testid={`${testId}-${o}`}>{label(o)}</button>;
    })}
  </div>
);

const OnboardingLive = () => {
  const d = useDemo();
  const [data, setData] = useState(null);
  const [p, setP] = useState(null);
  const [step, setStep] = useState(0);
  const [err, setErr] = useState("");
  useEffect(() => {
    api.get("/onboarding").then((r) => {
      setData(r.data);
      const pr = r.data.profile;
      setP({ cuisine_tags: [], concept: null, description: "", signature_dishes: [], price_band: null, avg_spend: "", audience: [], goals: [],
             quiet_times: [], brand_voice: null, languages: ["en"], instagram_handle: "", google_maps_url: "", ...pr,
             dishes_text: (pr.signature_dishes || []).join("\n") });
      setStep(Math.min(pr.step || 0, STEPS.length - 1));
    }).catch(() => setData(false));
  }, []);
  if (data === null || !p) return <Empty text={data === false ? "Couldn't load your profile." : "Loading…"} />;
  const o = data.options;
  const set = (k) => (v) => setP((x) => ({ ...x, [k]: v }));

  const body = (next) => ({
    cuisine_tags: p.cuisine_tags, concept: p.concept || null, description: p.description || null,
    signature_dishes: p.dishes_text.split(/\n|,/).map((x) => x.trim()).filter(Boolean).slice(0, 8), price_band: p.price_band || null,
    avg_spend: p.avg_spend === "" || p.avg_spend == null ? null : Number(p.avg_spend), audience: p.audience, goals: p.goals,
    quiet_times: p.quiet_times, brand_voice: p.brand_voice || null, languages: p.languages.length ? p.languages : ["en"],
    instagram_handle: p.instagram_handle || null, google_maps_url: p.google_maps_url || null, step: next,
  });
  const save = async (next) => {
    setErr("");
    try { await api.put("/onboarding", body(next)); return true; } catch (ex) { setErr(apiError(ex)); return false; }
  };
  const go = async (next) => { if (await save(next)) setStep(next); };
  const finish = async () => {
    if (!(await save(STEPS.length - 1))) return;
    try { await api.post("/onboarding/complete"); d.notify("Profile saved"); d.go("today"); } catch (ex) { setErr(apiError(ex)); }
  };
  const toggleQuiet = (day, period) => {
    const has = p.quiet_times.some((q) => q.day === day && q.period === period);
    set("quiet_times")(has ? p.quiet_times.filter((q) => !(q.day === day && q.period === period)) : [...p.quiet_times, { day, period }]);
  };

  return (
    <div className="space-y-6 max-w-3xl" data-testid="onboarding-live">
      <div>
        <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Tell us about {d.business}</h1>
        <p className="text-sm muted mt-1">About 5 minutes. It makes every suggestion and draft fit your restaurant.</p>
      </div>
      <div className="flex gap-2" data-testid="onboarding-steps">
        {STEPS.map((s, i) => <div key={s} className={`h-1.5 flex-1 rounded-full ${i <= step ? "bg-[var(--gold)]" : "bg-white/10"}`} title={s} />)}
      </div>
      <Panel title={`${step + 1}. ${STEPS[step]}`}>
        <div className="space-y-5 text-sm">
          {step === 0 && (<>
            <div><p className="text-xs muted mb-2">What kind of food? (up to 6)</p><Chips options={o.cuisines} value={p.cuisine_tags} onChange={set("cuisine_tags")} max={6} testId="ob-cuisine" /></div>
            <div><p className="text-xs muted mb-2">What kind of place?</p><Chips options={o.concepts} value={p.concept ? [p.concept] : []} onChange={(v) => set("concept")(v[v.length - 1] || null)} testId="ob-concept" /></div>
            <label className="block"><span className="text-xs muted">In one or two sentences, what makes you special?</span>
              <textarea className="input mt-1 h-20 py-2" maxLength={500} value={p.description || ""} onChange={(e) => set("description")(e.target.value)} data-testid="ob-description" /></label>
          </>)}
          {step === 1 && (<>
            <label className="block"><span className="text-xs muted">Your signature dishes (one per line, up to 8)</span>
              <textarea className="input mt-1 h-28 py-2" value={p.dishes_text} onChange={(e) => set("dishes_text")(e.target.value)} data-testid="ob-dishes" /></label>
            <div><p className="text-xs muted mb-2">Price range</p><Chips options={["$", "$$", "$$$", "$$$$"]} value={p.price_band ? [p.price_band] : []} onChange={(v) => set("price_band")(v[v.length - 1] || null)} label={(x) => x} testId="ob-price" /></div>
            <label className="block max-w-[220px]"><span className="text-xs muted">Average spend per person (S$)</span>
              <input className="input mt-1 num" type="number" min="0" value={p.avg_spend ?? ""} onChange={(e) => set("avg_spend")(e.target.value)} /></label>
          </>)}
          {step === 2 && (<>
            <div><p className="text-xs muted mb-2">Who are your customers?</p><Chips options={o.audiences} value={p.audience} onChange={set("audience")} testId="ob-audience" /></div>
            <div><p className="text-xs muted mb-2">Your top goals (up to 3)</p><Chips options={o.goals} value={p.goals} onChange={set("goals")} max={3} testId="ob-goals" /></div>
            <div>
              <p className="text-xs muted mb-2">When are you quiet? (tap the slots)</p>
              <div className="overflow-x-auto"><table className="text-xs" data-testid="ob-quiet"><thead><tr><th />{o.days.map((day) => <th key={day} className="px-1.5 font-medium muted">{DAY_LABEL[day]}</th>)}</tr></thead>
                <tbody>{o.periods.map((per) => (
                  <tr key={per}><td className="pr-2 muted whitespace-nowrap">{nice(per)}</td>
                    {o.days.map((day) => {
                      const on = p.quiet_times.some((q) => q.day === day && q.period === per);
                      return <td key={day} className="p-0.5"><button type="button" aria-label={`${day} ${per}`} onClick={() => toggleQuiet(day, per)} className={`w-8 h-7 rounded ${on ? "bg-[var(--gold)]" : "bg-white/[0.05] hover:bg-white/10"}`} data-testid={`ob-quiet-${day}-${per}`} /></td>;
                    })}</tr>))}</tbody></table></div>
            </div>
          </>)}
          {step === 3 && (<>
            <div className="grid sm:grid-cols-2 gap-2" data-testid="ob-voice">
              {o.voices.map((v) => (
                <button type="button" key={v} onClick={() => set("brand_voice")(v)} className={`card-2 p-3 text-left ${p.brand_voice === v ? "border-[var(--gold)]" : ""}`} data-testid={`ob-voice-${v}`}>
                  <p className="font-semibold text-sm">{nice(v)}</p><p className="text-xs muted mt-0.5">{VOICE_HELP[v]}</p>
                </button>
              ))}
            </div>
            <div><p className="text-xs muted mb-2">Languages for your posts</p><Chips options={Object.keys(LANG)} value={p.languages} onChange={set("languages")} label={(x) => LANG[x]} testId="ob-lang" /></div>
          </>)}
          {step === 4 && (<>
            <label className="block max-w-sm"><span className="text-xs muted">Instagram handle</span><input className="input mt-1" placeholder="@yourrestaurant" value={p.instagram_handle || ""} onChange={(e) => set("instagram_handle")(e.target.value)} data-testid="ob-instagram" /></label>
            <label className="block"><span className="text-xs muted">Google Maps link to your restaurant</span><input className="input mt-1" placeholder="https://maps.app.goo.gl/…" value={p.google_maps_url || ""} onChange={(e) => set("google_maps_url")(e.target.value)} /></label>
            <p className="text-xs muted">Connecting Instagram and Google (to post and reply for you) comes later, once Meta and Google approve Cinex360.</p>
          </>)}
          {err && <p className="text-[var(--err)]" role="alert">{err}</p>}
          <div className="flex gap-2 pt-2">
            {step > 0 && <button className="btn-ghost btn-md" onClick={() => go(step - 1)}><ArrowLeft size={15} /> Back</button>}
            {step < STEPS.length - 1
              ? <button className="btn-gold btn-md" onClick={() => go(step + 1)} data-testid="ob-next">Next <ArrowRight size={15} /></button>
              : <button className="btn-gold btn-md" onClick={finish} data-testid="ob-finish"><Check size={15} /> Finish</button>}
          </div>
        </div>
      </Panel>
    </div>
  );
};

export default OnboardingLive;
