'use client';
// Private label: the label demo (label_demo). The visitor types a brand name, picks a colour and a pack; the pack
// turns in 3D with their label (LabelDemo3D, three.js, loaded only here, only in the browser). Without WebGL (old
// phones, blocked GPU) the same label shows flat, as a still picture. "Send this idea" opens the enquiry with it.
import dynamic from 'next/dynamic';
import { useEffect, useRef, useState } from 'react';
import EnquiryButton from '@/features/enquiry/EnquiryButton';
import { buttonClass } from '@/shared/ui/site/Button';
import { IDEA_BRAND_MAX, LABEL_COLORS, SHAPES, brandText, colorOf, drawLabel, ideaMessage, type Shape } from './label-art';

const LabelDemo3D = dynamic(() => import('./LabelDemo3D'), {
  ssr: false,
  loading: () => <p className="flex h-full items-center justify-center text-sm text-site-muted">Loading the 3D pack…</p>,
});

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

/** The still label (no WebGL): the same drawing as the 3D one, flat */
function StillLabel({ brand, color, product }: { brand: string; color: (typeof LABEL_COLORS)[number]; product: string }) {
  const c = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = c.current?.getContext('2d');
    if (ctx) drawLabel(ctx, brand, color, product, 'face'); // flat: the name may use most of the width
  }, [brand, color, product]);
  return <canvas ref={c} width={1024} height={512} role="img" aria-label={`Your label: ${brandText(brand)}`} className="h-auto w-full rounded-site shadow-site" />;
}

export default function LabelDemo({ product = 'Instant coffee' }: { product?: string }) {
  const [brand, setBrand] = useState('');
  const [colorName, setColorName] = useState<string>(LABEL_COLORS[0].name);
  const [shape, setShape] = useState<Shape>('jar');
  // null until the browser is known (the server can't tell): then 3D or the still label
  const [webgl, setWebgl] = useState<boolean | null>(null);
  useEffect(() => setWebgl(hasWebGL()), []);
  const color = colorOf(colorName);

  return (
    <section aria-labelledby="label-demo" className="grid gap-6 rounded-site border border-site-line bg-site-card p-5 md:grid-cols-[1fr_1.2fr] md:p-6">
      <div className="space-y-5">
        <h2 id="label-demo" className="text-2xl font-bold text-site-navy">See your brand on our pack</h2>
        <div>
          <label htmlFor="pl-brand" className="text-sm font-bold text-site-navy">Your brand name</label>
          <input id="pl-brand" value={brand} maxLength={IDEA_BRAND_MAX} onChange={(e) => setBrand(e.target.value)} placeholder="Your Brand"
            className="mt-1 min-h-11 w-full rounded-site border border-site-line bg-site-bg px-3 text-site-ink" />
        </div>
        <fieldset>
          <legend className="text-sm font-bold text-site-navy">Label colour</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {LABEL_COLORS.map((c) => (
              <button key={c.name} type="button" aria-pressed={c.name === colorName} aria-label={c.name} title={c.name}
                onClick={() => setColorName(c.name)}
                className={`h-11 w-11 rounded-full border-2 ${c.name === colorName ? 'border-site-navy ring-2 ring-site-gold' : 'border-site-line'}`}
                style={{ background: c.bg }} />
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="text-sm font-bold text-site-navy">Pack</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {SHAPES.map((s) => (
              <button key={s} type="button" aria-pressed={s === shape} onClick={() => setShape(s)}
                className={`min-h-11 rounded-full px-4 text-sm font-bold capitalize ${s === shape ? 'bg-site-navy text-site-bg' : 'border border-site-line bg-site-bg text-site-navy'}`}>
                {s}
              </button>
            ))}
          </div>
        </fieldset>
        <EnquiryButton label="Send this idea" source="enquiry_form" extraMessage={ideaMessage(brand, colorName, shape)}
          title="Private label enquiry" className={buttonClass('accent', 'md')} />
      </div>
      <div className="flex min-h-[320px] items-center justify-center rounded-site bg-site-cream md:min-h-[420px]">
        {webgl === null ? null : webgl
          ? <div className="h-[320px] w-full md:h-[420px]"><LabelDemo3D brand={brand} color={color} shape={shape} product={product} onFail={() => setWebgl(false)} /></div>
          : <div className="w-full p-4"><StillLabel brand={brand} color={color} product={product} /></div>}
      </div>
    </section>
  );
}
