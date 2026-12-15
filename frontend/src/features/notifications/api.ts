// Notifications: the notices the bell and the pop-ups show.

// quiet: a mention from a chat you muted (in the bell as always, but no chime and no shaking bell)
export type Notice = { id: number; kind: string; title: string; body: string; link: string; read: boolean; created_at: string; quiet?: boolean };
