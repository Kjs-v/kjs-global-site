'use client';
// Super admin > Manage KJS Bot (bot.manage): pause its AI, give it extra instructions, set the daily limits, see the
// usage. The safety rules are code on the server and are only described here.
import { useCallback, useEffect, useState } from 'react';
import { ApiFailure } from '@/shared/lib/api';
import { Button, Card, Chip, PageTitle, Switch } from '@/shared/ui/ui';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import Loading from '@/shared/ui/Loading';
import { useToast } from '@/shared/ui/Toast';
import { botApi, type BotSettings } from './api';
import { aiState, limitOf } from './values';

const MAX = { per_person: 1000, total: 100000 };
type Form = { ai_on: boolean; instructions: string; per_person: string; total: string };
const formOf = (s: BotSettings): Form => ({
  ai_on: s.ai_on,
  instructions: s.instructions,
  per_person: s.per_person === null ? '' : String(s.per_person),
  total: s.total === null ? '' : String(s.total),
});

export default function ManageBot() {
  const toast = useToast();
  const [s, setS] = useState<BotSettings | null>(null);
  const [f, setF] = useState<Form | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const load = useCallback(() => {
    setLoadErr(null);
    botApi.settings().then((got) => { setS(got); setF(formOf(got)); }).catch(setLoadErr);
  }, []);
  useEffect(() => { load(); }, [load]);

  const dirty = !!s && !!f && JSON.stringify(f) !== JSON.stringify(formOf(s));
  // Leaving with unsaved changes: the browser asks first
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);

  if (loadErr) return <LoadError error={loadErr} onRetry={load} />;
  if (!s || !f) return <Loading />;
  const set = (change: Partial<Form>) => setF({ ...f, ...change });
  const state = aiState(s);

  async function save() {
    if (!s || !f || busy) return;
    const per_person = limitOf(f.per_person, MAX.per_person), total = limitOf(f.total, MAX.total);
    if (per_person === undefined) return setErr(`Per person: a whole number from 1 to ${MAX.per_person}, or empty.`);
    if (total === undefined) return setErr(`Everyone together: a whole number from 1 to ${MAX.total}, or empty.`);
    setBusy(true);
    setErr('');
    try {
      const got = await botApi.save({ version: s.version, ai_on: f.ai_on, instructions: f.instructions, per_person, total });
      setS(got);
      setF(formOf(got));
      toast('Saved. KJS Bot uses it within a few seconds.');
    } catch (x) {
      setErr(x instanceof ApiFailure && x.body.code === 'settings_changed' ? 'Someone saved meanwhile. Copy your text, reload the page and make your change again.' : errorText(x, 'Could not save.'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5 pb-24">
      <PageTitle title="Manage KJS Bot" sub="How the bot's AI behaves for staff. Its /commands always work.">
        <Button variant="primary" onClick={save} disabled={busy || !dirty}>{busy ? 'Saving…' : 'Save changes'}</Button>
      </PageTitle>
      {err && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">{err}</p>}

      <fieldset disabled={busy} className="contents">
        <Card title="AI" sub={`Groq, ${s.model}`} action={<Chip tone={state.tone}>{state.text}</Chip>}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-sm">Answer plain sentences with AI <span className="text-xs text-portal-muted">Off = paused for everyone, at once</span></span>
            <Switch label="Answer plain sentences with AI" checked={f.ai_on} onChange={(on) => set({ ai_on: on })} />
          </div>
        </Card>

        <Card title="Extra instructions" sub="Tone, company words, facts the bot should know. Sent to the AI company with every question: no passwords or customer details.">
          <label htmlFor="bot-instructions" className="sr-only">Extra instructions</label>
          <textarea
            id="bot-instructions" className="input min-h-40 w-full" value={f.instructions} maxLength={s.instructions_max}
            onChange={(e) => set({ instructions: e.target.value })} placeholder="Example: Be friendly. Office hours are 9:30 to 18:30."
          />
          <p className="mt-1 text-xs text-portal-muted">{f.instructions.length} of {s.instructions_max} characters</p>
          <p className="mt-3 text-sm text-portal-muted">
            Always so, whatever is written here: the bot shows people only what they may see, cannot change anything by
            itself, and lead, ticket and staff records are not sent to the AI.
          </p>
        </Card>

        <Card title="Daily limits" sub="Questions to the AI per day. Empty = the standard number. /commands never count.">
          <div className="flex flex-wrap gap-5">
            <label className="text-sm">Per person
              <input className="input mt-1 block w-40" inputMode="numeric" value={f.per_person} placeholder={String(s.defaults.per_person)} onChange={(e) => set({ per_person: e.target.value })} />
            </label>
            <label className="text-sm">Everyone together
              <input className="input mt-1 block w-40" inputMode="numeric" value={f.total} placeholder={String(s.defaults.total)} onChange={(e) => set({ total: e.target.value })} />
            </label>
          </div>
        </Card>
      </fieldset>

      <Card title="Usage, last 7 days" sub="Totals only: not who asked, nor what.">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-portal-muted">
              <tr>{['Day', 'People', 'Questions', 'Failed', 'Tokens'].map((h) => <th key={h} className="py-2 pr-4 font-semibold">{h}</th>)}</tr>
            </thead>
            <tbody>
              {s.usage.map((d) => (
                <tr key={d.day} className="border-t border-portal-line">
                  <td className="py-2 pr-4">{d.day}</td>
                  {[d.people, d.questions, d.failed, d.tokens].map((n, i) => <td key={i} className="py-2 pr-4 tabular-nums">{n.toLocaleString('en-IN')}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
