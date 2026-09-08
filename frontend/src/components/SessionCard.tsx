import type { FacialSession } from "../types/session";
import { Link } from "react-router-dom";

export function SessionCard({ session }: { session: FacialSession }) {
  const shortId = session.id.split("-")[0].toUpperCase();
  return (
    <article className="session-card">
      <div>
        <span className="eyebrow">CASE SESSION</span>
        <h3>VS-{shortId}</h3>
      </div>
      <span className={`status status--${session.status}`}>{session.status === "refining" ? "initial generated" : session.status.replace("_", " ")}</span>
      <p>Created {new Date(session.created_at).toLocaleString()}</p>
      <Link className="text-button" to={`/sessions/${session.id}/${session.status === "refining" || session.status === "generating" ? "result" : session.status === "attributes_review" ? "attributes" : "voice"}`}>
        Continue session →
      </Link>
    </article>
  );
}
