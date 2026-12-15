'use client';
// The office TV (/screen). Not connected: a pairing code to type in Manage dashboard > TV devices. Connected: the
// pages rotate (Today, Sales, Support: the ones switched on), the numbers refresh, the "Working on now" panel and
// its pop-ups. The page never needs a mouse or a keyboard.
//
// Kept running on a wall: a lost connection greys the screen and keeps the last numbers; it dims at night, asks the
// TV to stay awake, and reloads itself once a day so it never runs stale.
/* eslint-disable @next/next/no-img-element -- a fixed logo on a full-screen canvas: no resizing needed */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { asset } from '@/shared/lib/assets';
import {
  notConnected, screenApi, type PageKey, type Popup, type SalesData, type ScreenConfig, type SupportData,
  type TodayData, type Working,
} from './api';
import { between, hhmm, nextPage } from './clock';
import { CountUp, MUTED, blinkClass, pulseClass, styles } from './parts';
import { SalesPage, SupportPage, TodayPage } from './pages';
import { WorkingPanel } from './WorkingPanel';

const TITLES: Record<PageKey, string> = { today: 'Today', sales: 'Sales', support: 'Support' };
const ORDER: PageKey[] = ['today', 'sales', 'support'];
const PAIR_POLL_MS = 3000; // how often a TV showing a code asks whether it was entered
const RETRY_MS = 60_000; // after "too many codes": wait this long before asking again

type Data = { today?: TodayData; sales?: SalesData; support?: SupportData };

function useScale() {
  const [scale, setScale] = useState(1);
  useEffect(() => {
    const fit = () => setScale(Math.min(window.innerWidth / 1920, window.innerHeight / 1080));
    fit();
    window.addEventListener('resize', fit);
    return () => window.removeEventListener('resize', fit);
  }, []);
  return scale;
}

function useNow(ms = 1000) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), ms);
    return () => clearInterval(t);
  }, [ms]);
  return now;
}

export function ScreenTv() {
  const scale = useScale();
  const [mode, setMode] = useState<'loading' | 'pair' | 'run'>('loading');
  const [config, setConfig] = useState<ScreenConfig | null>(null);

  const [tries, setTries] = useState(0); // each new try reads the settings again (a TV just connected, or a retry)
  const connect = useCallback(() => setTries((t) => t + 1), []);

  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    screenApi
      .config()
      .then((c) => {
        if (stop) return;
        setConfig(c);
        setMode('run');
      })
      .catch((err) => {
        if (stop) return;
        if (notConnected(err)) setMode('pair');
        else timer = setTimeout(connect, RETRY_MS / 4); // the server is away: try again soon
      });
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [tries, connect]);

  return (
    <div className={styles.stage}>
      <div className={styles.canvas} style={{ transform: `translate(-50%, -50%) scale(${scale})` }}>
        {mode === 'pair' && <Pairing onConnected={connect} />}
        {mode === 'run' && config && <Dashboard config={config} setConfig={setConfig} onDisconnected={() => setMode('pair')} />}
      </div>
    </div>
  );
}

// ---------- Not connected: show a code ----------

function Pairing({ onConnected }: { onConnected: () => void }) {
  const [code, setCode] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const [round, setRound] = useState(0); // a new round asks for a new code

  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      if (stop) return;
      try {
        const { status } = await screenApi.pairStatus();
        if (status === 'ready') return onConnected();
        if (status === 'expired') return setRound((r) => r + 1);
      } catch {
        /* the server is away for a moment: keep asking */
      }
      timer = setTimeout(poll, PAIR_POLL_MS);
    };
    (async () => {
      try {
        const r = await screenApi.pairStart();
        if (stop) return;
        setCode(r.code);
        setNote('');
        timer = setTimeout(poll, PAIR_POLL_MS);
      } catch {
        setCode(null);
        setNote('Could not get a code. Trying again in a minute.');
        timer = setTimeout(() => setRound((r) => r + 1), RETRY_MS);
      }
    })();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [round, onConnected]);

  return (
    <div className={styles.pair}>
      <img src={asset('/images/kjs/logo/Kjs.png')} alt="KJS India" style={{ height: 80 }} />
      <h1 style={{ margin: 0, fontSize: 56, fontWeight: 600 }}>Connect this TV</h1>
      <div className={styles.code} aria-label={code ? `Code ${code.split('').join(' ')}` : 'Getting a code'}>
        {(code ?? '······').split('').map((c, i) => (
          <span key={i} className={styles.num}>{c}</span>
        ))}
      </div>
      <p style={{ margin: 0, fontSize: 30, color: MUTED, lineHeight: 1.5 }}>
        Super admin › Manage dashboard › TV devices › Connect a TV
        <br />
        Type this code and give the TV a name. The code changes every 10 minutes.
      </p>
      {note && <p style={{ margin: 0, fontSize: 26, color: '#FDBA74' }}>{note}</p>}
    </div>
  );
}

