// Buyer records from the KJS lead platform (backlog R146): what /lead-agent/status sends.

export type AgentStatus = {
  days: number; // the window (config/lead_agent.ini status_days)
  added: number; // records the lead agent sent in those days
  waiting: number; // of all its records, how many no one has been given yet
  last_received_at: string | null;
};
