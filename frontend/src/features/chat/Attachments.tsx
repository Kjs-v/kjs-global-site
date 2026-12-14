'use client';
// Files waiting to be sent with the next message. Each one uploads at once as my draft in this chat (POST /files,
// owner "chat_draft", id "<chat>.<me>": only I can open it until it is sent), so Send only has to name them;
// size and type rules are the server's (config/storage.ini).
import { useCallback, useState } from 'react';
import { upload, type StoredFile } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { sizeText } from './files';

type Pending = { key: string; name: string; size: number; state: 'uploading' | 'ready' | 'failed'; id?: number; error?: string };
let nextKey = 0;

export function useAttachments(chatId: number, meId: number) {
  const [items, setItems] = useState<Pending[]>([]);
  const patch = (key: string, change: Partial<Pending>) => setItems((all) => all.map((p) => (p.key === key ? { ...p, ...change } : p)));

  const add = useCallback((files: File[]) => {
    for (const file of files) {
      const key = `f${++nextKey}`;
      setItems((all) => [...all, { key, name: file.name, size: file.size, state: 'uploading' }]);
      const form = new FormData();
      form.append('owner_type', 'chat_draft');
      form.append('owner_id', `${chatId}.${meId}`);
      form.append('file', file);
      upload<StoredFile>('/files', form)
        .then((f) => patch(key, { state: 'ready', id: f.id }))
        .catch((e) => patch(key, { state: 'failed', error: errorText(e, 'Could not upload.') }));
    }
  }, [chatId, meId]);

  const remove = (key: string) => setItems((all) => all.filter((p) => p.key !== key));
  // Only the files that were sent: one added while the message was on its way stays for the next one
  const sent = (ids: number[]) => setItems((all) => all.filter((p) => p.id === undefined || !ids.includes(p.id)));
  const ids = items.filter((p) => p.state === 'ready').map((p) => p.id!);
  const uploading = items.some((p) => p.state === 'uploading');
  return { items, add, remove, sent, ids, uploading };
}

export function AttachmentChips({ items, onRemove }: { items: Pending[]; onRemove: (key: string) => void }) {
  if (items.length === 0) return null;
  return (
    <ul className="flex flex-wrap gap-1.5 pb-2" aria-label="Files to send">
      {items.map((p) => (
        <li key={p.key} title={p.error ?? p.name}
          className={`flex max-w-[14rem] items-center gap-1.5 rounded-lg border px-2 py-1 text-xs ${p.state === 'failed' ? 'border-red-300 bg-red-50 text-red-700' : 'bg-stone-50 text-slate-700'}`}>
          <span aria-hidden>{p.state === 'uploading' ? '⏳' : p.state === 'failed' ? '⚠️' : '📎'}</span>
          <span className="min-w-0 flex-1 truncate">{p.name}</span>
          <span className="shrink-0 text-slate-400">{p.state === 'failed' ? 'failed' : sizeText(p.size)}</span>
          <button type="button" aria-label={`Remove ${p.name}`} onClick={() => onRemove(p.key)} className="shrink-0 text-slate-400 hover:text-red-600">✕</button>
        </li>
      ))}
    </ul>
  );
}
