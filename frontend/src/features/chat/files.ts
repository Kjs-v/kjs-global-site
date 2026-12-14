// KJS Chat: small helpers for files in messages (no React, so they are unit-tested in tests/notices.test.mjs).
export type ChatFile = { id: number; name: string; content_type: string; size: number };

// Shown inside the chat as a picture. HEIC (iPhone) isn't: most browsers can't show it.
const PICTURES = new Set(['image/png', 'image/jpeg', 'image/webp', 'image/gif']);
export const isPicture = (f: { content_type: string }) => PICTURES.has(f.content_type);

/** 532 -> "532 B", 14_500 -> "14 KB", 2_400_000 -> "2.3 MB". */
export function sizeText(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** The chat list's line for a message with only files: "📎 photo.png", "📎 3 files". */
export const filesText = (count: number, firstName?: string) =>
  count === 1 && firstName ? `📎 ${firstName}` : `📎 ${count} file${count === 1 ? '' : 's'}`;

// The file's links: viewUrl / downloadUrl in shared/lib/preview.ts
