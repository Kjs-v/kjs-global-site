"use client";

import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import {
  api, draftKey, size, type Attachment, type CompanyCount, type Customer, type Me, type Selection,
} from "./api";
import { cx, Icon } from "./ui";
import { browserCanTranslate, chromeLanguages, detectLanguage, translateEmail } from "./browserTranslate";
import type { Toast } from "./MailApp";

const TEMPLATE =
  "Dear {{name}},<br><br>Our new catalogue is ready. Please see the attached PDF and reply to this email " +
  'if you would like prices.<br><br><a class="mbtn" href="https://kjsindia.com">View catalogue</a>';
// [code, English name (saved with the send), button label]
const QUICK_LANGS = [["en", "English", "English"], ["hi", "Hindi", "हिन्दी"], ["mr", "Marathi", "मराठी"], ["ar", "Arabic", "العربية"], ["fr", "French", "Français"]];
const ALL_CODES = ("af am ar as az be bg bn bs ca cs cy da de el en es et eu fa fi fil fr ga gl gu he hi hr hu hy id is it " +
  "ja jv ka kk km kn ko ky lo lt lv mk ml mn mr ms mt my ne nl no or pa pl ps pt ro ru si sk sl so sq sr sv sw ta te " +
  "th tk tr uk ur uz vi xh yo zh zu").split(" ");
// Only the languages Chrome's built-in translator knows: asking about others prints a console warning each.
const CHROME_CODES = ("ar bg bn cs da de el es fi fr he hi hr hu id it ja kn ko lt mr nl no pl pt ro ru sk sl sv ta te " +
  "th tr uk vi zh").split(" ");
const SHOW_COMPANIES = 4;
const noSubscribe = () => () => {};
type Lang = { code: string; name: string; label: string };

function esc(s: string) {
  return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);
}
function fill(html: string, name: string, company: string, escape = true) {
  const e = escape ? esc : (s: string) => s;
  return html.replaceAll("{{name}}", e(name || "Customer")).replaceAll("{{company}}", e(company || ""));
}
function addrs(text: string) {
  return text.split(/[,;\s]+/).map((s) => s.trim().toLowerCase()).filter(Boolean);
}

type Props = {
  me: Me; selection: Selection; setSelection: (s: Selection) => void; custVersion: number;
  toast: Toast; goCustomers: () => void; onSent: () => void;
};

