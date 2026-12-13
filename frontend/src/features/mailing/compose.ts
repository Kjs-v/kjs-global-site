// Pure helpers of the Write tab (no React): the starting text, escaping, {{name}}/{{company}}, address lists and
// which attachments go inside the email.
import type { Attachment } from "./api";

export const TEMPLATE =
  "Dear {{name}},<br><br>Our new catalogue is ready. Please see the attached PDF and reply to this email " +
  'if you would like prices.<br><br><a class="mbtn" href="https://kjsindia.com">View catalogue</a>';
export const SHOW_COMPANIES = 4;

export function esc(s: string) {
  return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);
}
export function fill(html: string, name: string, company: string, escape = true) {
  const e = escape ? esc : (s: string) => s;
  return html.replaceAll("{{name}}", e(name || "Customer")).replaceAll("{{company}}", e(company || ""));
}
export function addrs(text: string) {
  return text.split(/[,;\s]+/).map((s) => s.trim().toLowerCase()).filter(Boolean);
}

/** Attachments: inside the email until the size cap (bytes), then as download links. */
export function placeFiles(files: Attachment[], cap: number) {
  return files.reduce<(Attachment & { inside: boolean })[]>((out, f) => {
    const used = out.filter((x) => x.inside).reduce((a, x) => a + x.size, 0);
    return [...out, { ...f, inside: used + f.size <= cap }];
  }, []);
}
