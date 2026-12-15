'use client';
// The right panel: who is working on what, and the pop-up that covers its bottom for a few seconds.
import type { CSSProperties } from 'react';
import type { Popup, Status, Working } from './api';
import { Label, MUTED, pingClass, popClass, shrinkClass } from './parts';

const COLOURS: Record<Status, string> = { available: '#34D399', busy: '#FBBF24', break: '#A78BFA', offline: '#64748B' };

const POP: Record<Popup['kind'], { c: string; kind: string; icon: string }> = {
  pc_locked: { c: '#FDBA74', kind: 'PC LOCKED', icon: 'M7 11V7a5 5 0 0 1 10 0v4M5 11h14v10H5z' },
  p1: { c: '#F87171', kind: 'P1 TICKET', icon: 'M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z' },
  site_down: { c: '#F87171', kind: 'SITE DOWN', icon: 'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zM15 9l-6 6M9 9l6 6' },
  site_up: { c: '#6EE7B7', kind: 'BACK UP', icon: 'M20 6 9 17l-5-5' },
};

export function WorkingPanel({ working, popup, popupSeconds }: { working: Working | null; popup: Popup | null; popupSeconds: number }) {
  const people = working?.show ? working.people : [];
  return (
    <section
      aria-label="What each person is working on"
      style={{ position: 'relative', background: '#0F1729', border: '1px solid #1C2741', borderRadius: 22, padding: '26px 26px 20px', display: 'flex', flexDirection: 'column', gap: 14, overflow: 'hidden', minHeight: 0 }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <Label>Working on now</Label>
        <span style={{ fontSize: 17, color: MUTED }}>{people.length} people</span>
      </div>
      <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        {people.map((w) => {
          const c = COLOURS[w.status];
          const dim = w.status === 'offline' ? 0.5 : 1;
          return (
            <div key={w.id} style={{ display: 'flex', gap: 14, alignItems: 'center', padding: '11px 0', borderTop: '1px solid #172138', minHeight: 50 }}>
              <span style={{ position: 'relative', width: 46, height: 46, borderRadius: '50%', background: '#1E2A44', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 17, fontWeight: 600, flexShrink: 0, opacity: dim }}>
                {w.initials}
                <span className={w.status === 'available' ? pingClass : undefined} style={{ position: 'absolute', right: -1, bottom: -1, width: 14, height: 14, borderRadius: '50%', background: c, border: '2px solid #0F1729' }} />
              </span>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 5, minWidth: 0, flex: 1 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <span style={{ fontSize: 20, fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', opacity: dim }}>{w.name}</span>
                  <span style={{ flexShrink: 0, padding: '3px 10px', borderRadius: 999, fontSize: 15, fontWeight: 600, color: c, background: `${c}22` }}>{w.status_label}</span>
                </div>
                {w.ticket && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
                    <span style={{ fontSize: 17, color: '#93C5FD', flexShrink: 0 }}>{w.ticket.number}</span>
                    <span style={{ fontSize: 17, color: '#C9D3E3', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', flex: 1 }}>{w.ticket.title ?? ''}</span>
                    <span style={{ fontSize: 14, color: MUTED, border: '1px solid #24314F', borderRadius: 6, padding: '1px 7px', flexShrink: 0 }}>{w.ticket.status}</span>
                  </div>
                )}
              </div>
            </div>
          );
        })}
        {!people.length && <span style={{ fontSize: 20, color: MUTED, paddingTop: 12 }}>Nobody to show</span>}
      </div>
      {popup && <PopupCard key={popup.id} popup={popup} seconds={popupSeconds} />}
    </section>
  );
}

function PopupCard({ popup, seconds }: { popup: Popup; seconds: number }) {
  const p = POP[popup.kind];
  if (!p) return null; // a kind this page doesn't know: never break the TV
  const ms = { ['--pop-ms' as string]: `${seconds * 1000}ms` } as CSSProperties;
  return (
    <div
      role="alert"
      className={popClass}
      style={{ ...ms, position: 'absolute', left: 16, right: 16, bottom: 16, zIndex: 5, borderRadius: 18, background: '#1A1426', border: `1px solid ${p.c}66`, boxShadow: `0 18px 50px rgba(0,0,0,.6), 0 0 30px ${p.c}33`, padding: '18px 20px', display: 'flex', flexDirection: 'column', gap: 10 }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <span style={{ width: 42, height: 42, borderRadius: 12, background: `${p.c}22`, display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke={p.c} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d={p.icon} />
          </svg>
        </span>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 3, minWidth: 0, flex: 1 }}>
          <span style={{ fontSize: 14, fontWeight: 700, letterSpacing: '.08em', color: p.c }}>{p.kind}</span>
          <b style={{ fontSize: 21, lineHeight: 1.25 }}>{popup.title}</b>
        </div>
      </div>
      <span style={{ fontSize: 17, color: '#C9D3E3', lineHeight: 1.35 }}>{popup.text}</span>
      <div style={{ height: 4, borderRadius: 2, background: 'rgba(255,255,255,.08)', overflow: 'hidden' }}>
        <div className={shrinkClass} style={{ ...ms, height: '100%', width: '100%', background: p.c }} />
      </div>
    </div>
  );
}
