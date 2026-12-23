'use client';
// Agent (design board "Agent status"): is the program that finds leads running, and what can it use right now.
// Read-only: its keys and settings live in the agent's own .env file, never in the portal. Everything here is what the
// agent itself reported in its last heartbeat.
import { useEffect, useState } from "react";
import { api, type AgentReport } from "./api";
import { AgentPill, Head, type Agent } from "./head";
import { Empty, ErrorBox, errMsg, fmtDate } from "./ui";
import { VIEWS } from "./views";

function Tile({ on, title, text }: { on: boolean | undefined; title: string; text: string }) {
  const state = on === undefined ? "unknown" : on ? "on" : "off";
  return (
    <div className={`ld-card ld-tile ld-tile-${state}`}>
      <div className="ld-tile-title"><span aria-hidden="true" className="ld-dot" />{title}</div>
      <div className="ld-muted">{text}</div>
    </div>
  );
}

export function AgentStatus({ agent }: { agent: Agent }) {
  const [r, setR] = useState<AgentReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const load = () => api.agentStatus().then((x) => { setR(x); setError(null); }).catch((e) => setError(errMsg(e)));
    load();
    const t = setInterval(load, 60_000);
    return () => clearInterval(t);
  }, []);
  const i = r?.info ?? {};
  const f = i.fetch ?? {};
  const known = !!r?.last_heartbeat;

  return (
    <section className="ld-stack">
      <Head title={VIEWS.agent.title} sub={VIEWS.agent.sub}><AgentPill agent={r ?? agent} /></Head>
      <ErrorBox error={error} />
      {r && (
        <>
          <div className="ld-tiles">
            <Tile on={r.online} title={r.online ? "Online" : "Offline"} text={`${r.version ? `v${r.version} · ` : ""}${known ? `last seen ${fmtDate(r.last_heartbeat)}` : "never seen"}`} />
            <Tile on={known ? i.ai : undefined} title={i.ai ? "AI on" : "AI off"} text={i.ai ? "Free models, switches when one hits its limit" : "No AI key works now: the agent uses its own rules"} />
            <Tile on={known ? i.browser : undefined} title={i.browser ? "Browser ready" : "No browser"} text="For sites that need one to load" />
            <Tile on={known ? i.web_search : undefined} title={i.web_search ? "Web search on" : "Web search off"} text={i.web_search ? "Search service reachable" : "No search service set (AGENT_SEARXNG_URL)"} />
          </div>

          <section className="ld-card" aria-labelledby="ld-ai-h">
            <h2 id="ld-ai-h" className="ld-h2">AI models, in the order tried</h2>
            <p className="ld-muted">A model at its limit rests and the next one answers. When none can, the agent uses its own rules.</p>
            {i.ai_models?.length ? (
              <ol className="ld-models">{i.ai_models.map((m) => <li key={m}>{m.replace(":", " · ")}</li>)}</ol>
            ) : <p className="ld-muted">No model has a key yet. Add free keys (Gemini, Groq, Zhipu, Mistral, OpenRouter) to the agent&apos;s .env file.</p>}
          </section>

          <section className="ld-card" aria-labelledby="ld-read-h">
            <h2 id="ld-read-h" className="ld-h2">Pages and sending, since the agent started</h2>
            <div className="ld-stats">
              <div className="ld-stat"><span>{f.fetched ?? 0}</span>pages read</div>
              <div className="ld-stat"><span>{f.robots_blocked ?? 0}</span>skipped: the site&apos;s robots.txt says no</div>
              <div className="ld-stat"><span>{(f.blocked ?? 0) + (f.errors ?? 0)}</span>could not be read</div>
              <div className="ld-stat"><span>{i.outbox ?? 0}</span>leads waiting to be sent{i.outbox_refused ? ` (${i.outbox_refused} refused)` : ""}</div>
            </div>
            <p className="ld-muted">Pages read are kept for 30 days, so the same company is not opened twice. robots.txt is respected.</p>
          </section>

          <section className="ld-card" aria-labelledby="ld-err-h">
            <h2 id="ld-err-h" className="ld-h2">Latest failed runs</h2>
            {r.recent_errors.length === 0 ? <Empty>No failed runs.</Empty> : (
              <div className="ld-table-wrap ld-boxed">
                <table className="ld-table">
                  <thead><tr><th scope="col">When</th><th scope="col">Task</th><th scope="col">Source</th><th scope="col">Why</th></tr></thead>
                  <tbody>{r.recent_errors.map((e) => (
                    <tr key={e.id}><td className="ld-nowrap">{fmtDate(e.started_at)}</td><td>#{e.task_id ?? "—"}</td><td>{e.source.replace(/_/g, " ")}</td><td>{e.error}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </section>
  );
}
