import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../AuthContext";
import { rateLabel } from "../format";

function Frame({ kicker, title, children }) {
  return (
    <section className="stack">
      <div>
        <p className="product-kicker">{kicker}</p>
        <h2>{title}</h2>
      </div>
      {children}
    </section>
  );
}

export function CalendarScreen() {
  const { account } = useAuth();
  const festival = account?.resolved_market?.festival_set;
  return (
    <Frame kicker="Later sprint" title="Calendar">
      <div className="panel" data-testid="calendar-screen">
        <p className="quiet">
          The 30-day plan is not built yet. The festival list below is the one configured for this outlet, so a market change shows up here without a code change.
        </p>
        {festival ? (
          <>
            <h2 style={{ marginTop: "0.8rem" }}>{festival.label}</h2>
            <ul className="gap-list">
              {festival.events.map((event) => (
                <li key={`${event.date}-${event.name}`}>
                  <strong>
                    {event.date} · {event.name}
                  </strong>
                  {event.city ? <span className="quiet">{event.city}</span> : null}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="hint">No festival set is configured.</p>
        )}
      </div>
    </Frame>
  );
}

export function ContentScreen() {
  const { account } = useAuth();
  const market = account?.resolved_market;
  return (
    <Frame kicker="Later sprint" title="Content">
      <div className="panel" data-testid="content-screen">
        <p className="quiet">
          Captions are not generated and nothing can be published. An approved post will need an approval record before it can go to Instagram.
        </p>
        <p className="quiet" style={{ marginTop: "0.6rem" }}>
          Language: {market?.language || "not set"}. Tone: {market?.tone || "not set"}.
        </p>
      </div>
    </Frame>
  );
}

export function DinersScreen() {
  const [status, setStatus] = useState(null);
  useEffect(() => {
    api("/integrations/status").then(setStatus).catch(() => setStatus(null));
  }, []);
  return (
    <Frame kicker="Later sprint" title="Diners">
      <div className="panel" data-testid="diners-screen">
        <p className="quiet">
          QR capture, consent and the win-back flow are not built yet. No WhatsApp message is sent from this app.
        </p>
        <p className="hint" style={{ marginTop: "0.6rem" }}>
          WhatsApp connector: {status?.whatsapp?.mode || "…"}. {status?.whatsapp?.detail}
        </p>
      </div>
    </Frame>
  );
}

export function ReviewsScreen() {
  const [status, setStatus] = useState(null);
  useEffect(() => {
    api("/integrations/status").then(setStatus).catch(() => setStatus(null));
  }, []);
  return (
    <Frame kicker="Later sprint" title="Reviews">
      <div className="panel" data-testid="reviews-screen">
        <p className="quiet">
          Google reviews are not connected. Draft replies are not written, and nothing is posted to a listing.
        </p>
        <p className="hint" style={{ marginTop: "0.6rem" }}>
          Google Business Profile: {status?.google_business_profile?.mode || "…"}. {status?.google_business_profile?.detail}
        </p>
      </div>
    </Frame>
  );
}

export function ResultsScreen() {
  const { token } = useAuth();
  const [summary, setSummary] = useState(null);
  useEffect(() => {
    api("/outlet/bills/summary", { token }).then(setSummary).catch(() => setSummary(null));
  }, [token]);
  return (
    <Frame kicker="Later sprint" title="Results">
      <div className="panel" data-testid="results-screen">
        <p className="quiet">
          Before/after comparisons are not built yet. When they are, the wording will describe what changed. It will not say an action caused it.
        </p>
        {summary ? (
          <p className="quiet" style={{ marginTop: "0.6rem" }}>
            Bills on file: {summary.count}.
            {Object.entries(summary.totals_by_currency || []).map(([currency, total]) => (
              <span key={currency}> {total} {currency === "unset" ? "(currency not set)" : currency}.</span>
            ))}
          </p>
        ) : null}
      </div>
    </Frame>
  );
}

export function MarketSummary({ resolved }) {
  if (!resolved) return null;
  return (
    <div className="stack" data-testid="market-summary">
      <p className="quiet">
        {resolved.currency || "Currency not set"} · {resolved.timezone || "Time zone not set"} · {resolved.language || "Language not set"}
      </p>
      <p className="quiet">{resolved.tone || "Tone not set."}</p>
      <p className="quiet">Date order for CSV files: {resolved.date_order || "not set (only ISO dates will import)"}.</p>
      <p className="quiet">
        POS options: {resolved.pos_options.map((item) => `${item.label}${item.status === "stub" ? " (not connected)" : ""}`).join(", ") || "none"}
      </p>
      <p className="quiet">{rateLabel(resolved.marketing_rate)}</p>
    </div>
  );
}
