// A KJS Bot message's "Open" link: only a page of this portal ("/employee/...", "/admin/..."), never another site
// or a "javascript:" link, whatever the notification held. The server already blanks links the reader can't open.
export function portalLink(link: string | undefined | null): boolean {
  return !!link && link.startsWith('/') && !link.startsWith('//') && !link.includes('\\');
}
