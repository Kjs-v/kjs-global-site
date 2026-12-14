"use client";

import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { api, type Me } from "./api";
import { browserCanTranslate, chromeLanguages, detectLanguage, translateEmail } from "./browserTranslate";
import type { Toast } from "./MailApp";
import type { useDraft } from "./useDraft";

const ALL_CODES = ("af am ar as az be bg bn bs ca cs cy da de el en es et eu fa fi fil fr ga gl gu he hi hr hu hy id is it " +
  "ja jv ka kk km kn ko ky lo lt lv mk ml mn mr ms mt my ne nl no or pa pl ps pt ro ru si sk sl so sq sr sv sw ta te " +
  "th tk tr uk ur uz vi xh yo zh zu").split(" ");
// Only the languages Chrome's built-in translator knows: asking about others prints a console warning each.
const CHROME_CODES = ("ar bg bn cs da de el es fi fr he hi hr hu id it ja kn ko lt mr nl no pl pt ro ru sk sl sv ta te " +
  "th tr uk vi zh").split(" ");
const noSubscribe = () => () => {};
type Lang = { code: string; name: string; label: string };

type Text = Omit<ReturnType<typeof useDraft>, "editor">;

/** Translating the email (subject and body) into another language, and "Back to English". */
export function useTranslate(me: Me, toast: Toast, text: Text, setBusy: (b: "" | "translate") => void) {
  const { subject, setSubject, body, setBody, lang, setLang, original, setOriginal } = text;
  const [langSearch, setLangSearch] = useState("");
  const [chromeCodes, setChromeCodes] = useState<Set<string> | null>(null); // languages Chrome can do here
  const [progress, setProgress] = useState<number | null>(null);            // language pack download, %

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

  return { chromeOk, viaChrome, canDo, searchList, progress, langSearch, setLangSearch, doTranslate, translateSearch };
}
