// The attendance page's views: the four of the ••• menu and the four sections of the bottom bar. The open view is
// kept in the page's address (?view=leaves), so a reload and the phone's back button work; a view that is not
// the week list gets a × back to it (shared/ui/CloseBar).

export type ActiveNav = 'list' | 'tabular' | 'calendar' | 'overtime' | 'leaves' | 'regularization' | 'reports' | 'shifts';

/** Each view's name: the ••• menu, the bottom bar and the × bar's title all use these. */
export const VIEW_TITLES: Record<ActiveNav, string> = {
  list: 'List View',
  tabular: 'Tabular View',
  calendar: 'Calendar View',
  overtime: 'Overtime View',
  leaves: 'Leave Applications',
  regularization: 'Regularization',
  reports: 'Reports',
  shifts: 'Shift Schedule',
};

/** The view named in ?view=; missing, unknown or odd values (an old link, a typo) open the week list. */
export function parseView(value: string | null | undefined): ActiveNav {
  return value != null && Object.prototype.hasOwnProperty.call(VIEW_TITLES, value) ? (value as ActiveNav) : 'list';
}

/** The page's address for a view: the week list has no ?view=, every other view sets it. The address's other values
 *  (`search`: ?from=, a date) are kept. */
export function viewHref(here: string, view: ActiveNav, search = ''): string {
  const q = new URLSearchParams(search);
  if (view === 'list') q.delete('view');
  else q.set('view', view);
  const rest = q.toString();
  return rest ? `${here}?${rest}` : here;
}
