'use client';
// Lead finder: one page of the lead platform inside the portal (the design board "Lead agent in the portal: page
// designs"). The portal page picks it (/admin/lead-harvest/<view>); the tab inside it is ?tab=..., and a lead opens on
// the same page as ?lead=<id>, so the browser's Back button returns to the same list.
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Tabs } from "@/shared/ui/ui";
import { access } from "./access";
import { HOT_SCORE, useHotLeadAlerts } from "./alerts";
import { api } from "./api";
import { AgentStatus } from "./AgentStatus";
import { BlockList } from "./BlockList";
import { FairContacts } from "./FairContacts";
import { AgentPill, Head, type Agent } from "./head";
import { LeadDetail } from "./LeadDetail";
import { LeadTable } from "./LeadTable";
import { Reports } from "./Reports";
import { ReviewQueue } from "./ReviewQueue";
import { Tasks } from "./Tasks";
import { LISTS, LIST_MEANING, TASK_TABS, VIEWS, isTab, type ListTab, type TaskTab, type View } from "./views";
import "./leads.css";

const HELP_KEY = "kjs-leads-lists-guide-closed";

/** What the four lists mean (the yellow box). Open until closed once on this computer; "What do the lists mean?" opens it. */
function ListGuide({ on }: { on: ListTab }) {
  const [open, setOpen] = useState(() => { try { return localStorage.getItem(HELP_KEY) !== "1"; } catch { return true; } });
  const toggle = (v: boolean) => { setOpen(v); try { localStorage.setItem(HELP_KEY, v ? "0" : "1"); } catch { /* ignore */ } };
  if (!open) return <button type="button" className="ld-link" onClick={() => toggle(true)}>What do the four lists mean?</button>;
  return (
    <aside className="ld-help ld-guide" aria-label="What the four lists mean">
      <div className="ld-guide-top">
        <strong>Every lead is in exactly one of these four lists.</strong>
        <button type="button" className="ld-btn ld-btn-sm" onClick={() => toggle(false)}>Got it</button>
      </div>
      <div className="ld-guide-grid">
        {(Object.keys(LISTS) as ListTab[]).map((t) => (
          <div key={t} className={`ld-guide-item${t === on ? " on" : ""}`}>
            <div className="ld-name">{LISTS[t].label}</div>
            <p>{LIST_MEANING[t].what}</p>
            <p className="ld-muted"><b>How it gets here:</b> {LIST_MEANING[t].how}</p>
            <p className="ld-muted"><b>What to do:</b> {LIST_MEANING[t].todo}</p>
            <p className="ld-muted"><b>Next:</b> {LIST_MEANING[t].next}</p>
          </div>
        ))}
      </div>
      <p className="ld-muted">The agent checks in this order: not sure → Review queue; asking to buy → Active demand; has an email or phone → Prospects; no contact yet → Needs contact.</p>
    </aside>
  );
}

/** How many leads each Prospects tab holds, shown on the tab; checked again every minute. */
function useListCounts(refresh: number) {
  const [counts, setCounts] = useState<Partial<Record<ListTab, number>>>({});
  useEffect(() => {
    let current = true;
    const load = () => Promise.all((Object.keys(LISTS) as ListTab[]).map(async (t) => [t, (await api.leads({ ...LISTS[t].list, limit: 1 })).total] as const))
      .then((pairs) => current && setCounts(Object.fromEntries(pairs)))
      .catch(() => { /* counts are a nicety: keep the old ones */ });
    load();
    const t = setInterval(() => { if (!document.hidden) load(); }, 60_000);
    return () => { current = false; clearInterval(t); };
  }, [refresh]);
  return counts;
}