// ---------- Connected: the rotating pages ----------

function Dashboard({ config, setConfig, onDisconnected }: { config: ScreenConfig; setConfig: (c: ScreenConfig) => void; onDisconnected: () => void }) {
  const now = useNow();
  const [data, setData] = useState<Data>({});
  const [working, setWorking] = useState<Working | null>(null);
  const [offline, setOffline] = useState(false);
  const [updated, setUpdated] = useState<Date | null>(null);
  const [page, setPage] = useState<PageKey | null>(null);
  const [run, setRun] = useState(0);
  const [shownFor, setShownFor] = useState(0);
  const [popup, setPopup] = useState<Popup | null>(null);
  const queue = useRef<Popup[]>([]);
  const seen = useRef<Set<number>>(new Set());
  const after = useRef<number | null>(null);
  const started = useRef(0); // when this page opened (set once mounted)
  const elapsed = useRef(0); // how long the page on screen has shown (ms)

  const fail = useCallback(
    (err: unknown) => {
      if (notConnected(err)) onDisconnected(); // switched off in Manage dashboard: show a new code
      else setOffline(true);
    },
    [onDisconnected],
  );

  // The numbers, the panel and the settings, every refresh_seconds
  const refresh = useCallback(async () => {
    try {
      const c = await screenApi.config();
      setConfig(c);
      const want = ORDER.filter((k) => c.pages[k]);
      const [pages, w] = await Promise.all([
        Promise.all(want.map(async (k) => [k, await screenApi[k]()] as const)),
        c.panel.show ? screenApi.working() : Promise.resolve(null),
      ]);
      setData(Object.fromEntries(pages) as Data);
      setWorking(w);
      setOffline(false);
      setUpdated(new Date());
    } catch (err) {
      fail(err);
    }
  }, [fail, setConfig]);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, config.refresh_seconds * 1000);
    return () => clearInterval(t);
  }, [refresh, config.refresh_seconds]);

  // The pages to rotate through: switched on, and with an answer (Support with tickets off is skipped)
  const pages = useMemo(
    () => ORDER.filter((k) => config.pages[k] && data[k] && !(k === 'support' && (data.support as SupportData).off)),
    [config.pages, data],
  );

  // The page on screen: the chosen one while it is still in the list, else the first
  const current = page && pages.includes(page) ? page : (pages[0] ?? null);

  // Rotation: the next page after rotate_seconds (a progress bar shows how long is left)
  useEffect(() => {
    const t = setInterval(() => {
      elapsed.current += 250;
      if (elapsed.current >= config.rotate_seconds * 1000) {
        elapsed.current = 0;
        setPage((p) => nextPage(pages, p && pages.includes(p) ? p : (pages[0] ?? null)));
        setRun((r) => r + 1);
      }
      setShownFor(elapsed.current);
    }, 250);
    return () => clearInterval(t);
  }, [config.rotate_seconds, pages]);

  // Pop-ups: new ones every popup_check_seconds, shown one at a time for popup_seconds
  useEffect(() => {
    let stop = false;
    const check = async () => {
      try {
        const r = await screenApi.popups(after.current);
        if (stop) return;
        after.current = r.last_id;
        for (const p of r.popups) {
          if (!seen.current.has(p.id)) {
            seen.current.add(p.id);
            queue.current.push(p);
          }
        }
      } catch (err) {
        if (!stop) fail(err);
      }
    };
    check();
    const t = setInterval(check, config.popup_check_seconds * 1000);
    return () => {
      stop = true;
      clearInterval(t);
    };
  }, [config.popup_check_seconds, fail]);

  useEffect(() => {
    if (popup) {
      const t = setTimeout(() => setPopup(null), config.popup_seconds * 1000);
      return () => clearTimeout(t);
    }
    const t = setInterval(() => {
      const next = queue.current.shift();
      if (next) setPopup(next);
    }, 500);
    return () => clearInterval(t);
  }, [popup, config.popup_seconds]);

  useEffect(() => {
    started.current = Date.now();
  }, []);

  // Stay awake (a TV browser may refuse: then its own sleep setting must be off)
  useEffect(() => {
    let lock: { release: () => Promise<void> } | null = null;
    const ask = async () => {
      try {
        const nav = navigator as Navigator & { wakeLock?: { request: (t: 'screen') => Promise<{ release: () => Promise<void> }> } };
        if (document.visibilityState === 'visible' && nav.wakeLock) lock = await nav.wakeLock.request('screen');
      } catch {
        /* not allowed here: nothing else to do */
      }
    };
    ask();
    document.addEventListener('visibilitychange', ask);
    return () => {
      document.removeEventListener('visibilitychange', ask);
      lock?.release().catch(() => {});
    };
  }, []);

  const time = hhmm(now, config.timezone);
  // Once a day at reload_at (and not in the first minutes, so a reload never repeats itself)
  useEffect(() => {
    if (time === config.reload_at && Date.now() - started.current > 120_000) window.location.reload();
  }, [time, config.reload_at]);

  const night = between(time, config.night_from, config.night_to);
  const ago = updated ? Math.max(0, Math.round((now.getTime() - updated.getTime()) / 1000)) : null;
  const date = new Intl.DateTimeFormat('en-GB', { timeZone: config.timezone, weekday: 'long', day: 'numeric', month: 'long' }).format(now);
  const month = new Intl.DateTimeFormat('en-GB', { timeZone: config.timezone, month: 'long' }).format(now);
  const [hh, mm] = time.split(':');

  return (
    <div style={{ display: 'contents' }}>
      <div style={{ position: 'absolute', inset: 0, background: '#000', opacity: night ? 0.6 : 0, pointerEvents: 'none', transition: 'opacity 2s', zIndex: 10 }} />
      <header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', height: 72, filter: offline ? 'grayscale(1)' : undefined }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 24 }}>
          <img src={asset('/images/kjs/logo/Kjs.png')} alt="KJS India" style={{ height: 62, width: 'auto', display: 'block' }} />
          <span aria-hidden="true" style={{ width: 2, height: 56, background: '#1C2741' }} />
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <h1 className={styles.num} style={{ margin: 0, fontSize: 36 }}>{current ? TITLES[current] : 'KJS India'}</h1>
            <div style={{ fontSize: 20, color: MUTED }}>{date}</div>
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 28 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 20, color: offline ? '#FDBA74' : MUTED }}>
            <span className={offline ? undefined : pulseClass} style={{ width: 14, height: 14, borderRadius: '50%', background: offline ? '#FDBA74' : '#34D399' }} />
            {offline
              ? `Offline · last update ${updated ? hhmm(updated, config.timezone) : 'none yet'}`
              : `Live · ${ago == null ? 'loading' : ago < 5 ? 'just now' : `updated ${ago} s ago`}`}
          </div>
          <div className={styles.num} style={{ fontSize: 64 }}>
            {hh}
            <span className={blinkClass}>:</span>
            {mm}
          </div>
        </div>
      </header>

      <div style={{ flex: 1, minHeight: 0, display: 'grid', gridTemplateColumns: config.panel.show ? 'minmax(0,3fr) minmax(0,1fr)' : 'minmax(0,1fr)', gap: 26, filter: offline ? 'grayscale(1)' : undefined, opacity: offline ? 0.7 : 1 }}>
        <CountUp.Provider value={{ ms: config.count_up_ms, run }}>
          <div key={`${current}-${run}`} style={{ minHeight: 0, display: 'flex', flexDirection: 'column' }}>
            {current === 'today' && data.today && <TodayPage d={data.today} />}
            {current === 'sales' && data.sales && <SalesPage d={data.sales} monthName={month} />}
            {current === 'support' && data.support && !data.support.off && <SupportPage d={data.support} />}
            {!current && <div style={{ margin: 'auto', fontSize: 32, color: MUTED }}>{updated ? 'No page is switched on' : 'Loading…'}</div>}
          </div>
        </CountUp.Provider>
        {config.panel.show && <WorkingPanel working={working} popup={popup} popupSeconds={config.popup_seconds} />}
      </div>

      <footer style={{ display: 'flex', alignItems: 'center', height: 22 }}>
        <div style={{ flex: 1, height: 6, borderRadius: 4, background: '#131C30', overflow: 'hidden' }}>
          <div style={{ height: '100%', width: `${Math.min(100, (100 * shownFor) / (config.rotate_seconds * 1000))}%`, background: '#60A5FA', borderRadius: 4, transition: 'width .25s linear' }} />
        </div>
      </footer>
    </div>
  );
}
