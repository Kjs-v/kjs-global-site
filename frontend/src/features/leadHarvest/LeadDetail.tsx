'use client';
// The lead page (design board "Lead page: pipeline, tabs, engagement"): who the buyer is and how to reach them at the
// top, the sales pipeline under it, then tabs; on the right its products, quick actions and what has been done so far.
// Everything shown comes from the lead platform; buttons that change something need harvest.work (access().work).
import { useEffect, useState } from "react";
import { access, givable, nameOf } from "./access";
import { api, safeHref } from "./api";
import { pickedFollowUp } from "./followUp";
import { Ico, RemoveCard, STAGE_DOT, TABS, TALK, TYPE_WORDS, since, strength, waLink } from "./leadParts";
import type { IconKey, Tab } from "./leadParts";
import { LINKEDIN_ROLES, linkedInCompanyUrl, linkedInPeopleUrl } from "./linkedin";
import { PORTAL_DONE, PORTAL_WORDS, PortalTag } from "./portal";
import type { Activity, CompanyDetail, Contact, Status, Task } from "./types";
import { STATUSES } from "./types";
import { LISTS, LIST_MEANING, homeOf, listOf } from "./views";
import { BadgePill, DepartmentTag, ErrorBox, ReasonChip, bestFirst, errMsg, fmtDate, parseServerDate, toLocalInput, STATUS_LABEL } from "./ui";

