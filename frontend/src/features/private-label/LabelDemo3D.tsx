'use client';
// Private label: the three packs in 3D (stick pack, jar, tin), as in the catalogue design (7 Dec 2026). three.js
// (pinned in package.json), loaded only in the browser and only on /private-label (LabelDemo imports this with
// dynamic(..., { ssr: false })). The label is drawn on canvases (label-art.ts) and wrapped on the packs; a step
// change wipes from the old label to the new one. The chosen pack stands in front; a click on another picks it; the
// chosen one can be dragged round. It sways gently (still with "reduce motion"), stops drawing while off screen,
// and frees its GPU memory when the page is left. The design was made with three.js r128; this is the same scene in
// 0.187 (colours are converted by three.js itself now, and light strengths use the newer units).
import { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { ART_SIZE, drawPackArt, productOf, SHAPES, type LabelArt, type Shape } from './label-art';

// How long a lost GPU context may take to come back before the still label shows
const RESTORE_MS = 3000;
// The wipe from one step's label to the next, and how fast a pack glides to its place
const WIPE_MS = 1100;
const GLIDE_MS = 200;
// The labels go to the GPU at this share of the size label-art draws them at (ART_SIZE): a quarter of the pixels, so
// every label change (a letter, a colour, a step of the wipe) sends far less to the GPU.
const ART_SCALE = 0.5;

type Props = {
  art: LabelArt; step: number; sel: number; back: boolean;
  onPick: (i: number) => void; onBack: (isBack: boolean) => void; onFail: () => void;
};

type Pack = {
  shape: Shape; ctx: CanvasRenderingContext2D; tex: THREE.CanvasTexture; root: THREE.Group; body: THREE.Group;
  arts: HTMLCanvasElement[]; turn: number; ang: number;
};

/** The stick pack's film: a flat tube, crimped at both ends, slightly puffed in the middle (from the design). */
function stickGeo(): THREE.BufferGeometry {
  const w = 0.4, h = 1.55, nu = 24, nv = 160, P: number[] = [], U: number[] = [], I: number[] = [];
  for (const f of [1, -1]) {
    const base = P.length / 3;
    for (let j = 0; j <= nv; j++) {
      const v = j / nv, y = -h + 2 * h * v, e = Math.min(v, 1 - v) / 0.075, crimp = e < 1;
      const t = crimp ? 0 : Math.pow(Math.min(1, (e - 1) / 3.2), 0.6) * 0.17;
      for (let i = 0; i <= nu; i++) {
        const u = (i / nu) * 2 - 1, x = u * w * (crimp ? 1 : 1 - 0.06 * Math.min(1, (e - 1) / 2));
        const z = f * (t * Math.pow(Math.max(0, 1 - u * u), 0.62) + 0.004) + (crimp ? Math.sin(v * 900) * 0.006 : 0);
        P.push(x, y, z);
        const k = f > 0 ? i / nu : 1 - i / nu;
        U.push(f > 0 ? k / 2 : 0.5 + k / 2, v);
      }
    }
    for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) {
      const a = base + j * (nu + 1) + i, b = a + 1, c = a + nu + 1, d = c + 1;
      if (f > 0) I.push(a, b, d, a, d, c); else I.push(a, d, b, a, c, d);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2));
  g.setIndex(I);
  g.computeVertexNormals();
  return g;
}

