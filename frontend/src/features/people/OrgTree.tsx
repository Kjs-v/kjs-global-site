'use client';
// Employee tree and Department tree: columns of boxes. Click a box to open the people under it in the next column;
// click it again to close. The count badge says how many are directly under it.
import { useState } from 'react';
import type { PersonRow } from './api';
import { childrenOf, columns } from './hierarchy';
import { Avatar, tone } from './parts';

type Node = { id: number; name: string; sub: string; dept: string | null; person?: PersonRow; kids: Node[] };

function personNode(p: PersonRow, kids: Map<number | null, PersonRow[]>, seen: Set<number> = new Set()): Node {
  const next = new Set(seen).add(p.id); // an old loop can't make this endless
  return { id: p.id, name: p.name, sub: p.job_title || (p.department ?? ''), dept: p.department, person: p,
           kids: (kids.get(p.id) ?? []).filter((k) => !next.has(k.id)).map((k) => personNode(k, kids, next)) };
}

export function employeeRoots(people: PersonRow[]): Node[] {
  const kids = childrenOf(people);
  return (kids.get(null) ?? []).map((p) => personNode(p, kids));
}

export function departmentRoots(people: PersonRow[], departments: string[]): Node[] {
  const used = departments.filter((d) => people.some((p) => p.department === d));
  const depts: Node[] = used.map((d, i) => {
    const inIt = people.filter((p) => p.department === d).sort((a, b) => a.name.localeCompare(b.name));
    const ids = new Set(inIt.map((p) => p.id));
    const head = inIt.find((p) => p.manager_id === null || !ids.has(p.manager_id)); // the one not under anyone in it
    return { id: -(i + 2), name: d, sub: `Head: ${head?.name ?? '—'}`, dept: d,
             kids: inIt.map((p) => ({ id: p.id, name: p.name, sub: p.job_title, dept: d, person: p, kids: [] })) };
  });
  return [{ id: -1, name: 'KJS India', sub: `Company · ${used.length} departments`, dept: null, kids: depts }];
}

export default function OrgTree({ roots, departments }: { roots: Node[]; departments: string[] }) {
  const [path, setPath] = useState<number[]>(roots.length === 1 ? [roots[0].id] : []);
  const cols = columns(roots, (n) => n.kids, path);
  if (!roots.length) return <p className="p-8 text-center text-sm text-slate-500">No one is in the hierarchy yet.</p>;
  return (
    <div className="overflow-x-auto p-5">
      <div className="flex min-w-max items-start gap-10">
        {cols.map((col, depth) => (
          <div key={depth} className="flex flex-col gap-3">
            {col.map((n) => {
              const on = path[depth] === n.id;
              return (
                <button key={n.id} type="button" aria-expanded={n.kids.length ? on : undefined}
                  onClick={() => setPath([...path.slice(0, depth), ...(on ? [] : [n.id])])}
                  className={`flex h-[58px] w-[248px] items-center gap-2.5 rounded-xl border px-3 text-left shadow-xs transition ${on ? 'border-blue-500 bg-blue-50 ring-4 ring-blue-500/15' : 'border-slate-200 bg-white hover:border-slate-300'}`}>
                  <Avatar name={n.name} toneClass={tone(n.dept, departments)} size="h-9 w-9 text-xs" dot={n.person?.state} />
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="truncate text-[13px] font-semibold text-slate-900">{n.name}</span>
                    <span className="truncate text-[11px] text-slate-500">{n.sub}</span>
                  </span>
                  {n.kids.length > 0 && (
                    <span className={`flex h-[22px] min-w-[26px] items-center justify-center rounded-md px-1.5 text-[11px] font-bold ${on ? 'bg-blue-600 text-white' : 'border border-slate-300 text-slate-700'}`}>
                      {n.kids.length}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}
