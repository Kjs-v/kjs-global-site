'use client';
// Private label: the pack with the visitor's label, in 3D (three.js, pinned in package.json). Loaded only in the
// browser and only on /private-label (LabelDemo imports it with dynamic(..., { ssr: false })).
// It turns slowly (not with "reduce motion"), can be dragged round, stops drawing while scrolled out of view, and
// frees its GPU memory when the page is left.
import { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { brandText, drawLabel, type Shape } from './label-art';
import type { LABEL_COLORS } from './label-art';

// How long a lost GPU context may take to come back before the still label shows
const RESTORE_MS = 3000;

type Props = { brand: string; color: (typeof LABEL_COLORS)[number]; shape: Shape; product: string; onFail: () => void };

/** texture: the label round a jar or tin; face: the label sized for a pouch face (its own proportions, not squashed) */
function packMesh(shape: Shape, texture: THREE.Texture, face: THREE.Texture): THREE.Group {
  const group = new THREE.Group();
  const labelMat = new THREE.MeshStandardMaterial({ map: shape === 'pouch' ? face : texture, roughness: 0.55 });
  const plain = new THREE.MeshStandardMaterial({ color: shape === 'tin' ? 0xb9bcc2 : 0xf4f1ea, metalness: shape === 'tin' ? 0.7 : 0, roughness: 0.35 });
  if (shape === 'pouch') {
    // A flat pouch: the label on the front and back, plain edges
    const body = new THREE.Mesh(new THREE.BoxGeometry(1.7, 2.2, 0.35), [plain, plain, plain, plain, labelMat, labelMat]);
    group.add(body);
  } else {
    const r = shape === 'tin' ? 1.05 : 0.95, h = shape === 'tin' ? 1.35 : 1.7;
    // The side carries the label; the top and bottom are plain (cylinder material groups: side, top, bottom)
    group.add(new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 64, 1, true), labelMat));
    const cap = new THREE.Mesh(new THREE.CylinderGeometry(r * (shape === 'jar' ? 1.04 : 1), r, shape === 'jar' ? 0.3 : 0.06, 64), plain);
    cap.position.y = h / 2 + (shape === 'jar' ? 0.15 : 0.03);
    const base = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.06, 64), plain);
    base.position.y = -h / 2 - 0.03;
    group.add(cap, base);
  }
  return group;
}

