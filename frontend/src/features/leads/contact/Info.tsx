'use client';
import { Icon, type IconName } from '@/shared/ui/icons';
import { fmtIST } from '@/shared/ui/ui';
import { type Lead } from '../api';
import { InfoPhone } from './Header';
import { SOURCE } from './source';

function Field({ icon, label, children }: { icon: IconName; label: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 gap-3">{/* min-w-0: a long email wraps instead of widening the page (XB-25) */}
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-orange-50 text-orange-500"><Icon name={icon} className="h-4 w-4" /></span>
      <div className="min-w-0">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</p>
        <p className="text-sm text-slate-800 [overflow-wrap:anywhere]">{children || '—'}</p>
      </div>
    </div>
  );
}

export default function Info({ lead }: { lead: Lead }) {
  return (
    <div className="space-y-4">
      <div className="grid gap-4 rounded-lg border border-slate-100 p-4 sm:grid-cols-2 lg:grid-cols-3">
        <Field icon="check" label="Lead status">{lead.status === 'closed' ? `Closed${lead.outcome ? ` (${lead.outcome.replace(/_/g, ' ')})` : ''}` : 'Active'}</Field>
        <Field icon="mail" label="Email">{lead.email}</Field>
        <Field icon="phone" label="Phone">{lead.phone ? <InfoPhone phone={lead.phone} /> : null}</Field>
        <Field icon="box" label="Product">{lead.product_name}</Field>
        <Field icon="globe" label="Source">{SOURCE[lead.source] ?? lead.source}</Field>
        <Field icon="layers" label="Category">{lead.category_name}</Field>
        <Field icon="user" label="Owner">{lead.owner_name ?? 'Unassigned'}</Field>
        <Field icon="user" label="Created by">{lead.created_by_name ?? (lead.source === 'internal' ? '' : 'Website visitor')}</Field>
        <Field icon="clock" label="Created at">{fmtIST(lead.created_at)}</Field>
        <Field icon="clock" label="Updated at">{lead.updated_at ? fmtIST(lead.updated_at) : ''}</Field>
        <Field icon="home" label="Company">{lead.company}</Field>
        <Field icon="globe" label="Country">{lead.country}</Field>
        <Field icon="users" label="Buyer type">{lead.buyer_type}</Field>
        <Field icon="box" label="Quantity">{lead.quantity}</Field>
      </div>
      {lead.extra && Object.keys(lead.extra).length > 0 && (
        <div className="rounded-lg border border-slate-100 p-4 text-sm">
          <p className="mb-2 text-xs font-semibold uppercase text-slate-500">Extra Info</p>
          <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[max-content_1fr]">
            {Object.entries(lead.extra).map(([k, val]) => (
              <div key={k} className="contents"><dt className="text-slate-500">{k}</dt><dd className="break-words">{val}</dd></div>
            ))}
          </dl>
        </div>
      )}
      {lead.message && (
        <div className="rounded-lg bg-slate-50 p-3 text-sm">
          <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Message</p>
          <p className="whitespace-pre-wrap">{lead.message}</p>
        </div>
      )}
      {lead.chat_summary && (
        <div className="rounded-lg bg-slate-50 p-3 text-sm">
          <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Koko chat summary</p>
          <p className="whitespace-pre-wrap">{lead.chat_summary}</p>
        </div>
      )}
    </div>
  );
}
