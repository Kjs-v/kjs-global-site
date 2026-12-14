'use client';
// A person's round icon: their initials on their own colour, with a status dot when we know it.
// (Staff have no photos yet; when they do, this is the one place to show them.)
import { avatarColour, initials, PRESENCE_DOT, PRESENCE_LABEL, type Presence } from './people';

const SIZES = { sm: 'h-6 w-6 text-[10px]', md: 'h-9 w-9 text-xs', lg: 'h-10 w-10 text-sm' } as const;
const DOTS = { sm: 'h-2 w-2', md: 'h-3 w-3', lg: 'h-3 w-3' } as const;

export default function Avatar({ id, name, presence, size = 'md' }: {
  id: number; name: string; presence?: Presence; size?: keyof typeof SIZES;
}) {
  return (
    <span className="relative inline-flex shrink-0" title={presence ? `${name}: ${PRESENCE_LABEL[presence]}` : name}>
      <span aria-hidden className={`inline-flex items-center justify-center rounded-full font-bold text-white ${SIZES[size]} ${avatarColour(id)}`}>
        {initials(name)}
      </span>
      {presence && (
        <span className={`absolute -bottom-0.5 -right-0.5 rounded-full ring-2 ring-white ${DOTS[size]} ${PRESENCE_DOT[presence]}`}>
          <span className="sr-only">{PRESENCE_LABEL[presence]}</span>
        </span>
      )}
    </span>
  );
}

/** The icon of a whole chat: the other person for a DM, "#" for a channel, the group mark for a group chat. */
export function ChatIcon({ kind, title, dmUser, presence }: {
  kind: 'channel' | 'group' | 'dm' | 'bot'; title: string; dmUser: { id: number; name: string } | null; presence?: Presence;
}) {
  if (kind === 'dm' && dmUser) return <Avatar id={dmUser.id} name={dmUser.name} presence={presence} />;
  return (
    <span aria-hidden className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-stone-200 text-sm font-bold text-slate-600" title={title}>
      {kind === 'channel' ? '#' : kind === 'bot' ? '🤖' : '👥'}
    </span>
  );
}
