import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../AuthContext";
import { greeting } from "../format";

const LABELS = {
  market: "Market",
  festival_set: "Festival set",
  menu: "Menu",
  average_bill: "Average bill",
  seating: "Seating",
  service_mix: "Dine-in vs delivery",
  peak_days: "Peak days",
  goal: "Goal",
  monthly_budget: "Monthly budget",
  pos_csv: "POS bills",
};

export default function Today() {
  const { token, account } = useAuth();
  const [evidence, setEvidence] = useState(null);
  const [error, setError] = useState("");
  const name = account?.user?.name?.split(" ")[0] || "there";
  const timeZone = account?.market?.timezone;

  useEffect(() => {
    let cancelled = false;
    api("/outlet/evidence", { token })
      .then((body) => {
        if (!cancelled) setEvidence(body);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  return (
    <section className="stack" data-testid="today-screen">
      <div>
        <h2>
          {greeting(timeZone)}, {name}
        </h2>
        <p className="quiet">
          {timeZone
            ? `This greeting uses ${timeZone}.`
            : "Time zone is not set, so this greeting uses the phone clock."}
        </p>
      </div>

      {!account?.onboarding_complete ? (
        <div className="panel">
          <h2>Finish setup</h2>
          <p className="quiet">The short interview takes a few minutes. You can skip anything. Nothing is posted from here.</p>
          <Link className="btn-gold btn-md" to="/app/onboarding" style={{ marginTop: "0.8rem" }} data-testid="finish-setup">
            Continue setup
          </Link>
        </div>
      ) : null}

      <div className="panel">
        <h2>Missing evidence</h2>
        <p className="quiet">
          The Growth Score itself is a later sprint. Skipped and unanswered inputs are listed now so they are not silently ignored. Each one lowers confidence.
        </p>
        {error ? <p className="error-note">{error}</p> : null}
        {evidence && evidence.gaps.length === 0 ? <p className="ok-note">Nothing is missing from setup.</p> : null}
        <ul className="gap-list">
          {(evidence?.gaps || []).map((gap) => (
            <li key={gap.field} data-testid={`gap-${gap.field}`}>
              <strong>
                {LABELS[gap.field] || gap.field} · {gap.status === "skipped" ? "Skipped" : "Not answered"}
              </strong>
              <span className="quiet">{gap.limits}</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="panel">
        <h2>Today’s 3 actions</h2>
        <p className="quiet">
          Not in this sprint. When they arrive, each one will wait for Approve, Edit or Skip. Nothing sends without an approval record.
        </p>
      </div>
    </section>
  );
}
