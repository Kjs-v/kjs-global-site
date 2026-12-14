'use client';
// A colleague's profile, on the right of the chat (Teams-style): photo (or initials), status, work details, and
// "Message" to open a DM. Opened by clicking someone's icon or name; ✕, Escape or a click outside closes it.
// Exactly the fields GET /chat/people/{id} sends (chat_people.py); today's attendance is not shown on purpose.
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { api } from '@/shared/lib/api';
import { viewUrl } from '@/shared/lib/preview';
import LoadError from '@/shared/ui/LoadError';
import Loading from '@/shared/ui/Loading';
import type { ChatProfile } from './chat';
import { avatarColour, initials, PRESENCE_DOT, PRESENCE_LABEL, telHref, type Presence } from './people';

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="py-2">
      <dt className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{label}</dt>
      <dd className="mt-0.5 break-words text-sm text-slate-800">{children}</dd>
    </div>
  );
}

export default function ProfilePanel({ userId, meId, presence, onClose, onMessage, onPerson }: {
  userId: number; meId: number; presence?: Presence;
  onClose: () => void; onMessage: (userId: number) => void; onPerson: (userId: number) => void;
}) {
  const [p, setP] = useState<ChatProfile | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [tries, setTries] = useState(0);
  const box = useRef<HTMLElement>(null);
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; });

  useEffect(() => {
    let live = true;
    api<ChatProfile>(`/chat/people/${userId}`)
      .then((d) => { if (live) { setP(d); setErr(null); } })
      .catch((e) => live && setErr(e));
    return () => { live = false; };
  }, [userId, tries]);

  useEffect(() => {
    box.current?.focus();
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && close.current();
    // A click outside closes it; a click on another person opens theirs (that click comes after this one)
    const outside = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) close.current(); };
    window.addEventListener('keydown', esc);
    document.addEventListener('mousedown', outside);
    return () => { window.removeEventListener('keydown', esc); document.removeEventListener('mousedown', outside); };
  }, []);

  const shown = p?.id === userId ? p : null; // never the previous person's details while the next one loads
  return (
    <aside ref={box} tabIndex={-1} aria-label="Profile"
      className="absolute inset-0 z-30 flex flex-col bg-white outline-none md:inset-y-0 md:left-auto md:right-0 md:w-80 md:border-l md:shadow-xl">
      <div className="flex items-center justify-between border-b px-4 py-3">
        <h2 className="text-sm font-bold text-slate-900">Profile</h2>
        <button type="button" onClick={onClose} aria-label="Close profile" className="rounded-lg p-1.5 text-slate-500 hover:bg-stone-100">✕</button>
      </div>
      <div className="flex-1 overflow-y-auto px-4 py-5">
        {err !== null && !shown ? <LoadError error={err} onRetry={() => setTries((n) => n + 1)} />
          : !shown ? <Loading />
          : (
            <>
              <div className="flex flex-col items-center text-center">
                <span className="relative">
                  {shown.photo_file_id ? (
                    // eslint-disable-next-line @next/next/no-img-element -- our own API, signed-in only: not for next/image
                    <img src={viewUrl(shown.photo_file_id)} alt="" className="h-24 w-24 rounded-full object-cover" />
                  ) : (
                    <span aria-hidden className={`flex h-24 w-24 items-center justify-center rounded-full text-3xl font-bold text-white ${avatarColour(shown.id)}`}>{initials(shown.name)}</span>
                  )}
                  {presence && <span aria-hidden className={`absolute bottom-1 right-1 h-5 w-5 rounded-full ring-4 ring-white ${PRESENCE_DOT[presence]}`} />}
                </span>
                <p className="mt-3 text-lg font-bold text-slate-900">{shown.name}</p>
                {shown.job_title && <p className="text-sm text-slate-500">{shown.job_title}</p>}
                {presence && <p className="mt-1 text-xs font-semibold text-slate-500">{PRESENCE_LABEL[presence]}</p>}
                {shown.id !== meId && (
                  <button type="button" onClick={() => onMessage(shown.id)} className="btn-gold mt-4 px-6">Message</button>
                )}
              </div>
              <dl className="mt-6 divide-y border-t">
                {shown.department && <Row label="Department">{shown.department}</Row>}
                {shown.manager && (
                  <Row label="Reports to">
                    <button type="button" onClick={() => onPerson(shown.manager!.id)} className="font-medium text-amber-700 hover:underline">{shown.manager.name}</button>
                  </Row>
                )}
                <Row label="Email"><a href={`mailto:${shown.email}`} className="text-amber-700 hover:underline">{shown.email}</a></Row>
                {shown.phone && (
                  <Row label="Phone">
                    {telHref(shown.phone) ? <a href={telHref(shown.phone)!} className="text-amber-700 hover:underline">{shown.phone}</a> : shown.phone}
                  </Row>
                )}
                {shown.employee_code && <Row label="Employee code">{shown.employee_code}</Row>}
              </dl>
            </>
          )}
      </div>
    </aside>
  );
}
