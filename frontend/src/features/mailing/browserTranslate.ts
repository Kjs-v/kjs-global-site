// Free translation with Chrome's built-in translator (Chrome 138+ on a computer). It runs on the PC itself:
// no key, no cost, and the text never leaves the computer. The first time per language Chrome downloads
// a language pack. Used when the server has no ANTHROPIC_API_KEY (then the server translation is used).

type Availability = "unavailable" | "downloadable" | "downloading" | "available";
type Pair = { sourceLanguage: string; targetLanguage: string };
type ChromeTranslator = { translate(text: string): Promise<string> };
type TranslatorApi = {
  availability(pair: Pair): Promise<Availability>;
  create(options: Pair & { monitor?: (m: EventTarget) => void }): Promise<ChromeTranslator>;
};

function chromeApi(): TranslatorApi | null {
  if (typeof globalThis === "undefined") return null;
  return (globalThis as unknown as { Translator?: TranslatorApi }).Translator ?? null;
}

export function browserCanTranslate(): boolean {
  return chromeApi() !== null;
}

/** Which of these language codes Chrome can translate English into on this computer. */
export async function chromeLanguages(codes: string[]): Promise<Set<string>> {
  const t = chromeApi();
  const ok = new Set<string>();
  if (!t) return ok;
  await Promise.all(codes.map(async (code) => {
    if (code === "en") return;
    try {
      if ((await t.availability({ sourceLanguage: "en", targetLanguage: code })) !== "unavailable") ok.add(code);
    } catch { /* this code isn't known to Chrome */ }
  }));
  return ok;
}

const cache = new Map<string, ChromeTranslator>();

async function translatorFor(code: string, onProgress: (pct: number) => void): Promise<ChromeTranslator> {
  const t = chromeApi();
  if (!t) throw new Error("Translation works in Chrome (version 138 or newer) on a computer.");
  const have = cache.get(code);
  if (have) return have;
  let made: ChromeTranslator;
  try {
    made = await t.create({
      sourceLanguage: "en", targetLanguage: code,
      monitor(m) {
        m.addEventListener("downloadprogress", (e) => onProgress(Math.round(((e as Event & { loaded: number }).loaded ?? 0) * 100)));
      },
    });
  } catch {
    throw new Error("Chrome couldn't get this language ready. Check your internet, or your company's Chrome settings may block the translator.");
  }
  cache.set(code, made);
  return made;
}

const PLACEHOLDER = /\{\{(?:name|company)\}\}/g;
const IS_PLACEHOLDER = /^\{\{(?:name|company)\}\}$/;

/** Translates one piece of text but keeps {{name}} / {{company}} and the spaces around it exactly. */
async function translateText(tr: ChromeTranslator, text: string): Promise<string> {
  const lead = text.match(/^\s*/)![0];
  const trail = text.match(/\s*$/)![0];
  const core = text.trim();
  if (!core || !/\p{L}/u.test(core)) return text; // nothing to translate (numbers, symbols, empty)
  const want = (core.match(PLACEHOLDER) ?? []).join("|");
  let out = await tr.translate(core);
  if ((out.match(PLACEHOLDER) ?? []).join("|") !== want) {
    // the translator changed a placeholder: translate the words between them one by one instead
    const parts = core.split(/(\{\{(?:name|company)\}\})/);
    out = "";
    for (const p of parts) out += IS_PLACEHOLDER.test(p) || !p.trim() ? p : await translateText(tr, p);
  }
  return lead + out + trail;
}

/**
 * Translates the subject and the email HTML from English. Only the words change: tags, buttons, photos,
 * links, {{name}} and {{company}} stay as they are.
 */
export async function translateEmail(code: string, subject: string, html: string,
                                     onProgress: (pct: number) => void): Promise<{ subject: string; body_html: string }> {
  const tr = await translatorFor(code, onProgress);
  const box = document.createElement("template");
  box.innerHTML = html;
  const walker = document.createTreeWalker(box.content, NodeFilter.SHOW_TEXT);
  const nodes: Text[] = [];
  for (let n = walker.nextNode(); n; n = walker.nextNode()) nodes.push(n as Text);
  for (const node of nodes) node.data = await translateText(tr, node.data);
  return { subject: await translateText(tr, subject), body_html: box.innerHTML };
}