export default function LabelDemo3D({ art, step, sel, back, onPick, onBack, onFail }: Props) {
  const host = useRef<HTMLDivElement>(null);
  // The scene's controls, set once it is built (null before, and after it is gone)
  const api = useRef<{ redraw: (a: LabelArt) => void; setStep: (s: number) => void; pick: (i: number) => void; setBack: (b: boolean) => void } | null>(null);
  const latest = useRef({ art, step, sel, onPick, onBack, onFail });
  latest.current = { art, step, sel, onPick, onBack, onFail };

  // The scene: built once, torn down on leaving
  useEffect(() => {
    const view = host.current;
    if (!view) return;
    let R: THREE.WebGLRenderer;
    try {
      R = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      latest.current.onFail(); // no WebGL: LabelDemo shows the still label instead
      return;
    }
    R.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    R.outputColorSpace = THREE.SRGBColorSpace;
    view.prepend(R.domElement);
    Object.assign(R.domElement.style, { position: 'absolute', inset: '0', width: '100%', height: '100%', display: 'block', touchAction: 'pan-y', cursor: 'grab' });
    R.domElement.setAttribute('aria-hidden', 'true');
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

    const scene = new THREE.Scene();
    const cam = new THREE.PerspectiveCamera(26, 1, 0.1, 60);
    // Soft studio light: a small room of bright panels, turned into reflections (an environment map)
    const room = new THREE.Scene();
    room.background = new THREE.Color(0.55, 0.57, 0.6);
    const lamp = (x: number, y: number, z: number, w: number, h: number, v: number) => {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(v, v, v), side: THREE.DoubleSide }));
      m.position.set(x, y, z); m.lookAt(0, 0, 0); room.add(m);
    };
    lamp(-6, 2, 3, 2.4, 9, 3.2); lamp(6, 2, 2, 1.6, 9, 2.6); lamp(0, 8, 0, 9, 6, 1.6); lamp(0, 0, -8, 14, 10, 0.35); lamp(0, -7, 0, 14, 14, 0.4);
    // Baked into the GPU once, and again after a lost GPU context comes back (three.js sends textures again by itself,
    // but not this baked light: without it the tin turns dark and the jar flat). The room is kept for that.
    let envRT: THREE.WebGLRenderTarget | null = null;
    const bakeLight = () => {
      const pm = new THREE.PMREMGenerator(R);
      const rt = pm.fromScene(room, 0.03);
      pm.dispose();
      envRT?.dispose();
      envRT = rt;
      scene.environment = rt.texture;
    };
    bakeLight();
    const key = new THREE.DirectionalLight(0xffffff, 0.45 * Math.PI); // r128's 0.45 in the newer light units
    key.position.set(-3, 5, 6);
    scene.add(key);

    const std = (o: THREE.MeshStandardMaterialParameters & { color?: string }) =>
      new THREE.MeshStandardMaterial({ envMapIntensity: 0.75, ...o, color: new THREE.Color(o.color ?? '#ffffff') });
    // The soft shadow each pack stands on
    const sc = document.createElement('canvas');
    sc.width = sc.height = 128;
    const sg = sc.getContext('2d')!;
    const gr = sg.createRadialGradient(64, 64, 4, 64, 64, 64);
    gr.addColorStop(0, 'rgba(10,16,30,.55)'); gr.addColorStop(1, 'rgba(10,16,30,0)');
    sg.fillStyle = gr; sg.fillRect(0, 0, 128, 128);
    const shadow = new THREE.CanvasTexture(sc);

    let powder: THREE.MeshStandardMaterial | null = null;
    const packs: Pack[] = SHAPES.map((shape, i) => {
      const W = Math.round(ART_SIZE[shape].w * ART_SCALE), H = Math.round(ART_SIZE[shape].h * ART_SCALE);
      const c = document.createElement('canvas');
      c.width = W; c.height = H;
      const tex = new THREE.CanvasTexture(c);
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.anisotropy = R.capabilities.getMaxAnisotropy();
      const root = new THREE.Group(), body = new THREE.Group();
      root.add(body);
      const floor = new THREE.Mesh(new THREE.PlaneGeometry(i ? 3.1 : 2, i ? 1.8 : 0.9), new THREE.MeshBasicMaterial({ map: shadow, transparent: true, depthWrite: false }));
      floor.rotation.x = -Math.PI / 2; floor.position.y = 0.004; root.add(floor);
      scene.add(root);
      body.userData.i = i;
      const add = (g: THREE.BufferGeometry, m: THREE.Material, y = 0) => { const x = new THREE.Mesh(g, m); x.position.y = y; body.add(x); return x; };
      const lathe = (pts: number[][], m: THREE.Material) => add(new THREE.LatheGeometry(pts.map((q) => new THREE.Vector2(q[0], q[1])), 96), m);
      if (shape === 'stick') {
        add(stickGeo(), std({ map: tex, roughness: 0.36, metalness: 0.08 }), 1.56);
        body.scale.setScalar(0.86);
      }
      if (shape === 'jar') {
        powder = std({ color: '#4a2a17', roughness: 0.95, envMapIntensity: 0.35 });
        lathe([[0, 0.06], [0.76, 0.06], [0.82, 0.12], [0.82, 1.74], [0.79, 1.8], [0.5, 1.85], [0, 1.83]], powder);
        // Clear glass: see-through in the middle, brighter towards the edges, two highlights
        const glass = new THREE.ShaderMaterial({
          transparent: true, depthWrite: false,
          vertexShader: 'varying vec3 n;varying vec3 v;void main(){vec4 p=modelViewMatrix*vec4(position,1.);n=normalize(normalMatrix*normal);v=normalize(-p.xyz);gl_Position=projectionMatrix*p;}',
          fragmentShader: 'varying vec3 n;varying vec3 v;void main(){float f=1.-abs(dot(normalize(n),normalize(v)));float g=smoothstep(.06,.0,abs(normalize(n).x+.55))+.7*smoothstep(.04,.0,abs(normalize(n).x-.68));vec3 c=mix(vec3(.62,.70,.79),vec3(.30,.38,.48),f*f);c=mix(c,vec3(1.),g*.85);gl_FragColor=vec4(c,.22+.6*f*f+.45*g);}',
        });
        lathe([[0, 0], [0.76, 0], [0.84, 0.04], [0.87, 0.12], [0.87, 1.78], [0.84, 1.93], [0.76, 2.05], [0.7, 2.1], [0.7, 2.26]], glass).renderOrder = 2;
        add(new THREE.CylinderGeometry(0.873, 0.873, 1.255, 128, 1, true), std({ map: tex, transparent: true, roughness: 0.5, alphaTest: 0.02 }), 0.96).rotation.y = Math.PI;
        const lid = std({ color: '#16213a', roughness: 0.38, metalness: 0.1 });
        lathe([[0.765, 2.14], [0.79, 2.16], [0.79, 2.5], [0.76, 2.545], [0.7, 2.56], [0, 2.56]], lid);
        const ridge = new THREE.CylinderGeometry(0.012, 0.012, 0.3, 6);
        for (let k = 0; k < 72; k++) { const a = (k / 72) * Math.PI * 2, r = add(ridge, lid, 2.32); r.position.x = Math.sin(a) * 0.79; r.position.z = Math.cos(a) * 0.79; }
      }
      if (shape === 'tin') {
        const tin = std({ color: '#d3bd7c', metalness: 0.92, roughness: 0.27, envMapIntensity: 1.05 });
        add(new THREE.CylinderGeometry(1.02, 1.02, 1.4, 128), tin, 0.74);
        for (const [y, r] of [[0.045, 1.035], [1.44, 1.04]]) add(new THREE.TorusGeometry(r, 0.042, 16, 128), tin, y).rotation.x = Math.PI / 2;
        add(new THREE.CylinderGeometry(1.024, 1.024, 1.335, 128, 1, true), std({ map: tex, transparent: true, roughness: 0.34, metalness: 0.15, alphaTest: 0.02 }), 0.745).rotation.y = Math.PI;
        // rim, groove, raised ring of the press-in lid, sunken centre
        lathe([[1.03, 1.48], [0.99, 1.478], [0.965, 1.45], [0.955, 1.425], [0.9, 1.42], [0.895, 1.45], [0.885, 1.5], [0.86, 1.525], [0.82, 1.525], [0.795, 1.5], [0.785, 1.465], [0.76, 1.455], [0.5, 1.455], [0.49, 1.465], [0, 1.465]], tin);
      }
      const arts = [0, 1, 2].map(() => { const a = document.createElement('canvas'); a.width = W; a.height = H; return a; });
      return { shape, ctx: c.getContext('2d')!, tex, root, body, arts, turn: 0, ang: 0 };
    });

    // ---- the label: three steps per pack, and the wipe between them ----
    let step = latest.current.step, old = step, wipe = 1, sel = latest.current.sel;
    const compose = () => packs.forEach((p) => {
      const { width: W, height: H } = p.ctx.canvas, x = Math.round(W * wipe);
      p.ctx.clearRect(0, 0, W, H);
      if (wipe < 1) p.ctx.drawImage(p.arts[old], 0, 0);
      if (x) { p.ctx.clearRect(0, 0, x, H); p.ctx.drawImage(p.arts[step], 0, 0, x, H, 0, 0, x, H); }
      p.tex.needsUpdate = true;
    });
    // label-art draws at fixed sizes (ART_SIZE), so each label is drawn full size here first, then shrunk into its
    // smaller canvas (drawn straight into the small one, the stick pack's label would be cut off)
    const full = document.createElement('canvas'), fullG = full.getContext('2d')!;
    const redraw = (a: LabelArt) => {
      packs.forEach((p) => p.arts.forEach((c, s) => {
        full.width = ART_SIZE[p.shape].w; full.height = ART_SIZE[p.shape].h; // also clears it
        drawPackArt(fullG, p.shape, s, a);
        const g = c.getContext('2d')!;
        g.clearRect(0, 0, c.width, c.height);
        g.drawImage(full, 0, 0, c.width, c.height);
      }));
      powder?.color.set(productOf(a.product).powder);
      compose();
    };
    const setStep = (s: number) => {
      if (s === step && wipe === 1) return;
      old = step; step = s; wipe = still ? 1 : 0;
      compose();
    };

    // ---- places: the chosen pack in front, the others behind on each side; the camera rises for the tin's lid ----
    const slot = (i: number) => {
      const k = (i - sel + 3) % 3;
      return k === 0 ? [0, 0.5, 1.12] : k === 1 ? [sel === 2 ? 2.35 : 2.1, -1, 0.9] : [sel === 2 ? -2.35 : -2.1, -1, 0.9];
    };
    packs.forEach((p, i) => { const s = slot(i); p.root.position.set(s[0], 0, s[1]); p.root.scale.setScalar(s[2]); });
    let far = 11.6, rise = 0;
    const look = () => { cam.position.set(0, 2.1 + rise * 2.7, far - rise * 0.5); cam.lookAt(0, 1.3 - rise * 0.3, 0); };
    const size = () => {
      const w = view.clientWidth, h = view.clientHeight;
      if (!w || !h) return;
      R.setSize(w, h, false);
      cam.aspect = w / h;
      far = Math.max(11.6, 5.9 / (2 * Math.tan((13 * Math.PI) / 180) * cam.aspect) + 1); // the three packs always fit
      look(); cam.updateProjectionMatrix();
    };
    const isBack = () => { const p = packs[sel]; return Math.abs(Math.cos(p.turn / 2)) < 0.5; };
    const pick = (i: number) => { sel = i; packs.forEach((p) => { p.turn = 0; }); latest.current.onBack(false); };
    // To the NEAREST back or front (a pack dragged round twice never unwinds); already on that side (a drag ended
    // there): it stays exactly where the visitor left it
    const setBack = (b: boolean) => {
      const p = packs[sel];
      if (isBack() === b) return;
      const base = b ? Math.PI : 0, turn = Math.PI * 2;
      p.turn = base + Math.round((p.turn - base) / turn) * turn;
    };

    // ---- drawing ----
    let raf = 0, prevT = 0, visible = true, drag: { x: number; m: number; t: number } | null = null;
    const frame = (t: number) => {
      raf = 0;
      const dt = prevT ? Math.min(t - prevT, 50) : 16;
      prevT = t;
      const k = still ? 1 : Math.min(1, dt / GLIDE_MS);
      if (wipe < 1) { wipe = Math.min(1, wipe + dt / WIPE_MS); compose(); }
      packs.forEach((p, i) => {
        const s = slot(i);
        p.root.position.x += (s[0] - p.root.position.x) * k;
        p.root.position.z += (s[1] - p.root.position.z) * k;
        p.root.scale.setScalar(p.root.scale.x + (s[2] - p.root.scale.x) * k);
        p.ang += (p.turn - p.ang) * k;
        p.body.rotation.y = p.ang + (still || (drag && i === sel) ? 0 : Math.sin(t / 1700 + i) * 0.32);
      });
      const up = sel === 2 ? 1 : 0;
      if (Math.abs(up - rise) > 0.001) { rise += (up - rise) * k; look(); }
      R.render(scene, cam);
      if (visible) raf = requestAnimationFrame(frame); else prevT = 0;
    };
    const start = () => { if (!raf && visible) raf = requestAnimationFrame(frame); };

    // ---- drag the chosen pack round; a click on another pack picks it ----
    const el = R.domElement, ray = new THREE.Raycaster();
    const down = (e: PointerEvent) => { drag = { x: e.clientX, m: 0, t: packs[sel].turn }; try { el.setPointerCapture(e.pointerId); } catch { /* not capturable: fine */ } };
    const move = (e: PointerEvent) => {
      if (!drag) return;
      const d = e.clientX - drag.x;
      drag.m = Math.max(drag.m, Math.abs(d));
      packs[sel].turn = packs[sel].ang = drag.t + d * 0.011;
    };
    const upEv = (e: PointerEvent) => {
      if (drag && drag.m < 6) {
        const b = el.getBoundingClientRect();
        ray.setFromCamera(new THREE.Vector2(((e.clientX - b.left) / b.width) * 2 - 1, 1 - ((e.clientY - b.top) / b.height) * 2), cam);
        const hit = ray.intersectObjects(packs.map((p) => p.body), true)[0];
        if (hit) {
          let o: THREE.Object3D | null = hit.object;
          while (o && o.userData.i === undefined) o = o.parent;
          if (o && o.userData.i !== sel) latest.current.onPick(o.userData.i);
        }
      }
      drag = null;
      latest.current.onBack(isBack());
    };
    const cancel = () => { drag = null; };
    el.addEventListener('pointerdown', down);
    el.addEventListener('pointermove', move);
    el.addEventListener('pointerup', upEv);
    el.addEventListener('pointercancel', cancel);

    const resize = new ResizeObserver(size);
    resize.observe(view);
    const seen = new IntersectionObserver(([e]) => { visible = e.isIntersecting; start(); });
    seen.observe(view);
    // The GPU dropped the context (a phone often does when the tab goes to the background): ask for it back and
    // wait; only if it doesn't come back (in RESTORE_MS after the tab is visible again) the still label shows
    let giveUp: ReturnType<typeof setTimeout> | null = null;
    const startWaiting = () => { if (giveUp === null) giveUp = setTimeout(() => latest.current.onFail(), RESTORE_MS); };
    const lost = (e: Event) => {
      e.preventDefault();
      if (document.visibilityState === 'visible') startWaiting();
      else document.addEventListener('visibilitychange', startWaiting, { once: true });
    };
    const restored = () => { if (giveUp !== null) clearTimeout(giveUp); giveUp = null; document.removeEventListener('visibilitychange', startWaiting); bakeLight(); compose(); };
    el.addEventListener('webglcontextlost', lost);
    el.addEventListener('webglcontextrestored', restored);

    size();
    redraw(latest.current.art);
    api.current = { redraw, setStep: (s) => { setStep(s); start(); }, pick: (i) => { pick(i); start(); }, setBack: (b) => { setBack(b); start(); } };
    start();

    return () => {
      api.current = null;
      cancelAnimationFrame(raf);
      resize.disconnect(); seen.disconnect();
      el.removeEventListener('pointerdown', down); el.removeEventListener('pointermove', move);
      el.removeEventListener('pointerup', upEv); el.removeEventListener('pointercancel', cancel);
      el.removeEventListener('webglcontextlost', lost); el.removeEventListener('webglcontextrestored', restored);
      document.removeEventListener('visibilitychange', startWaiting);
      if (giveUp !== null) clearTimeout(giveUp);
      const seenG = new Set<THREE.BufferGeometry>(), seenM = new Set<THREE.Material>();
      scene.traverse((o) => {
        if (o instanceof THREE.Mesh) {
          seenG.add(o.geometry);
          (Array.isArray(o.material) ? o.material : [o.material]).forEach((m) => seenM.add(m));
        }
      });
      seenG.forEach((g) => g.dispose()); seenM.forEach((m) => m.dispose());
      room.traverse((o) => { if (o instanceof THREE.Mesh) { o.geometry.dispose(); (o.material as THREE.Material).dispose(); } });
      packs.forEach((p) => p.tex.dispose()); shadow.dispose(); envRT?.dispose();
      R.dispose();
      R.forceContextLoss(); // free the browser's WebGL context now, not at some later garbage collection
      el.remove();
    };
  }, []);

  // The label follows the brand, product, colour, logo and the fonts
  useEffect(() => { api.current?.redraw(art); }, [art]);
  useEffect(() => { api.current?.setStep(step); }, [step]);
  useEffect(() => { api.current?.pick(sel); }, [sel]);
  useEffect(() => { api.current?.setBack(back); }, [back]);

  return <div ref={host} className="absolute inset-0" />;
}