export function LeadDetail({ id, backTo, onBack, onChanged }: { id: number; backTo: string; onBack: () => void; onChanged: () => void }) {
  const [lead, setLead] = useState<CompanyDetail | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("info");
  const [note, setNote] = useState("");
  const [talk, setTalk] = useState({ type: "call", body: "" });
  const [sending, setSending] = useState(false);
  const [portalMsg, setPortalMsg] = useState<string | null>(null);
  const work = access().work;
  const [now, setNow] = useState(0); // when the lead was loaded: "in the list for", "due now" (no clock reads while drawing)

  useEffect(() => {
    let current = true;
    setLead(null);
    setError(null);
    setPortalMsg(null);
    api.lead(id).then((l) => { if (current) { setLead(l); setNow(Date.now()); } }).catch((e) => current && setError(errMsg(e)));
    api.tasks().then((t) => current && setTasks(t)).catch(() => { /* only for "Found by task" names */ });
    return () => { current = false; };
  }, [id]);

  /** Runs an action; returns true if it worked (the error is shown otherwise). `leave`: go back to the list after. */
  async function act(fn: () => Promise<CompanyDetail | unknown>, leave = false): Promise<boolean> {
    try {
      setError(null);
      const r = await fn();
      onChanged();
      if (leave) onBack();
      else if (r && typeof r === "object" && "id" in r) setLead(r as CompanyDetail);
      return true;
    } catch (e) {
      setError(errMsg(e));
      return false;
    }
  }

  async function send(l: CompanyDetail) {
    setSending(true);
    try {
      const r = await api.sendToPortal([l.id]);
      setPortalMsg(r.on ? null : "The portal link is not set up yet: this lead goes once it is.");
      const mine = r.results[String(l.id)];
      if (mine?.status === "not_sent") setPortalMsg(`Can't be sent: ${mine.reason}`);
      setLead({ ...(await api.lead(l.id)) });
      onChanged();
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setSending(false);
    }
  }

  const back = <button type="button" className="ld-back" onClick={onBack}>← {backTo}</button>;
  if (!lead) return <div className="ld-stack">{back}<ErrorBox error={error} />{!error && <p className="ld-muted">Loading…</p>}</div>;

  const contacts = bestFirst(lead.contacts);
  const live = contacts.filter((c) => !c.dead_reason);
  const email = live.find((c) => c.email && c.email_badge !== "dead");
  const phone = live.find((c) => c.phone_e164 && c.phone_badge !== "dead");
  const wa = live.find((c) => c.whatsapp && c.phone_e164 && c.phone_badge !== "dead");
  const site = safeHref(lead.website);
  const place = [lead.city, lead.country].filter(Boolean).join(", ");
  const count = (type: string) => lead.activities.filter((a) => a.type === type).length;
  const talks = lead.activities.filter((a) => TALK.includes(a.type));
  const notes = lead.activities.filter((a) => a.type === "note");
  const lastTalk = talks[0] ? [...talks].sort((a, b) => b.created_at.localeCompare(a.created_at))[0] : null;
  const firstSeen = [...lead.evidence].sort((a, b) => a.found_at.localeCompare(b.found_at))[0];
  const taskName = (tid: number | null | undefined) => (tid ? tasks.find((t) => t.id === tid)?.name ?? `task #${tid}` : "—");
  const canSend = work && !PORTAL_DONE.includes(lead.portal?.status ?? "not_sent");
  const stages = STATUSES.filter((s) => s !== "opted_out" || lead.status === "opted_out");
  const setStage = (s: Status) => s !== lead.status && act(() => api.updateLead(lead.id, { status: s }));
  const timeline: Activity[] = [...lead.activities].sort((a, b) => b.created_at.localeCompare(a.created_at));

  const info: [string, string, IconKey][] = [
    ["Lead score", `${lead.score} of 100 · ${strength(lead.score)}`, "target"],
    ["Lead list", lead.in_review ? `Review queue (approved: ${LISTS[homeOf(lead)].label})` : LISTS[listOf(lead)].label, "layers"],
    ["Best email", email ? `${email.email}${email.email_badge ? ` · ${email.email_badge}` : ""}` : "—", "mail"],
    ["Products", lead.products.join(", ") || "—", "box"],
    ["Source", firstSeen ? `${firstSeen.source.replace(/_/g, " ")} · ${firstSeen.kind.replace(/_/g, " ")}` : "—", "globe"],
    ["Buyer type", lead.buyer_type?.replace(/_/g, " ") || "—", "building"],
    ["Given to", nameOf(lead.assigned_to) || "Nobody yet", "user"],
    ["Found by task", taskName(firstSeen?.task_id), "search"],
    ["Found at", fmtDate(lead.created_at), "cal"],
    ["Location", place || "—", "pin"],
    ["Unit", lead.units.map((u) => (u === "unit1" ? "Unit 1 (coffee, beverages)" : u === "unit2" ? "Unit 2 (biscuits, sweets)" : u)).join(", ") || "—", "box"],
    ["Next follow-up", lead.follow_up_at ? fmtDate(lead.follow_up_at) : "None set", "clock"],
    ["Last contacted", lastTalk ? `${fmtDate(lastTalk.created_at)} · ${TYPE_WORDS[lastTalk.type].toLowerCase()}` : "Not yet", "phone"],
    ["Sent to portal", lead.portal ? PORTAL_WORDS[lead.portal.status] : "Not yet", "send"],
    ["Sales feedback", lead.feedback === "good" ? "Good lead" : lead.feedback === "bad" ? "Bad lead" : "None yet", "flag"],
    ["Updated at", fmtDate(lead.updated_at), "cal"],
  ];
  const engage: [string, number, IconKey, string][] = [
    ["Calls", count("call"), "phone", "blue"], ["WhatsApp sent", count("whatsapp"), "chat", "green"],
    ["Emails sent", count("email"), "mail", "violet"], ["Notes", notes.length, "note", "gold"],
    ["Emails bounced", count("bounce"), "x", "red"], ["Wrong numbers", count("wrong_number"), "x", "red"],
  ];

  return (
    <div className="ld-stack">
      {back}
      <ErrorBox error={error} />
      <div className="ld-lead">
        <div className="ld-stack">
          <header className="ld-card ld-lead-head">
            <div className="ld-avatar" aria-hidden="true">{lead.name.trim().charAt(0).toUpperCase()}</div>
            <div className="ld-lead-who">
              <div className="ld-lead-title">
                <h1>{lead.name}</h1>
                <span className="ld-stage-pill"><span className="ld-dot" style={{ background: STAGE_DOT[lead.status] }} aria-hidden="true" />{STATUS_LABEL[lead.status]}</span>
                <span className={`ld-score-pill ld-score-${lead.score >= 70 ? "high" : lead.score >= 40 ? "mid" : "low"}`}>Score {lead.score}</span>
              </div>
              <div className="ld-lead-line">
                {email && <span>{email.email}</span>}
                {phone && <span>{phone.phone_e164}</span>}
                {site && <a href={site} target="_blank" rel="noopener noreferrer">{lead.domain || lead.website}</a>}
                {place && <span>{place}</span>}
              </div>
            </div>
            <div className="ld-lead-actions">
              {canSend && (
                <button type="button" className="ld-btn" disabled={sending || lead.in_review} onClick={() => send(lead)}
                  title={lead.in_review ? "Approve it in the Review queue first" : "Make it a buyer record in the portal's Leads"}>
                  <Ico d="send" />{sending ? "Sending…" : lead.portal?.status === "failed" ? "Send again" : "Send to portal"}
                </button>
              )}
              {wa && <a className="ld-btn" href={waLink(wa, lead.name)} target="_blank" rel="noopener noreferrer"><Ico d="chat" />WhatsApp</a>}
              {phone && <a className="ld-btn" href={`tel:${phone.phone_e164}`}><Ico d="phone" />Call</a>}
              {email && <a className="ld-btn" href={`mailto:${email.email}`}><Ico d="mail" />Email</a>}
            </div>
            <div className="ld-lead-list">
              <span className={`ld-list-pill ld-list-${listOf(lead)}`}>{LISTS[listOf(lead)].label}</span>
              <span>
                {LIST_MEANING[listOf(lead)].what}{" "}
                {lead.in_review
                  ? <>Why: {lead.possible_duplicate_of ? `it may be the same company as lead #${lead.possible_duplicate_of}` : lead.score_reasons.find((r) => r.startsWith("review"))?.replace(/^review:\s*/, "") || "its score is below the search task's minimum"}. Approved, it goes to <b>{LISTS[homeOf(lead)].label}</b>.</>
                  : LIST_MEANING[listOf(lead)].todo}
              </span>
            </div>
            {(lead.portal || portalMsg) && (
              <div className="ld-lead-portal">
                <span className="ld-cap">KJS portal</span> {lead.portal ? <PortalTag state={lead.portal} /> : null}
                {lead.portal?.reason && !PORTAL_DONE.includes(lead.portal.status) && <span className="ld-muted"> {lead.portal.reason}</span>}
                {portalMsg && <span className="ld-muted" role="status"> {portalMsg}</span>}
              </div>
            )}
          </header>

          {lead.in_review && (
            <div className="ld-callout">
              <strong>In review</strong>{lead.possible_duplicate_of ? `: possible duplicate of lead #${lead.possible_duplicate_of}.` : ": score below the task's threshold."}
              {!access().manage && <div className="ld-muted">A Lead finder manager approves or rejects it.</div>}
              {access().manage && <div className="ld-row">
                <button type="button" className="ld-btn ld-btn-gold" onClick={() => act(() => api.review(lead.id, true).then(() => api.lead(lead.id)))}>Approve</button>
                {lead.possible_duplicate_of && (
                  <button type="button" className="ld-btn" onClick={() => act(() => api.merge(lead.id, lead.possible_duplicate_of!), true)}>Merge into #{lead.possible_duplicate_of}</button>
                )}
                <button type="button" className="ld-btn" onClick={() => act(() => api.review(lead.id, false), true)}>Reject</button>
              </div>}
            </div>
          )}

          <section className="ld-card" aria-labelledby="ld-pipe-h">
            <div className="ld-card-top">
              <div><h2 id="ld-pipe-h">Sales pipeline</h2><p className="ld-muted">{work ? "Click a stage to move the lead. Every move is saved in the timeline." : "Where this lead is now."}</p></div>
              <div className="ld-pipe-when">
                <span>Found {fmtDate(lead.created_at)}</span>
                <span>In the list {since(lead.created_at, now)}</span>
              </div>
            </div>
            <div className="ld-stages" role="radiogroup" aria-label="Sales stage">
              {stages.map((s) => (
                <button key={s} type="button" role="radio" aria-checked={lead.status === s} disabled={!work || s === "opted_out"}
                  className={`ld-stage${lead.status === s ? " on" : ""}`} onClick={() => setStage(s)}>
                  <span className="ld-dot" style={{ background: STAGE_DOT[s] }} aria-hidden="true" />{STATUS_LABEL[s]}
                </button>
              ))}
            </div>
          </section>

          <section className="ld-card ld-tabs-card">
            <div className="ld-tabs" role="tablist" aria-label="Lead sections">
              {TABS.map(([t, label]) => (
                <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>{label}</button>
              ))}
            </div>

            {tab === "info" && (
              <div className="ld-info">
                {info.map(([label, value, icon]) => (
                  <div key={label} className="ld-info-item">
                    <span className="ld-ib"><Ico d={icon} /></span>
                    <div><div className="ld-cap">{label}</div><div className="ld-info-value">{value}</div></div>
                  </div>
                ))}
                {lead.description && <p className="ld-info-desc">{lead.description}</p>}
              </div>
            )}

            {tab === "contacts" && (
              <div className="ld-tab-body">
                {contacts.length === 0 && <p className="ld-muted">No email or phone found yet. The agent will search again in 30 days.</p>}
                {contacts.map((c) => (
                  <div key={c.id} className={`ld-contact${c.dead_reason ? " ld-dead" : ""}`}>
                    <div>
                      {(c.name || c.role || c.department) && (
                        <div><strong>{c.name || "Office"}</strong>{c.role ? <span className="ld-muted"> · {c.role}</span> : null} <DepartmentTag department={c.department} /></div>
                      )}
                      {c.email && <div><a href={`mailto:${c.email}`}>{c.email}</a> <BadgePill badge={c.email_badge} /></div>}
                      {c.phone_e164 && (
                        <div>
                          <a href={`tel:${c.phone_e164}`}>{c.phone_e164}</a>{c.phone_type ? ` · ${c.phone_type}` : ""} <BadgePill badge={c.phone_badge} />
                          {c.whatsapp && c.phone_badge !== "dead" && <> · <a href={waLink(c, lead.name)} target="_blank" rel="noopener noreferrer">WhatsApp</a></>}
                        </div>
                      )}
                      {!c.email && !c.phone_e164 && <div className="ld-muted">No email or phone of their own: ask for them by name.</div>}
                      {c.dead_reason && <div className="ld-muted">Marked dead: {c.dead_reason}</div>}
                    </div>
                    {!c.dead_reason && work && (
                      <div className="ld-row">
                        {c.email && c.email_badge !== "dead" && <button type="button" className="ld-btn ld-btn-sm" onClick={() => act(() => api.addActivity(lead.id, { type: "bounce", contact_id: c.id }))}>Email bounced</button>}
                        {c.phone_e164 && c.phone_badge !== "dead" && <button type="button" className="ld-btn ld-btn-sm" onClick={() => act(() => api.addActivity(lead.id, { type: "wrong_number", contact_id: c.id }))}>Wrong number</button>}
                      </div>
                    )}
                  </div>
                ))}
                {(safeHref(lead.contact_form_url) || Object.keys(lead.social_links).length > 0) && (
                  <div className="ld-row">
                    {safeHref(lead.contact_form_url) && <a href={safeHref(lead.contact_form_url)} target="_blank" rel="noopener noreferrer">Contact form</a>}
                    {Object.entries(lead.social_links).map(([k, v]) => safeHref(v) && <a key={k} href={safeHref(v)} target="_blank" rel="noopener noreferrer">{k}</a>)}
                  </div>
                )}
                <div>
                  <div className="ld-cap">Find people on LinkedIn (opens in your own browser, signed in as you; the agent never reads LinkedIn)</div>
                  <div className="ld-row">
                    {LINKEDIN_ROLES.map((r) => <a key={r.label} className="ld-chip-link" href={linkedInPeopleUrl(lead.name, r)} target="_blank" rel="noopener noreferrer">{r.label}</a>)}
                    <a className="ld-chip-link" href={safeHref(lead.social_links.linkedin) || linkedInCompanyUrl(lead.name, lead.country)} target="_blank" rel="noopener noreferrer">Company page</a>
                  </div>
                </div>
              </div>
            )}

            {tab === "why" && (
              <div className="ld-tab-body">
                <div><div className="ld-cap">Why score {lead.score}</div><ul className="ld-reasons">{lead.score_reasons.map((r) => <ReasonChip key={r} reason={r} />)}</ul></div>
                <div>
                  <div className="ld-cap">Found on</div>
                  <ul className="ld-list">
                    {lead.evidence.map((e) => (
                      <li key={e.id}>
                        <span className="ld-muted">{fmtDate(e.found_at)} · {e.source.replace(/_/g, " ")} · {e.kind.replace(/_/g, " ")}{e.task_id ? ` · ${taskName(e.task_id)}` : ""}</span>
                        {e.requirement && <div><strong>Requirement:</strong> {e.requirement}</div>}
                        {e.snippet && <div>{e.snippet}</div>}
                        {safeHref(e.url) && <div><a href={safeHref(e.url)} target="_blank" rel="noopener noreferrer">{e.url}</a></div>}
                      </li>
                    ))}
                  </ul>
                </div>
                <p className="ld-muted">Text from other websites. Check before you rely on it.</p>
              </div>
            )}

            {tab === "notes" && (
              <div className="ld-tab-body">
                {work && (
                  <form className="ld-row" onSubmit={(e) => { e.preventDefault(); if (note.trim()) act(() => api.addActivity(lead.id, { type: "note", body: note.trim() })).then((ok) => ok && setNote("")); }}>
                    <label className="ld-sr" htmlFor="ld-note">Add a note</label>
                    <input id="ld-note" className="ld-grow" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add a note (call outcome, sample sent…)" />
                    <button type="submit" className="ld-btn ld-btn-gold">Add</button>
                  </form>
                )}
                {notes.length === 0 && <p className="ld-muted">No notes yet.</p>}
                {notes.map((a) => <div key={a.id} className="ld-note"><div className="ld-muted">{fmtDate(a.created_at)} · {nameOf(a.user_id)}</div>{a.body}</div>)}
              </div>
            )}

            {tab === "calls" && (
              <div className="ld-tab-body">
                {work && (
                  <form className="ld-row" onSubmit={(e) => { e.preventDefault(); act(() => api.addActivity(lead.id, { type: talk.type, body: talk.body.trim() || undefined })).then((ok) => ok && setTalk({ ...talk, body: "" })); }}>
                    <label className="ld-sr" htmlFor="ld-talk-type">How</label>
                    <select id="ld-talk-type" value={talk.type} onChange={(e) => setTalk({ ...talk, type: e.target.value })}>
                      <option value="call">Call</option><option value="whatsapp">WhatsApp</option><option value="email">Email</option>
                    </select>
                    <label className="ld-sr" htmlFor="ld-talk-body">What happened</label>
                    <input id="ld-talk-body" className="ld-grow" value={talk.body} onChange={(e) => setTalk({ ...talk, body: e.target.value })} placeholder="What happened (answered, wants a price list…)" />
                    <button type="submit" className="ld-btn ld-btn-gold">Log it</button>
                  </form>
                )}
                {talks.length === 0 ? <p className="ld-muted">No calls, WhatsApp or emails logged yet.</p> : (
                  <div className="ld-table-wrap ld-boxed">
                    <table className="ld-table">
                      <thead><tr><th scope="col">When</th><th scope="col">By</th><th scope="col">How</th><th scope="col">Note</th></tr></thead>
                      <tbody>{talks.map((a) => (
                        <tr key={a.id}><td className="ld-nowrap">{fmtDate(a.created_at)}</td><td>{nameOf(a.user_id)}</td><td>{TYPE_WORDS[a.type]}</td><td>{a.body}</td></tr>
                      ))}</tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {tab === "follow" && (
              <div className="ld-tab-body">
                <label className="ld-field">Next follow-up
                  <input type="datetime-local" disabled={!work} key={lead.follow_up_at || "none"} defaultValue={toLocalInput(lead.follow_up_at)}
                    onBlur={(e) => {
                      const saved = toLocalInput(lead.follow_up_at), at = pickedFollowUp(e.target.value);
                      if (!at) e.target.value = saved; // half typed or emptied: only "Clear it" removes a follow-up
                      else if (e.target.value !== saved) act(() => api.updateLead(lead.id, { follow_up_at: at }));
                    }} />
                </label>
                {lead.follow_up_at && (
                  <p className={parseServerDate(lead.follow_up_at).getTime() <= now ? "ld-due" : "ld-muted"}>
                    {parseServerDate(lead.follow_up_at).getTime() <= now ? "Due now: " : "Set for "}{fmtDate(lead.follow_up_at)}
                    {work && <> · <button type="button" className="ld-link" onClick={() => act(() => api.updateLead(lead.id, { follow_up_at: null }))}>Clear it</button></>}
                  </p>
                )}
                {lead.nurture_until && <p className="ld-muted">Nurture until {lead.nurture_until}: the agent keeps it quiet till then.</p>}
                <p className="ld-muted">Leads with a follow-up that is due show “Follow-up due” in the lists; tick “Follow-up is due” there to see them all.</p>
              </div>
            )}

            {tab === "timeline" && (
              <div className="ld-tab-body">
                <ol className="ld-timeline">
                  {timeline.map((a) => (
                    <li key={a.id}><div className="ld-muted">{fmtDate(a.created_at)} · {nameOf(a.user_id) || "Lead agent"}</div>{TYPE_WORDS[a.type] ?? a.type}{a.body ? `: ${a.body}` : ""}</li>
                  ))}
                  <li><div className="ld-muted">{fmtDate(lead.created_at)} · Lead agent</div>Found{firstSeen ? ` on ${firstSeen.source.replace(/_/g, " ")}` : ""}{firstSeen?.task_id ? `, task “${taskName(firstSeen.task_id)}”` : ""}</li>
                </ol>
              </div>
            )}
          </section>
        </div>

        <aside className="ld-stack">
          <section className="ld-card">
            <h2 className="ld-cap">Products of interest <span className="ld-count">{lead.products.length}</span></h2>
            {lead.products.length === 0 && <p className="ld-muted">None found yet.</p>}
            <ul className="ld-plain">{lead.products.map((p) => <li key={p}>{p}{lead.units.length ? <span className="ld-muted"> · {lead.units.map((u) => u.replace("unit", "Unit ")).join(", ")}</span> : null}</li>)}</ul>
          </section>

          <section className="ld-card">
            <h2 className="ld-cap">Quick actions</h2>
            <div className="ld-quick">
              <button type="button" className="ld-btn" onClick={() => setTab("notes")}>Add note</button>
              <button type="button" className="ld-btn" onClick={() => setTab("follow")}>Set follow-up</button>
              <label className="ld-field">Give to…
                <select value={lead.assigned_to || ""} disabled={!work} onChange={(e) => act(() => api.updateLead(lead.id, { assigned_to: e.target.value || null }))}>
                  <option value="">Nobody yet</option>
                  {givable(lead.assigned_to).map(([pid, name]) => <option key={pid} value={pid}>{name}</option>)}
                </select>
              </label>
              {work && (
                <div className="ld-row" role="group" aria-label="Good or bad lead">
                  <button type="button" aria-pressed={lead.feedback === "good"} className={`ld-btn${lead.feedback === "good" ? " ld-btn-dark" : ""}`} onClick={() => act(() => api.addActivity(lead.id, { type: "feedback", feedback: "good" }))}>Good lead</button>
                  <button type="button" aria-pressed={lead.feedback === "bad"} className={`ld-btn${lead.feedback === "bad" ? " ld-btn-dark" : ""}`} onClick={() => act(() => api.addActivity(lead.id, { type: "feedback", feedback: "bad" }))}>Bad lead</button>
                </div>
              )}
            </div>
          </section>

          <section className="ld-card">
            <h2 className="ld-cap">Engagement summary</h2>
            <div className="ld-engage">
              {engage.map(([label, n, icon, tint]) => (
                <div key={label} className="ld-engage-item">
                  <span className={`ld-ib ld-tint-${tint}`}><Ico d={icon} /></span>
                  <div><div className="ld-cap">{label}</div><div className="ld-engage-n">{n}</div></div>
                </div>
              ))}
            </div>
          </section>

          {work && <RemoveCard id={lead.id} act={act} />}
        </aside>
      </div>
    </div>
  );
}
