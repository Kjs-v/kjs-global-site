'use client';
// A mention gets attention (which ones: ./attention.ts). The portal frame runs useMentionAttention() once; the bell
// reads useMentionsWaiting() to shake and calls mentionsSeen() when opened; the frame blinks the tab title.
// The chime is made here (Web Audio, no sound file). Browsers let a page make sound only after a click or key
// press on it, so the sound is switched on at the first one; before that a mention is silent (the bell still shakes).
import { useEffect, useState, useSyncExternalStore } from 'react';
import { api, type Me } from '@/shared/lib/api';
import { accountEpoch } from '@/shared/lib/portal-session';
import { setHiddenCheck, useAnyUpdates } from '@/shared/lib/updates';
import { type Notice } from './api';
import { createAttention, rungFor } from './attention';

// ----- How many mentions wait (one per tab, shared by the bell and the frame) -----
let waiting = 0;
const listeners = new Set<() => void>();
const setWaiting = (n: number) => { if (n !== waiting) { waiting = n; listeners.forEach((fn) => fn()); } };
const subscribe = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn); }; };

export function useMentionsWaiting(): number {
  return useSyncExternalStore(subscribe, () => waiting, () => 0);
}

let attention: ReturnType<typeof createAttention> | null = null;
let attentionFor = '';

/** The bell was opened. */
export function mentionsSeen() {
  if (attention) setWaiting(attention.opened().waiting);
}

// ----- The chime -----
let audio: AudioContext | null = null;

function unlockSound() {
  try {
    audio ??= new AudioContext();
    if (audio.state === 'suspended') audio.resume().catch(() => undefined);
  } catch { /* no Web Audio: silent */ }
}

function chime() {
  const ctx = audio;
  if (!ctx || ctx.state !== 'running') return; // not allowed yet (no click on the page): silent, no error
  try {
    const t = ctx.currentTime;
    [880, 1320].forEach((hz, i) => { // two short soft notes
      const start = t + i * 0.15;
      const osc = ctx.createOscillator();
      const vol = ctx.createGain();
      osc.frequency.value = hz;
      vol.gain.setValueAtTime(0.0001, start);
      vol.gain.exponentialRampToValueAtTime(0.2, start + 0.02);
      vol.gain.exponentialRampToValueAtTime(0.0001, start + 0.4);
      osc.connect(vol).connect(ctx.destination);
      osc.start(start);
      osc.stop(start + 0.45);
    });
  } catch { /* silent */ }
}

/** One lock for every tab of this browser, so two tabs never both claim (and ring) the same mention. */
function inLock(fn: () => void) {
  const locks = typeof navigator !== 'undefined' ? navigator.locks : undefined;
  if (!locks) return fn();
  let ran = false;
  // If the lock itself fails (old browser, private mode), ring without it, but never run fn twice
  locks.request('kjs-mention-ring', async () => { ran = true; fn(); }).catch(() => { if (!ran) fn(); });
}

export function useTabHidden(): boolean {
  const [hidden, setHidden] = useState(false);
  useEffect(() => {
    const look = () => setHidden(document.visibilityState === 'hidden');
    look();
    document.addEventListener('visibilitychange', look);
    return () => document.removeEventListener('visibilitychange', look);
  }, []);
  return hidden;
}

export function useMentionAttention(me: Me) {
  const updates = useAnyUpdates(me.id); // hidden-tab checks too: a mention must reach you in another window
  const sound = (me.limits?.mention_sound ?? 1) === 1;
  const hiddenSeconds = me.limits?.hidden_check_seconds ?? 60;
  const key = `${me.id}:${accountEpoch()}`;

  useEffect(() => { setHiddenCheck(hiddenSeconds); }, [hiddenSeconds]);

  // Another account or another login: start clean
  useEffect(() => {
    if (attentionFor !== key) { attention = createAttention(rungFor(me.id)); attentionFor = key; setWaiting(0); }
  }, [key, me.id]);

  useEffect(() => {
    if (!sound) return;
    const on = () => unlockSound();
    window.addEventListener('pointerdown', on, { once: true });
    window.addEventListener('keydown', on, { once: true });
    return () => { window.removeEventListener('pointerdown', on); window.removeEventListener('keydown', on); };
  }, [sound]);

  // Unread notifications came or went: look at the list (also in a hidden tab, unlike the pop-ups)
  const changed = updates ? `${updates.notification_last ?? ''}|${updates.notifications}` : null;
  useEffect(() => {
    if (changed === null || attentionFor !== key || !attention) return;
    const a = attention;
    let gone = false;
    api<{ items: Notice[] }>('/employee/notifications?unread=1').then(
      (r) => inLock(() => {
        if (gone || a !== attention) return;
        const now = a.update(r.items, sound && audio?.state === 'running'); // only a tab that can play it claims it
        setWaiting(now.waiting);
        if (now.ring) chime();
      }),
      () => undefined, // the next change asks again
    );
    return () => { gone = true; };
  }, [changed, key, sound]);
}
