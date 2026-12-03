'use client';
// Admin > Website builder (permission website.layout, module website_builder): the sections of each website page
// and the client packs. Partner logos stay on Admin > SEO & Partners (they need content.edit).
import Link from 'next/link';
import { useState } from 'react';
import { useMe } from '@/shared/lib/me';
import { canSee } from '@/shared/lib/modules';
import { PageTitle } from '@/shared/ui/ui';
import PagesAdmin from '@/features/website-builder/PagesAdmin';
import PacksAdmin from '@/features/website-builder/PacksAdmin';

export default function WebsiteBuilder() {
  const me = useMe();
  const [tab, setTab] = useState<'pages' | 'packs'>('pages');
  return (
    <div className="space-y-6">
      <PageTitle title="Website builder" sub="The sections of each website page, and the client packs." />
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {(['pages', 'packs'] as const).map((t) => (
          <button key={t} onClick={() => setTab(t)} aria-pressed={tab === t}
            className={`rounded-full px-3 py-1 ${tab === t ? 'bg-ink text-white' : 'bg-white ring-1 ring-slate-200'}`}>
            {t === 'pages' ? 'Pages' : 'Client packs'}
          </button>
        ))}
        {me.permissions.includes('content.edit') && canSee(me, 'website_admin') && (
          <Link href="/admin/website" className="ml-auto text-xs underline">Client logos: SEO &amp; Partners › Partner logos</Link>
        )}
      </div>
      {tab === 'pages' ? <PagesAdmin /> : <PacksAdmin />}
    </div>
  );
}
