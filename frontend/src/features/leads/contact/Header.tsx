'use client';
import Link from 'next/link';
import { useState } from 'react';
import { fmtIST, Pill } from '@/shared/ui/ui';
import { type Lead } from '../api';
import { SOURCE } from './source';

// The phone is hidden until asked for (the screen may be seen by others); the last 4 digits help recognise it
const maskPhone = (phone: string) => `${'*'.repeat(8)}${phone.replace(/\D/g, '').slice(-4)}`;

/** The Info tab's phone: masked like the header's until clicked (it showed the full number at once). */
export function InfoPhone({ phone }: { phone: string }) {
  const [show, setShow] = useState(false);
  if (!phone) return null;
  return show ? <a href={`tel:${phone.replace(/\s/g, '')}`} className="hover:underline">{phone}</a>
    : <button type="button" onClick={() => setShow(true)} title="Show the number" aria-label={`Show the phone number ending ${phone.replace(/\D/g, '').slice(-4)}`} className="hover:underline">{maskPhone(phone)}</button>;
}

export default function Header({ lead, enquiries }: { lead: Lead; enquiries: Lead[] }) {
  const [showPhone, setShowPhone] = useState(false);
  const masked = lead.phone ? maskPhone(lead.phone) : '';
  return (
    <div className="card flex flex-wrap items-start gap-4 p-4">
      <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-orange-50 text-xl font-bold text-orange-600">
        {lead.display_name.charAt(0).toUpperCase()}
      </span>
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-semibold">{lead.display_name}</h1>
          <Pill value={lead.status} />
          {lead.company && lead.company !== lead.display_name && <span className="text-sm text-slate-500">· {lead.company}</span>}
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          {lead.email && <a href={`mailto:${lead.email}`} className="max-w-full rounded-full bg-slate-100 px-3 py-1 [overflow-wrap:anywhere] hover:bg-slate-200">{lead.email}</a>}
          {lead.phone && (
            showPhone ? <a href={`tel:${lead.phone.replace(/\s/g, '')}`} className="rounded-full bg-slate-100 px-3 py-1 hover:bg-slate-200">{lead.phone}</a>
              : <button type="button" onClick={() => setShowPhone(true)} title="Show the number" className="rounded-full bg-slate-100 px-3 py-1 hover:bg-slate-200">{masked}</button>
          )}
        </div>
        {enquiries.length > 1 && (
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="text-slate-500">{enquiries.length} enquiries:</span>
            {enquiries.map((e) => (
              <Link key={e.id} href={`/employee/contacts/${e.id}`} aria-current={e.id === lead.id ? 'page' : undefined}
                className={`rounded-full px-2.5 py-0.5 ring-1 ${e.id === lead.id ? 'bg-orange-50 font-semibold text-orange-700 ring-orange-200' : 'text-slate-600 ring-slate-200 hover:bg-slate-50'}`}>
                {e.product_name || e.category_name || SOURCE[e.source] || e.source} · {fmtIST(e.created_at)}
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
