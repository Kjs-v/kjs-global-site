'use client';
// Website: page text + SEO, the home page's numbers, partner logos, pop-up activity, partner applications. Changes show within a minute.
import { useEffect, useState } from 'react';
import { useMe } from '@/shared/lib/me';
import { PageTitle } from '@/shared/ui/ui';
import { api } from '@/shared/lib/api';
import HeroAdmin from '@/features/website-admin/HeroAdmin';
import { ActivityAdmin, PartnerLogosAdmin } from '@/features/website-admin/ShowcaseAdmin';
import Texts from '@/features/website-admin/TextsAdmin';
import Partners, { countNew, type Partner } from '@/features/website-admin/PartnersAdmin';

export default function WebsiteAdmin() {
  const me = useMe();
  const canEdit = me.permissions.includes('content.edit');
  const [tab, setTab] = useState<'texts' | 'hero' | 'logos' | 'activity' | 'partners'>(canEdit ? 'texts' : 'partners');
  const seesPartners = me.permissions.includes('leads.view_all');
  const tabs = [...(canEdit ? (['texts', 'hero', 'logos', 'activity'] as const) : []), ...(seesPartners ? (['partners'] as const) : [])];
  // How many partner applications wait for approve / reject: shown on the Partners tab.
  // Asked once here; the Partners list updates it each time it loads.
  const [newPartners, setNewPartners] = useState(0);
  useEffect(() => {
    if (!seesPartners) return;
    api<Partner[]>('/content/partners').then((r) => setNewPartners(countNew(r))).catch(() => undefined); // no number is fine
  }, [seesPartners]);
  return (
    <div className="space-y-6">
      <PageTitle title="SEO & Partners" sub="Changes show on the website within a minute." />
      <div className="flex gap-2 text-sm">
        {tabs.map((t) => (
          <button key={t} onClick={() => setTab(t)} className={`rounded-full px-3 py-1 capitalize ${tab === t ? 'bg-ink text-white' : 'bg-white ring-1 ring-slate-200'}`}>
            {t === 'texts' ? 'Text & SEO' : t === 'hero' ? 'Home numbers' : t === 'logos' ? 'Partner logos' : t === 'activity' ? 'Pop-up activity' : t}
            {t === 'partners' && newPartners > 0 && (
              <span className="ml-1.5 inline-block min-w-[20px] rounded-full bg-red-600 px-1.5 text-center text-[11px] font-bold leading-5 text-white">
                {newPartners > 99 ? '99+' : newPartners}
                <span className="sr-only"> new</span>
              </span>
            )}
          </button>
        ))}
      </div>
      {tab === 'texts' && <Texts />}
      {tab === 'hero' && <HeroAdmin />}
      {tab === 'logos' && <PartnerLogosAdmin />}
      {tab === 'activity' && <ActivityAdmin />}
      {tab === 'partners' && <Partners onCount={setNewPartners} />}
    </div>
  );
}
