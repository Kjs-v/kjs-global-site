// What a buyer sees when a public page can't be shown (CR4): a short message, "Try again" (when it may help)
// and our phone, WhatsApp and email, so a buyer who hits an error can still reach sales.
// Used by error.tsx and global-error.tsx (the website's 404 has its own look, with the same HelpLine). Plain links (<a>), not next/link: after a crash
// a full page load is the safest way back.
import HelpLine from './HelpLine';

export default function ErrorPanel({ title, text, onRetry }: { title: string; text: string; onRetry?: () => void }) {
  return (
    <div className="mx-auto max-w-2xl px-4 py-16 text-center">
      <h1 className="text-2xl font-bold">{title}</h1>
      <p className="mt-3 text-slate-600">{text}</p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        {onRetry && <button onClick={onRetry} className="btn-dark">Try again</button>}
        {/* eslint-disable-next-line @next/next/no-html-link-for-pages -- on purpose: a full page load after a crash (see top) */}
        <a href="/" className="btn-ghost">Go to the home page</a>
      </div>
      <HelpLine className="mt-8 text-sm text-slate-600" />
    </div>
  );
}
