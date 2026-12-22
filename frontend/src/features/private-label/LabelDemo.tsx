'use client';
// Private label: the label demo (label_demo), as in the catalogue design (7 Dec 2026). Three packs in 3D (stick pack,
// jar, tin) show the visitor's label in three steps: 1 plain pack, 2 the label space, 3 their brand. The visitor picks a
// pack, types a brand name, picks the product and a label colour, and may add their logo (it stays in this browser,
// nothing is uploaded; it is first drawn into a PNG-like picture here, so an SVG can't stop the 3D labels updating). "Send this idea" opens the enquiry with their choices. The 3D part (LabelDemo3D, three.js) loads
// only here, only in the browser; without WebGL (old phones, blocked GPU) the chosen pack's label shows flat.
import dynamic from 'next/dynamic';
import { useEffect, useMemo, useRef, useState } from 'react';
import EnquiryButton from '@/features/enquiry/EnquiryButton';
import { buttonClass } from '@/shared/ui/site/Button';
import {
  ART_SIZE, BRAND_MAX, IDEA_BRAND_MAX, LABEL_COLORS, LABEL_PRODUCTS, PACK_INFO, SHAPES, STEPS, brandText, colorOf, drawPackArt,
  ideaMessage, type LabelArt,
} from './label-art';

const LabelDemo3D = dynamic(() => import('./LabelDemo3D'), {
  ssr: false,
  loading: () => <p className="absolute inset-0 grid place-items-center p-10 text-center text-site-muted">Loading the packs…</p>,
});

// The demo's story: plain pack, then the label space, then the brand (only when it comes into view, and not with
// "reduce motion": then straight to the brand)
const STEP_AT_MS = [0, 1800, 4400];
// The logo is kept at most this many pixels on its long side (the label draws it about 300 px wide)
const LOGO_PX = 600;
// The labels are drawn again this long after the visitor stops typing, not on every letter (each drawing is 9 labels
// sent to the GPU: on every letter, typing lagged)
const TYPE_WAIT_MS = 300;

function hasWebGL(): boolean {
  try {
    const c = document.createElement('canvas');
    // three.js 0.187 draws with WebGL2 only: a WebGL1-only phone gets the still label without downloading three.js
    const gl = c.getContext('webgl2');
    // Only a test: let the context go at once (a browser keeps about 16; each visit must not leave one behind)
    gl?.getExtension('WEBGL_lose_context')?.loseContext();
    return !!gl;
  } catch {
    return false;
  }
}

/** The still label (no WebGL): the chosen pack's label, flat */
function StillLabel({ art, sel }: { art: LabelArt; sel: number }) {
  const c = useRef<HTMLCanvasElement>(null);
  const shape = SHAPES[sel];
  useEffect(() => {
    const ctx = c.current?.getContext('2d');
    if (ctx) drawPackArt(ctx, shape, 2, art);
  }, [art, shape]);
  return (
    <canvas ref={c} width={ART_SIZE[shape].w} height={ART_SIZE[shape].h} role="img" aria-label={`Your label on the ${PACK_INFO[shape].name.toLowerCase()}: ${brandText(art.brand)}`}
      className="max-h-full max-w-full rounded-site object-contain shadow-site" />
  );
}

const PILL = 'min-h-11 rounded-full border border-site-line bg-site-card px-4 text-[15px] font-bold text-site-navy';
const PRESSED = 'aria-pressed:border-site-accent aria-pressed:bg-site-accent aria-pressed:text-site-on-accent';