export default function LabelDemo3D({ brand, color, shape, product, onFail }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const labelCanvas = useRef<HTMLCanvasElement | null>(null);
  const faceCanvas = useRef<HTMLCanvasElement | null>(null);
  const texture = useRef<THREE.CanvasTexture | null>(null);
  const faceTexture = useRef<THREE.CanvasTexture | null>(null);
  const rebuild = useRef<((s: Shape) => void) | null>(null);

  // The scene: built once, torn down on leaving
  useEffect(() => {
    const host = box.current;
    if (!host) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      onFail(); // no WebGL: LabelDemo shows the still label instead
      return;
    }
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    host.appendChild(renderer.domElement);
    renderer.domElement.setAttribute('aria-hidden', 'true');

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 50);
    camera.position.set(0, 0.4, 6.2);
    scene.add(new THREE.AmbientLight(0xffffff, 1.1));
    const key = new THREE.DirectionalLight(0xffffff, 1.6);
    key.position.set(3, 4, 5);
    scene.add(key);

    const canvas = document.createElement('canvas');
    canvas.width = 1024; canvas.height = 512;
    labelCanvas.current = canvas;
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
    texture.current = tex;
    // The pouch face: 1.7 × 2.2 in the scene, so a canvas of the same proportions
    const fc = document.createElement('canvas');
    fc.width = 512; fc.height = 664;
    faceCanvas.current = fc;
    const faceTex = new THREE.CanvasTexture(fc);
    faceTex.colorSpace = THREE.SRGBColorSpace;
    faceTexture.current = faceTex;

    let pack = packMesh(shape, tex, faceTex);
    scene.add(pack);
    const disposePack = (g: THREE.Group) => g.traverse((o) => {
      if (o instanceof THREE.Mesh) {
        o.geometry.dispose();
        (Array.isArray(o.material) ? o.material : [o.material]).forEach((m) => m.dispose());
      }
    });
    rebuild.current = (s) => { scene.remove(pack); disposePack(pack); pack = packMesh(s, tex, faceTex); scene.add(pack); };

    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    // Start with the label's middle facing you: on a cylinder the texture's middle is at the back (u 0.5 = angle π);
    // a pouch has the label on both faces, so π shows it too
    let angle = Math.PI, drag: number | null = null, visible = true, frame = 0;
    const size = () => {
      const w = host.clientWidth || 1, h = host.clientHeight || 1;
      renderer.setSize(w, h, false);
      renderer.domElement.style.width = '100%'; renderer.domElement.style.height = '100%';
      camera.aspect = w / h; camera.updateProjectionMatrix();
    };
    size();
    const tick = () => {
      frame = requestAnimationFrame(tick);
      if (!visible) return;
      if (!still && drag === null) angle += 0.006;
      pack.rotation.y = angle;
      renderer.render(scene, camera);
    };
    tick();

    const resize = new ResizeObserver(size);
    resize.observe(host);
    const seen = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
    seen.observe(host);
    const down = (e: PointerEvent) => { drag = e.clientX; host.setPointerCapture(e.pointerId); };
    const move = (e: PointerEvent) => { if (drag === null) return; angle += (e.clientX - drag) * 0.01; drag = e.clientX; };
    const up = () => { drag = null; };
    host.addEventListener('pointerdown', down);
    host.addEventListener('pointermove', move);
    host.addEventListener('pointerup', up);
    host.addEventListener('pointercancel', up);
    // The GPU dropped the context (a phone often does when the tab goes to the background): ask for it back and
    // wait; only if it doesn't come back (in RESTORE_MS after the tab is visible again) the still label shows
    let giveUp: ReturnType<typeof setTimeout> | null = null;
    const startWaiting = () => { if (giveUp === null) giveUp = setTimeout(onFail, RESTORE_MS); };
    const lost = (e: Event) => {
      e.preventDefault();
      if (document.visibilityState === 'visible') startWaiting();
      else document.addEventListener('visibilitychange', startWaiting, { once: true });
    };
    const restored = () => { if (giveUp !== null) clearTimeout(giveUp); giveUp = null; document.removeEventListener('visibilitychange', startWaiting); };
    renderer.domElement.addEventListener('webglcontextlost', lost);
    renderer.domElement.addEventListener('webglcontextrestored', restored);

    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect(); seen.disconnect();
      host.removeEventListener('pointerdown', down); host.removeEventListener('pointermove', move);
      host.removeEventListener('pointerup', up); host.removeEventListener('pointercancel', up);
      renderer.domElement.removeEventListener('webglcontextlost', lost);
      renderer.domElement.removeEventListener('webglcontextrestored', restored);
      document.removeEventListener('visibilitychange', startWaiting);
      if (giveUp !== null) clearTimeout(giveUp);
      disposePack(pack); tex.dispose(); faceTex.dispose(); renderer.dispose();
      renderer.forceContextLoss(); // free the browser's WebGL context now, not at some later garbage collection
      renderer.domElement.remove();
      texture.current = null; faceTexture.current = null; rebuild.current = null;
    };
    // Built once: the label and shape change through the effects below, not by rebuilding the scene
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // The label follows the brand name and colour
  useEffect(() => {
    const ctx = labelCanvas.current?.getContext('2d'), fctx = faceCanvas.current?.getContext('2d');
    if (ctx && texture.current) { drawLabel(ctx, brand, color, product, 'wrap'); texture.current.needsUpdate = true; }
    if (fctx && faceTexture.current) { drawLabel(fctx, brand, color, product, 'face'); faceTexture.current.needsUpdate = true; }
  }, [brand, color, product]);

  // The pack follows the shape
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    rebuild.current?.(shape);
  }, [shape]);

  // A picture for screen readers (the canvas itself is hidden from them), like the still label without WebGL
  return <div ref={box} role="img" aria-label={`Your label: ${brandText(brand)}, on a ${shape}`} className="h-full w-full cursor-grab touch-pan-y active:cursor-grabbing" />;
}
