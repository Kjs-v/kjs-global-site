'use client';
// Lead finder: the KJS lead platform worked from the portal (features/leadHarvest): Prospects, Search tasks, Reports,
// Agent, one page each; the other screens are tabs inside them (?tab=...).
// harvest.view opens it; harvest.work works leads; harvest.manage runs the agent (search tasks, block list, review
// queue, fair contacts). Every call goes through /api/v1/lead-harvest, which checks the same permissions and passes
// it on to the lead platform as this person. A lead opens on the same page (?lead=<id>), so Back returns to the list.
import { Suspense, useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import { LeadsApp } from '@/features/leadHarvest/LeadsApp';
import { setAccess } from '@/features/leadHarvest/access';
import { people } from '@/features/leadHarvest/api';
import { isView } from '@/features/leadHarvest/views';
import PageTabs from '@/shells/portal/PageTabs';
import { HARVEST_TABS } from '@/shells/portal/nav';
import { useMe } from '@/shared/lib/me';
import { canSee } from '@/shared/lib/modules';
import { EmptyState } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';

export default function LeadFinderPage() {
  const me = useMe();
  const { view } = useParams<{ view: string }>();
  const may = (p: string) => me.permissions.includes(p);
  const open = canSee(me, 'lead_harvest') && may('harvest.view');
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!open) return;
    let live = true;
    const done = (names: Record<string, string>) => {
      if (!live) return;
      setAccess({ me: `kjs:${me.id}`, work: may('harvest.work'), manage: may('harvest.manage'), download: may('leads.download'), names });
      setReady(true);
    };
    // Without the names the screens still work: ids show instead ("kjs:12")
    people()
      .then((list) => done(Object.fromEntries(list.map((p) => [p.id, p.name]))))
      .catch(() => done({ [`kjs:${me.id}`]: me.name }));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, me.id]);

  if (!open) return <EmptyState title="Lead finder is not open for you" text="Ask an admin for the harvest.view permission." icon="search" />;
  if (!isView(view)) return <EmptyState title="No such Lead finder screen" text="Pick a screen under Lead finder in the menu." icon="search" />;
  // useSearchParams (the open lead) needs a Suspense boundary
  return (
    <div className="space-y-4">
      <PageTabs tabs={HARVEST_TABS} label="Lead finder" />
      {ready ? <Suspense fallback={<Loading />}><LeadsApp view={view} /></Suspense> : <Loading />}
    </div>
  );
}