export default function LabelDemo() {
  const [brand, setBrand] = useState('');
  const [product, setProduct] = useState<string>(LABEL_PRODUCTS[0].name);
  const [colorName, setColorName] = useState<string>(LABEL_COLORS[0].name);
  const [logo, setLogo] = useState<HTMLCanvasElement | null>(null);
  const [logoErr, setLogoErr] = useState('');
  const [step, setStep] = useState(2);
  const [sel, setSel] = useState(1); // the jar in front, as in the design
  const [back, setBack] = useState(false);
  const [fontsReady, setFontsReady] = useState(0);
  // null until the browser is known (the server can't tell): then 3D or the still label
  const [webgl, setWebgl] = useState<boolean | null>(null);
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const section = useRef<HTMLElement>(null);
  const fileBox = useRef<HTMLInputElement>(null);
  useEffect(() => setWebgl(hasWebGL()), []);

  // The site's own fonts for the label (next/font names them; read from the page, then drawn again once loaded)
  const fonts = useMemo(() => {
    if (typeof window === 'undefined') return { display: 'system-ui, sans-serif', body: 'system-ui, sans-serif' };
    const css = getComputedStyle(section.current ?? document.body);
    const f = (v: string) => `${css.getPropertyValue(v).trim() || 'system-ui'}, Arial, sans-serif`;
    return { display: f('--font-display'), body: f('--font-body').startsWith('system') ? css.fontFamily : f('--font-body') };
    // fontsReady: read again once the page's fonts have loaded
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fontsReady, webgl]);
  useEffect(() => { document.fonts?.ready.then(() => setFontsReady((n) => n + 1)); }, []);

  // The brand the labels show: the box's text once typing pauses (the box and "Send this idea" use brand itself)
  const [drawnBrand, setDrawnBrand] = useState(brand);
  useEffect(() => {
    const t = setTimeout(() => setDrawnBrand(brand), TYPE_WAIT_MS);
    return () => clearTimeout(t);
  }, [brand]);

  const art = useMemo<LabelArt>(() => ({
    brand: drawnBrand, product, color: colorOf(colorName).bg, logo,
    logoW: logo?.width || 300, logoH: logo?.height || 300, ...fonts,
  }), [drawnBrand, product, colorName, logo, fonts]);

  const halt = () => { timers.current.forEach(clearTimeout); timers.current = []; };
  const play = () => {
    halt();
    setBack(false);
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) { setStep(2); return; }
    setStep(0);
    timers.current = STEP_AT_MS.slice(1).map((ms, i) => setTimeout(() => setStep(i + 1), ms));
  };
  // The story plays once, when the demo first comes into view
  useEffect(() => {
    const el = section.current;
    if (!el) return;
    const seen = new IntersectionObserver(([e]) => { if (e.isIntersecting) { play(); seen.disconnect(); } }, { threshold: 0.35 });
    seen.observe(el);
    return () => { seen.disconnect(); halt(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  // Any change by the visitor: straight to their brand
  const mine = () => { halt(); setStep(2); };

  /** The logo, drawn into a plain picture (at most LOGO_PX) before the labels use it. An SVG without a size of its own
   *  (Firefox can't draw those) or one the browser marks unsafe (Safari: the 3D labels would stop updating, silently)
   *  is refused here, with a message, instead. */
  function pickLogo(f: File | undefined) {
    setLogoErr('');
    if (!f) return;
    const url = URL.createObjectURL(f), img = new Image();
    const refuse = () => {
      URL.revokeObjectURL(url);
      setLogoErr('That logo could not be used. Please try a PNG or JPG.');
      if (fileBox.current) fileBox.current.value = '';
    };
    img.onload = () => {
      const w = img.naturalWidth, h = img.naturalHeight;
      if (!w || !h) return refuse();
      const k = Math.min(1, LOGO_PX / Math.max(w, h)), c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
      try {
        const g = c.getContext('2d')!;
        g.drawImage(img, 0, 0, c.width, c.height);
        g.getImageData(0, 0, 1, 1); // throws if the browser marked the picture unsafe
      } catch {
        return refuse();
      }
      URL.revokeObjectURL(url);
      setLogo(c);
      mine();
    };
    img.onerror = refuse;
    img.src = url;
  }

  const shape = SHAPES[sel];
  return (
    <section ref={section} aria-labelledby="label-demo" className="grid items-stretch gap-5 lg:grid-cols-[minmax(0,1.7fr)_minmax(300px,1fr)]">
      <h2 id="label-demo" className="sr-only">See your brand on our packs</h2>
      <div className="relative min-h-[500px] min-w-0 overflow-hidden rounded-[22px] border border-site-line bg-[radial-gradient(ellipse_at_50%_40%,#fff_5%,#eef2f7_55%,#d5deea_100%)] md:min-h-[560px] dark:bg-[radial-gradient(ellipse_at_50%_40%,#2c3b58_5%,#1a2640_55%,#0e1727_100%)]">
        {webgl === null ? null : webgl
          // The 3D picture itself is hidden from screen readers: this says what it shows
          ? <div role="img" aria-label={`Your label: ${brandText(brand)}, on the ${PACK_INFO[shape].name.toLowerCase()}, step ${step + 1} of ${STEPS.length} (${STEPS[step]})${back ? ', showing the back' : ''}`} className="absolute inset-0">
              <LabelDemo3D art={art} step={step} sel={sel} back={back} onPick={setSel} onBack={setBack} onFail={() => setWebgl(false)} />
            </div>
          : <div className="absolute inset-0 grid place-items-center p-20"><StillLabel art={art} sel={sel} /></div>}
        <div className="absolute inset-x-4 top-4 z-10 flex flex-wrap justify-center gap-2" role="group" aria-label="Steps">
          {STEPS.map((t, i) => (
            <button key={t} type="button" aria-pressed={step === i} onClick={() => { halt(); setStep(i); }} className={`${PILL} ${PRESSED} max-sm:px-3 max-sm:text-sm`}>
              <b className="mr-2 inline-grid h-[22px] w-[22px] place-items-center rounded-full bg-[#16213a] text-[13px] text-white max-sm:mr-1">{i + 1}</b>{t}
            </button>
          ))}
        </div>
        {webgl && (
          <div className="absolute inset-x-4 bottom-4 z-10 flex flex-wrap justify-center gap-2">
            <button type="button" onClick={() => setBack((b) => !b)} className={PILL}>{back ? 'Show the front' : 'Show the back'}</button>
            <button type="button" onClick={play} className={PILL}>Play demo again</button>
          </div>
        )}
      </div>

      <div className="flex min-w-0 flex-col gap-5 rounded-[22px] border border-site-line bg-site-card p-5 md:p-6">
        <div className="grid grid-cols-3 gap-2" role="group" aria-label="Pack">
          {SHAPES.map((s, i) => (
            <button key={s} type="button" aria-pressed={sel === i} onClick={() => { setSel(i); setBack(false); }} className={`${PILL} ${PRESSED} px-1.5`}>{PACK_INFO[s].name}</button>
          ))}
        </div>
        <div aria-live="polite">
          <h3 className="mb-1.5 text-2xl font-extrabold text-site-navy">{PACK_INFO[shape].name}</h3>
          <p className="text-base text-site-muted">{PACK_INFO[shape].where}</p>
        </div>
        <div className="grid gap-3.5 border-t border-site-line pt-5">
          <div>
            <label htmlFor="pl-brand" className="mb-1.5 block text-[15px] font-bold text-site-navy">Your brand name</label>
            <input id="pl-brand" value={brand} maxLength={IDEA_BRAND_MAX} placeholder="YOUR BRAND" autoComplete="off"
              onChange={(e) => { setBrand(e.target.value); mine(); }}
              className="min-h-[46px] w-full rounded-[10px] border border-slate-400 bg-site-bg px-3 text-base text-site-ink" />
            {[...brand].length > BRAND_MAX && <p className="mt-1 text-sm text-site-muted">The label shows the first {BRAND_MAX} characters; we get the full name.</p>}
          </div>
          <div>
            <label htmlFor="pl-prod" className="mb-1.5 block text-[15px] font-bold text-site-navy">Product</label>
            <select id="pl-prod" value={product} onChange={(e) => { setProduct(e.target.value); mine(); }}
              className="min-h-[46px] w-full rounded-[10px] border border-slate-400 bg-site-bg px-3 text-base text-site-ink">
              {LABEL_PRODUCTS.map((p) => <option key={p.name}>{p.name}</option>)}
            </select>
          </div>
          <fieldset className="m-0 min-w-0 border-0 p-0">
            <legend className="mb-1.5 p-0 text-[15px] font-bold text-site-navy">Label colour</legend>
            <div className="flex flex-wrap gap-2">
              {LABEL_COLORS.map((c) => (
                <button key={c.name} type="button" aria-pressed={c.name === colorName} aria-label={c.name} title={c.name}
                  onClick={() => { setColorName(c.name); mine(); }}
                  className="h-10 w-10 rounded-full border-[3px] border-site-card shadow-[0_0_0_1px_#94a3b8] aria-pressed:shadow-[0_0_0_3px_#f4b952]"
                  style={{ background: c.bg }} />
              ))}
            </div>
          </fieldset>
          <div className="flex flex-wrap gap-2">
            <label className="inline-flex min-h-[46px] cursor-pointer items-center rounded-[10px] border border-dashed border-slate-400 px-4 font-bold text-site-navy focus-within:outline focus-within:outline-[3px] focus-within:outline-offset-[3px] focus-within:outline-site-focus">
              Add your logo
              <input ref={fileBox} type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" className="sr-only" onChange={(e) => pickLogo(e.target.files?.[0])} />
            </label>
            {logo && <button type="button" onClick={() => { setLogo(null); if (fileBox.current) fileBox.current.value = ''; mine(); }} className="min-h-[46px] px-3.5 font-bold text-site-rust">Remove logo</button>}
          </div>
          {logoErr && <p role="alert" className="text-sm text-red-700 dark:text-red-300">{logoErr}</p>}
          <p className="text-sm text-site-muted">PNG, JPG, WebP or SVG. This is only an example. Your logo stays in this browser and is not sent to anyone. Final size and artwork are agreed with our team.</p>
          <EnquiryButton label="Send this idea" source="enquiry_form" extraMessage={ideaMessage(brand, colorName, shape, product)}
            title="Private label enquiry" className={buttonClass('accent', 'md', 'self-start')} />
        </div>
      </div>
    </section>
  );
}
