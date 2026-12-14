// Which page numbers to show: always the first and last, and the pages next to the current one.
// '…' stands for a gap. 7 pages or fewer: every number.
export function pageNumbers(current: number, last: number): (number | '…')[] {
  if (last <= 7) return Array.from({ length: last }, (_, i) => i + 1);
  const near = [1, current - 1, current, current + 1, last].filter((n) => n >= 1 && n <= last);
  const shown = [...new Set(near)].sort((a, b) => a - b);
  const out: (number | '…')[] = [];
  shown.forEach((n, i) => {
    if (i > 0 && n - shown[i - 1] > 1) out.push(n - shown[i - 1] === 2 ? n - 1 : '…');
    out.push(n);
  });
  return out;
}