export function LeadsApp({ view }: { view: View }) {
  const router = useRouter();
  const path = usePathname();
  const params = useSearchParams();
  const openId = Number(params.get("lead")) || null;
  const raw = params.get("tab");
  const [refresh, setRefresh] = useState(0);
  const [agent, setAgent] = useState<Agent>(null);
  const bump = useCallback(() => setRefresh((x) => x + 1), []);
  /** Changes the address inside this page (tab, open lead): a new history step, so Back undoes it. */
  const go = useCallback((tab: string | null, lead?: number) => {
    const q = new URLSearchParams();
    if (tab) q.set("tab", tab);
    if (lead) q.set("lead", String(lead));
    router.push(q.size ? `${path}?${q}` : path);
  }, [router, path]);
  const openLead = useCallback((id: number) => go(raw, id), [go, raw]);
  const back = useCallback(() => go(raw), [go, raw]);
  const alerts = useHotLeadAlerts(openLead);
  const counts = useListCounts(refresh);

  useEffect(() => {
    const check = () => api.agentStatus().then(setAgent).catch(() => setAgent(null));
    check();
    const t = setInterval(check, 60_000);
    return () => clearInterval(t);
  }, []);

  const v = VIEWS[view];
  const alertButton = (
    <button type="button" className="ld-btn" onClick={alerts.toggle} disabled={alerts.state === "unsupported" || alerts.state === "blocked"}
      title={alerts.state === "blocked" ? "Pop-ups are blocked for this site. Allow notifications in the browser's site settings."
        : `Pop-up on this computer for buyer requests and leads scoring ${HOT_SCORE}+`}>
      {alerts.state === "on" ? "Alerts on" : alerts.state === "blocked" ? "Alerts blocked" : alerts.state === "unsupported" ? "No alerts here" : "Turn on alerts"}
    </button>
  );
  const top = <><AgentPill agent={agent} />{alertButton}</>;

  // Prospects: Active demand, Prospects, Needs contact, Review queue
  const list: ListTab = isTab(LISTS, raw) ? raw : "prospect";
  // Search tasks: Search tasks, Block list, Fair contacts (managers)
  const taskTabs = (Object.keys(TASK_TABS) as TaskTab[]).filter((t) => !TASK_TABS[t].manage || access().manage);
  const task: TaskTab = isTab(TASK_TABS, raw) && taskTabs.includes(raw) ? raw : "tasks";

  // Each tab draws its own screen with a new tab row in it, so the tab just picked gets the focus back: without this
  // the arrow keys would work once
  const app = useRef<HTMLDivElement>(null);
  const picked = useRef<string | null>(null);
  const pick = (t: ListTab | TaskTab) => { picked.current = t; go(t); };
  useEffect(() => {
    if (picked.current !== list && picked.current !== task) return;
    picked.current = null;
    app.current?.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]')?.focus({ preventScroll: true });
  }, [list, task]);

  if (openId) {
    const from = view === "prospects" ? LISTS[list].label : v.title;
    // key: each lead gets a fresh page, so a note typed for one is never saved on another (an alert can open the next)
    return <div className="ld-app"><LeadDetail key={openId} id={openId} backTo={from} onBack={back} onChanged={bump} /></div>;
  }

  const listBar = <Tabs label="Lead lists" items={(Object.keys(LISTS) as ListTab[]).map((t) => ({ key: t, label: LISTS[t].label, count: counts[t] }))} value={list} onChange={pick} />;
  const taskBar = taskTabs.length > 1 ? <Tabs label="Search task sections" items={taskTabs.map((t) => ({ key: t, label: TASK_TABS[t].label }))} value={task} onChange={pick} /> : null;

  return (
    <div className="ld-app" ref={app}>
      {view === "prospects" && list !== "review" && (
        <LeadTable key={list} base={LISTS[list].list} onOpen={openLead} refreshKey={refresh} title={v.title} hint={LISTS[list].sub} top={top} tabs={listBar}
          help={<ListGuide on={list} />} />
      )}
      {view === "prospects" && list === "review" && (
        <ReviewQueue onOpen={openLead} refreshKey={refresh} onChanged={bump} top={top} title={v.title} sub={LISTS.review.sub} tabs={<>{listBar}<ListGuide on="review" /></>} />
      )}
      {view === "tasks" && task === "tasks" && <Tasks top={top} title={v.title} sub={TASK_TABS.tasks.sub} tabs={taskBar} />}
      {view === "tasks" && task === "block" && <BlockList top={top} title={v.title} sub={TASK_TABS.block.sub} tabs={taskBar} />}
      {view === "tasks" && task === "fair" && (
        <section className="ld-stack"><Head title={v.title} sub={TASK_TABS.fair.sub}>{top}</Head>{taskBar}<FairContacts onImported={bump} /></section>
      )}
      {view === "reports" && <Reports top={top} />}
      {view === "agent" && <AgentStatus agent={agent} />}
    </div>
  );
}
