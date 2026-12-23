'use client';
// The title row every Lead finder screen starts with, and the agent's online / offline pill (design board look).
import type { ReactNode } from "react";

export type Agent = { online: boolean; last_heartbeat: string | null; version: string | null } | null;

/** A screen's title row: name and first line on the left, the agent and the screen's own buttons on the right. */
export function Head({ title, sub, children }: { title: string; sub: string; children?: ReactNode }) {
  return (
    <div className="ld-page-head">
      <div>
        <h1>{title}</h1>
        <p>{sub}</p>
      </div>
      {children && <div className="ld-page-actions">{children}</div>}
    </div>
  );
}

/** "Agent online · v0.4.0", green or red, with the last time it was seen. */
export function AgentPill({ agent }: { agent: Agent }) {
  const seen = agent?.last_heartbeat ? `Last seen ${new Date(agent.last_heartbeat).toLocaleString()}` : "Never seen";
  return (
    <span className={`ld-agent ${agent?.online ? "on" : "off"}`}
      title={`The agent is the program that finds new leads. ${agent?.online ? "It is running." : "It is not running: no new leads come in until it is started again."} ${seen}`}>
      <span aria-hidden="true" className="ld-dot" />Agent {agent?.online ? "online" : "offline"}{agent?.version ? ` · v${agent.version}` : ""}
    </span>
  );
}
