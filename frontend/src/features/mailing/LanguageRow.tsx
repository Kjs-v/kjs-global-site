"use client";

import { cx } from "./ui";
import type { useTranslate } from "./useTranslate";

// [code, English name (saved with the send), button label]
const QUICK_LANGS = [["en", "English", "English"], ["hi", "Hindi", "हिन्दी"], ["mr", "Marathi", "मराठी"], ["ar", "Arabic", "العربية"], ["fr", "French", "Français"]];

/** The Language row: the quick languages, search all languages, and what the translator is doing. */
export default function LanguageRow({ t, serverTranslates, lang, busy }: {
  t: ReturnType<typeof useTranslate>; serverTranslates: boolean; lang: string; busy: string;
}) {
  const { chromeOk, viaChrome, canDo, searchList, progress, langSearch, setLangSearch, doTranslate, translateSearch } = t;
  return (
    <div className={cx("row")}>
      <span className={cx("lbl")}>Language</span>
      {serverTranslates || chromeOk ? (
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
  );
}
