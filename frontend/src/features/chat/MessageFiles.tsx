'use client';
// The files of one message: pictures inside the chat (click = full size in a new tab), other files as a card with
// Open and Download. The bytes come from /files/{id}/view and /download: only people in the chat may open them.
import { downloadUrl, viewUrl } from '@/shared/lib/preview';
import { isPicture, sizeText, type ChatFile } from './files';

export default function MessageFiles({ files }: { files: ChatFile[] }) {
  if (files.length === 0) return null;
  const pictures = files.filter(isPicture);
  const others = files.filter((f) => !isPicture(f));
  return (
    <div className="space-y-1.5 py-1">
      {pictures.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {pictures.map((f) => (
            <a key={f.id} href={viewUrl(f.id)} target="_blank" rel="noopener noreferrer" title={f.name} className="block overflow-hidden rounded-lg border bg-stone-50">
              {/* eslint-disable-next-line @next/next/no-img-element -- our own API, signed-in only: not for next/image */}
              <img src={viewUrl(f.id)} alt={f.name} loading="lazy" className="max-h-56 max-w-[16rem] object-cover" />
            </a>
          ))}
        </div>
      )}
      {others.map((f) => (
        <div key={f.id} className="flex max-w-sm items-center gap-3 rounded-lg border bg-white px-3 py-2">
          <span aria-hidden className="text-xl">📄</span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium text-slate-800">{f.name}</span>
            <span className="text-xs text-slate-400">{sizeText(f.size)}</span>
          </span>
          <a href={viewUrl(f.id)} target="_blank" rel="noopener noreferrer" className="text-xs font-semibold text-amber-700 hover:underline">Open</a>
          <a href={downloadUrl(f.id)} className="text-xs font-semibold text-amber-700 hover:underline">Download</a>
        </div>
      ))}
    </div>
  );
}