export default function WriteTab({ me, selection, setSelection, custVersion, toast, goCustomers, onSent }: Props) {
  const editor = useRef<HTMLDivElement>(null);
  const [subject, setSubject] = useState("Our new catalogue is here");
  const [body, setBody] = useState(TEMPLATE);
  const [companies, setCompanies] = useState<CompanyCount[]>([]);
  const [sample, setSample] = useState<Customer[]>([]);
  const [previewId, setPreviewId] = useState<number | null>(null);
  const [showAllCo, setShowAllCo] = useState(false);
  const [cc, setCc] = useState<string | null>(null);
  const [bcc, setBcc] = useState<string | null>(null);
  const [lang, setLang] = useState("English");
  const [langSearch, setLangSearch] = useState("");
  const [chromeCodes, setChromeCodes] = useState<Set<string> | null>(null); // languages Chrome can do here
  const [progress, setProgress] = useState<number | null>(null);            // language pack download, %
  const [original, setOriginal] = useState<{ subject: string; body: string } | null>(null);
  const [busy, setBusy] = useState<"" | "translate" | "test" | "send">("");
  const [files, setFiles] = useState<Attachment[]>([]);
  const [uploading, setUploading] = useState(0);
  const [over, setOver] = useState(false);
  const [btnForm, setBtnForm] = useState(false);
  const [btnText, setBtnText] = useState("");
  const [btnUrl, setBtnUrl] = useState("");
  const [confirm, setConfirm] = useState(false);
  const fileIn = useRef<HTMLInputElement>(null);
  const photoIn = useRef<HTMLInputElement>(null);

  // draft: keep what was written if the page is closed by accident
  useEffect(() => {
    try {
      const d = JSON.parse(localStorage.getItem(draftKey(me.email)) || "null");
      // localStorage exists only in the browser, so the draft can only be read after the first render
      /* eslint-disable react-hooks/set-state-in-effect */
      if (d?.body) {
        setSubject(d.subject ?? ""); setBody(d.body);
        // a translated draft also brings back its language, and the English text when it was kept
        if (typeof d.lang === "string" && d.lang) setLang(d.lang);
        if (d.original?.body) setOriginal(d.original);
      }
      /* eslint-enable react-hooks/set-state-in-effect */
    } catch { /* ignore a broken draft */ }
  }, [me.email]);
  useEffect(() => {
    if (editor.current && editor.current.innerHTML !== body) editor.current.innerHTML = body;
  }, [body]);
  useEffect(() => {
    const t = setTimeout(() => localStorage.setItem(draftKey(me.email), JSON.stringify({ subject, body, lang, original })), 500);
    return () => clearTimeout(t);
  }, [subject, body, lang, original, me.email]);

  useEffect(() => {
    api.get<CompanyCount[]>("/customers/companies").then(setCompanies).catch(() => null);
    api.get<{ items: Customer[] }>("/customers?limit=50").then((r) => setSample(r.items)).catch(() => null);
  }, [custVersion]);

  const languages = useMemo<Lang[]>(() => {
    let en: Intl.DisplayNames | null = null;
    try { en = new Intl.DisplayNames(["en"], { type: "language" }); } catch { /* old browser */ }
    return ALL_CODES.map((code) => {
      let name = code, own = "";
      try { name = en?.of(code) ?? code; } catch { /* skip */ }
      try { own = new Intl.DisplayNames([code], { type: "language" }).of(code) ?? ""; } catch { /* skip */ }
      return { code, name, label: own && own !== name ? `${name} (${own})` : name };
    }).sort((a, b) => a.label.localeCompare(b.label));
  }, []);

  // Translation: the server (Claude) when it has a key, otherwise Chrome's free built-in translator.
  const chromeOk = useSyncExternalStore(noSubscribe, browserCanTranslate, () => false);
  const viaChrome = !me.translate && chromeOk;
  useEffect(() => {
    if (viaChrome) chromeLanguages(CHROME_CODES).then(setChromeCodes).catch(() => setChromeCodes(new Set()));
  }, [viaChrome]);
  const canDo = (code: string) => code === "en" || me.translate || !chromeCodes || chromeCodes.has(code);
  const searchList = viaChrome && chromeCodes ? languages.filter((l) => chromeCodes.has(l.code)) : languages;
  function findLang(text: string): Lang | null {
    const t = text.trim().toLowerCase();
    return languages.find((l) => l.label.toLowerCase() === t || l.name.toLowerCase() === t || l.code === t) ?? null;
  }

  // --- who gets it
  const ex = new Set(selection.excludeCompanies);
  const picked = companies.filter((c) => !ex.has(c.company));
  const exIdsInPicked = selection.excludeIds.filter((x) => !ex.has(x.company)).length;
  const recipients = Math.max(0, picked.reduce((a, c) => a + c.count, 0) - exIdsInPicked);
  const shown = showAllCo ? picked : picked.slice(0, SHOW_COMPANIES);
  const ccList = addrs(cc ?? ""), bccList = addrs(bcc ?? "");
  const costEach = 1 + ccList.length + bccList.length;
  const room = Math.max(0, me.daily_limit - me.sent_today);
  const today = Math.min(recipients, Math.floor(room / costEach));

  const previewCustomer = sample.find((c) => c.id === previewId) ?? sample.find((c) => !ex.has(c.company)) ?? null;
  const pvName = previewCustomer?.name ?? "Asha", pvCompany = previewCustomer?.company ?? "Sunrise Traders";

  // --- attachments: inside the email until the size cap, then as download links
  const cap = me.limits.max_attach_mb * 1024 * 1024;
  const fileView = files.reduce<(Attachment & { inside: boolean })[]>((out, f) => {
    const used = out.filter((x) => x.inside).reduce((a, x) => a + x.size, 0);
    return [...out, { ...f, inside: used + f.size <= cap }];
  }, []);
  const running = fileView.filter((f) => f.inside).reduce((a, f) => a + f.size, 0);

  const readBody = () => setBody(editor.current?.innerHTML ?? "");
  // staff changed the text: from now on the text on screen is the one to keep, so the old English copy is dropped
  // (otherwise "Back to English" or another language would throw these changes away)
  const syncBody = () => { readBody(); setOriginal(null); };
  function exec(cmd: string, value?: string) {
    editor.current?.focus();
    document.execCommand(cmd, false, value);
    syncBody();
  }
  function insertHtml(html: string) { exec("insertHTML", html); }

  async function upload(list: FileList | File[]) {
    const blocked = new Set(me.limits.blocked_extensions);
    for (const f of Array.from(list)) {
      const ext = f.name.includes(".") ? f.name.split(".").pop()!.toLowerCase() : "";
      if (!ext || blocked.has(ext)) { toast("bad", `${f.name}: programs and scripts can't be sent by email.`); continue; }
      if (f.size > me.limits.max_upload_mb * 1024 * 1024) { toast("bad", `${f.name} is bigger than ${me.limits.max_upload_mb} MB.`); continue; }
      const fd = new FormData();
      fd.append("file", f);
      setUploading((n) => n + 1);
      try {
        const a = await api.post<Attachment>("/attachments", fd);
        setFiles((cur) => [...cur, a]);
      } catch (e) {
        toast("bad", (e as Error).message);
      } finally {
        setUploading((n) => n - 1);
      }
    }
  }

  async function addPhoto(f: File) {
    const fd = new FormData();
    fd.append("file", f);
    try {
      const a = await api.post<Attachment>("/attachments", fd);
      editor.current?.focus();
      insertHtml(`<img src="${esc(a.url)}" alt="${esc(a.filename)}">`);
    } catch (e) {
      toast("bad", (e as Error).message);
    }
  }

  async function doTranslate(target: string, code = "") {
    if (target === "English" && original) {
      // the English text was kept: put it back as it was
      setSubject(original.subject); setBody(original.body); setOriginal(null); setLang("English");
      return;
    }
    if (target === "English") code = "en";
    if (!me.translate && !code) { toast("warn", `Pick "${target}" from the list of languages.`); return; }
    setBusy("translate");
    try {
      const src = original ?? { subject, body };
      // which language the text is in now: English when the original is kept, otherwise Chrome checks it
      // (null when Chrome can't tell)
      let from = original ? "en" : await detectLanguage(subject, body);
      if (!original && from && from === code) { setLang(target); toast("ok", `The text is already in ${target}.`); return; }
      // Chrome's translator needs a source language: guess from the language picked last, else English
      if (!me.translate) from = from ?? findLang(lang)?.code ?? "en";
      const r = me.translate
        ? await api.post<{ subject: string; body_html: string }>("/translate",
            { subject: src.subject, body_html: src.body, language: target })
        : await translateEmail(code, src.subject, src.body, setProgress, from ?? "en");
      // keep the text for "Back to English" only when it really was English (server path: only when known)
      setOriginal(target !== "English" && from === "en" ? src : null);
      setSubject(r.subject);
      setBody(r.body_html);
      setLang(target);
      toast("ok", `Translated to ${target}. Read it through and fix any word before sending.`);
    } catch (e) {
      toast("bad", (e as Error).message);
    } finally {
      setBusy("");
      setProgress(null);
    }
  }
  function translateSearch() {
    const text = langSearch.trim();
    if (!text) return;
    const hit = findLang(text);
    if (hit && !canDo(hit.code)) { toast("warn", `Chrome can't translate into ${hit.name} on this computer.`); return; }
    doTranslate(hit?.name ?? text, hit?.code ?? "");
  }

  function payload() {
    return {
      subject, body_html: body, language: lang, cc: ccList, bcc: bccList,
      attachment_ids: files.map((f) => f.id),
      target: { mode: "all", exclude_companies: selection.excludeCompanies, exclude_ids: selection.excludeIds.map((x) => x.id) },
    };
  }

  const missing =
    !me.connected ? "Connect your mailbox first (link at the top)." :
    !recipients ? "Choose customers first." :
    !subject.trim() ? "Write a subject." :
    uploading ? "Wait for the files to finish uploading." : "";

  async function sendTest() {
    setBusy("test");
    try {
      const r = await api.post<{ to: string }>("/campaigns/test", { ...payload(), as_customer_id: previewCustomer?.id ?? null });
      toast("ok", `Test email sent to ${r.to}. Check how it looks in your inbox.`);
    } catch (e) {
      toast("bad", (e as Error).message);
    } finally {
      setBusy("");
    }
  }

  async function send() {
    setConfirm(false);
    setBusy("send");
    try {
      const r = await api.post<{ queued: number; skipped: number; today: number; later: number }>("/campaigns", payload());
      toast("ok", `✓ ${r.queued} emails are going out now, in small batches.` +
        (r.later ? ` ${r.later} will go tomorrow (daily limit).` : "") +
        (r.skipped ? ` ${r.skipped} skipped (unsubscribed).` : "") + " Follow them in the Sent tab.");
      setFiles([]);
      localStorage.removeItem(draftKey(me.email));
      onSent();
    } catch (e) {
      toast("bad", (e as Error).message);
    } finally {
      setBusy("");
    }
  }

  const removeCompany = useCallback((name: string) => {
    setSelection({ ...selection, excludeCompanies: [...selection.excludeCompanies, name] });
  }, [selection, setSelection]);

  const rtl = /arabic|hebrew|persian|urdu|pashto|sindhi|uyghur|yiddish/i.test(lang);

  return (
    <div>
      <div className={cx("row")}>
        <span className={cx("lbl")}>To</span>
        <div className={cx("flex")}>
          <span className={cx("flex")} style={{ gap: 6 }}>
            {!recipients && <b>No customers chosen</b>}
            {recipients > 0 && shown.map((c) => (
              <span key={c.company} className={cx("chip co")} title={`${c.count} customer${c.count > 1 ? "s" : ""}`}>
                <Icon name="building" />{c.company || "No company"}{c.count > 1 && <span className={cx("small")}>({c.count})</span>}
                <button type="button" aria-label={`Don't send to ${c.company}`} title={`Don't send to ${c.company}`}
                        onClick={() => removeCompany(c.company)}>×</button>
              </span>
            ))}
            {recipients > 0 && picked.length > SHOW_COMPANIES && (
              <button className={cx("btn link")} type="button" onClick={() => setShowAllCo(!showAllCo)}>
                {showAllCo ? "show less" : `+${picked.length - SHOW_COMPANIES} more`}
              </button>
            )}
            {recipients > 0 && <span className={cx("small")}>{recipients} customer{recipients > 1 ? "s" : ""}</span>}
          </span>
          <button className={cx("btn")} type="button" onClick={goCustomers}>Choose customers</button>
          {selection.excludeCompanies.length + selection.excludeIds.length > 0 && (
            <button className={cx("btn link")} type="button" onClick={() => setSelection({ excludeCompanies: [], excludeIds: [] })}>
              Send to all again
            </button>
          )}
          <span className={cx("flex")} style={{ marginLeft: "auto", gap: 14 }}>
            {cc === null && <button className={cx("btn link")} type="button" onClick={() => setCc("")}>Cc</button>}
            {bcc === null && <button className={cx("btn link")} type="button" onClick={() => setBcc("")}>Bcc</button>}
          </span>
        </div>
      </div>
      {cc !== null && (
        <div className={cx("row")}><label className={cx("lbl")} htmlFor="cc">Cc</label>
          <div className={cx("flex")} style={{ flexWrap: "nowrap" }}>
            <input className={cx("in")} id="cc" value={cc} onChange={(e) => setCc(e.target.value)} placeholder="e.g. manager@kjsindia.com (customer can see this)" />
            <button className={cx("xbtn")} type="button" aria-label="Remove Cc" onClick={() => setCc(null)}>×</button>
          </div></div>
      )}
      {bcc !== null && (
        <div className={cx("row")}><label className={cx("lbl")} htmlFor="bcc">Bcc</label>
          <div className={cx("flex")} style={{ flexWrap: "nowrap" }}>
            <input className={cx("in")} id="bcc" value={bcc} onChange={(e) => setBcc(e.target.value)} placeholder="e.g. records@kjsindia.com (hidden from customer)" />
            <button className={cx("xbtn")} type="button" aria-label="Remove Bcc" onClick={() => setBcc(null)}>×</button>
          </div></div>
      )}
      {(cc !== null || bcc !== null) && (
        <div className={cx("row")}><span /><span className={cx("small")}>Each customer gets their own email. Cc and Bcc get a copy of <b>every</b> email, and each copy counts toward your daily limit.</span></div>
      )}

      <div className={cx("row")}>
        <span className={cx("lbl")}>Language</span>
        {me.translate || chromeOk ? (
          <div className={cx("flex")}>
            {QUICK_LANGS.map(([code, name, label]) => (
              <button key={code} className={cx("pill")} type="button" aria-pressed={lang === name}
                      disabled={busy === "translate" || !canDo(code)}
                      title={canDo(code) ? undefined : `Chrome can't translate into ${name} on this computer`}
                      onClick={() => doTranslate(name, code)}>{label}</button>
            ))}
            <input className={cx("pill search")} list="langList" value={langSearch}
                   placeholder="Search all languages" aria-label="Search all languages"
                   onChange={(e) => setLangSearch(e.target.value)}
                   onKeyDown={(e) => { if (e.key === "Enter") translateSearch(); }} />
            <datalist id="langList">{searchList.map((l) => <option key={l.code} value={l.label} />)}</datalist>
            {langSearch.trim() && <button className={cx("btn")} type="button" disabled={busy === "translate"} onClick={translateSearch}>Translate</button>}
            {busy === "translate" && (
              <span className={cx("small")}>
                {progress !== null && progress < 100 ? `Getting the language ready… ${progress}%` : "Translating…"}
              </span>
            )}
            {viaChrome && busy !== "translate" && <span className={cx("small")}>Free translation by Chrome, on this computer</span>}
          </div>
        ) : (
          <span className={cx("small")}>Translation works in Chrome (version 138 or newer) on a computer.</span>
        )}
      </div>

      <div className={cx("row")}>
        <label className={cx("lbl")} htmlFor="subject">Subject</label>
        <input className={cx("in subj")} id="subject" value={subject} dir={rtl ? "rtl" : "ltr"}
               onChange={(e) => { setSubject(e.target.value); setOriginal(null); }} />
      </div>

      <div className={cx("compose")}>
        <div className={cx("col")}>
          <div className={cx("colhead")}>
            <span>You write{lang !== "English" ? ` (${lang})` : ""}</span>
            <div className={cx("tools")}>
              <button className={cx("tool")} type="button" title="Bold" onMouseDown={(e) => { e.preventDefault(); exec("bold"); }}><b>B</b></button>
              <button className={cx("tool")} type="button" title="Italic" onMouseDown={(e) => { e.preventDefault(); exec("italic"); }}><i>I</i></button>
              <label className={cx("tool")} title="Text colour"><Icon name="palette" /><input type="color" className={cx("colorIn")} defaultValue="#1f4fbf" aria-label="Text colour" onChange={(e) => exec("foreColor", e.target.value)} /></label>
              <button className={cx("tool")} type="button" onClick={() => photoIn.current?.click()}><Icon name="image" />Photo</button>
              <button className={cx("tool")} type="button" onClick={() => setBtnForm(true)}><Icon name="button" />Button</button>
              <button className={cx("tool")} type="button" onMouseDown={(e) => { e.preventDefault(); insertHtml("{{name}}"); }}><Icon name="user" />Name</button>
              <button className={cx("tool")} type="button" onMouseDown={(e) => { e.preventDefault(); insertHtml("{{company}}"); }}><Icon name="building" />Company</button>
              <button className={cx("tool")} type="button" onClick={() => {
                editor.current?.insertAdjacentHTML("beforeend", `<div class="sig">Regards,<br>${esc(me.name)}<br>KJS India · ${esc(me.email)}</div>`);
                syncBody();
              }}><Icon name="pen" />Signature</button>
            </div>
          </div>
          {btnForm && (
            <div className={cx("inlineForm")}>
              <input value={btnText} onChange={(e) => setBtnText(e.target.value)} placeholder="Button text, e.g. View catalogue" />
              <input value={btnUrl} onChange={(e) => setBtnUrl(e.target.value)} placeholder="Link, e.g. https://kjsindia.com" />
              <button className={cx("btn primary")} type="button" onClick={() => {
                let url = btnUrl.trim() || "https://kjsindia.com";
                if (!/^https?:\/\//i.test(url)) url = "https://" + url;
                editor.current?.insertAdjacentHTML("beforeend", `<p><a class="mbtn" href="${esc(url)}">${esc(btnText.trim() || "Click here")}</a></p>`);
                syncBody(); setBtnForm(false); setBtnText(""); setBtnUrl("");
              }}>Add</button>
              <button className={cx("btn")} type="button" onClick={() => setBtnForm(false)}>Cancel</button>
            </div>
          )}
          <div className={cx("editor")} ref={editor} contentEditable suppressContentEditableWarning spellCheck dir={rtl ? "rtl" : "ltr"}
               onInput={syncBody} onBlur={readBody} onClick={(e) => { if ((e.target as HTMLElement).closest("a")) e.preventDefault(); }} />
          <input type="file" ref={photoIn} accept="image/*" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) addPhoto(f); e.target.value = ""; }} />
          {original && (
            <div className={cx("note")} style={{ margin: "0 14px 14px" }}>
              Translated from your English text. <button className={cx("btn link")} type="button" onClick={() => doTranslate("English")}>Back to English</button>
            </div>
          )}
        </div>
        <div className={cx("col")}>
          <div className={cx("colhead")}>
            <span>Customer sees</span>
            {sample.length > 0 && (
              <label className={cx("flex")} style={{ gap: 6, fontWeight: 500 }}>as
                <select className={cx("pill")} value={previewCustomer?.id ?? ""} onChange={(e) => setPreviewId(Number(e.target.value))}>
                  {sample.map((c) => <option key={c.id} value={c.id}>{c.name || c.email} · {c.company || "No company"}</option>)}
                </select>
              </label>
            )}
          </div>
          <div className={cx("pvBox")}>
            <div className={cx("pvMeta")}>From: {me.name} &lt;{me.email}&gt; · To: {pvName} &lt;{previewCustomer?.email ?? "customer@example.com"}&gt;{ccList.length ? ` · Cc: ${ccList.join(", ")}` : ""}</div>
            <div className={cx("pvSubj")} dir={rtl ? "rtl" : "ltr"}>{fill(subject, pvName, pvCompany, false)}</div>
            <div className={cx("pv")} dir={rtl ? "rtl" : "ltr"} dangerouslySetInnerHTML={{ __html: fill(body, pvName, pvCompany) }} />
            {fileView.length > 0 && (
              <div className={cx("chips")}>
                {fileView.map((f) => <span key={f.id} className={cx("chip", !f.inside && "link")}><Icon name={f.inside ? "clip" : "link"} />{f.inside ? "" : "Download: "}{f.filename}</span>)}
              </div>
            )}
            <div className={cx("small")} style={{ fontSize: 12 }}>Don&apos;t want these emails? <u>Unsubscribe</u> (added to every email)</div>
          </div>
        </div>
      </div>

      <div className={cx("files")}>
        <div className={cx("drop", over && "over")} role="button" tabIndex={0}
             onClick={() => fileIn.current?.click()}
             onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileIn.current?.click(); } }}
             onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
             onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); }}>
          <Icon name="clip" />Click or drop files here · photos, PDF, Excel, Word, anything
          {uploading > 0 && <> · uploading {uploading}…</>}
        </div>
        <input type="file" ref={fileIn} multiple hidden onChange={(e) => { if (e.target.files) upload(e.target.files); e.target.value = ""; }} />
        {fileView.length > 0 && (
          <div className={cx("chips")}>
            {fileView.map((f) => (
              <span key={f.id} className={cx("chip", !f.inside && "link")}>
                <Icon name={f.inside ? "clip" : "link"} />{f.filename} · {size(f.size)}{!f.inside && " · too big, sent as download link"}
                <button type="button" aria-label={`Remove ${f.filename}`} onClick={() => {
                  setFiles((cur) => cur.filter((x) => x.id !== f.id));
                  api.del(`/attachments/${f.id}`).catch(() => null);
                }}>×</button>
              </span>
            ))}
            <span className={cx("small")}>Attached {size(running)} of {me.limits.max_attach_mb} MB</span>
          </div>
        )}
      </div>

      <div className={cx("foot")}>
        <span className={cx("need")}>{missing}</span>
        <div className={cx("flex")}>
          <button className={cx("btn")} type="button" disabled={!me.connected || !!busy || !!uploading} onClick={sendTest}>
            {busy === "test" ? "Sending test…" : "Send test to me"}
          </button>
          <button className={cx("btn primary")} type="button" disabled={!!missing || !!busy} onClick={() => setConfirm(true)}>
            {busy === "send" ? "Starting…" : recipients ? `Send to ${recipients}` : "Send"}
          </button>
        </div>
      </div>

      {confirm && (
        <div className={cx("modal")} role="dialog" aria-modal="true" aria-labelledby="cfTitle" onClick={(e) => { if (e.target === e.currentTarget) setConfirm(false); }}>
          <div className={cx("sheet")}>
            <h2 id="cfTitle">Send to {recipients} customer{recipients > 1 ? "s" : ""}?</h2>
            <p className={cx("small")} style={{ margin: 0 }}>
              From <b>{me.email}</b>, subject “{subject}”.<br />
              {today >= recipients ? "All of them go out today." :
                `${today} go out today, the other ${recipients - today} tomorrow (your daily limit is ${me.daily_limit}).`}
              {costEach > 1 && ` Cc/Bcc get ${recipients * (costEach - 1)} copies.`}
              {" "}Customers on the unsubscribe list are skipped automatically.
            </p>
            <div className={cx("flex")} style={{ justifyContent: "flex-end" }}>
              <button className={cx("btn")} type="button" onClick={() => setConfirm(false)}>Not yet</button>
              <button className={cx("btn primary")} type="button" autoFocus onClick={send}>Yes, send</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
