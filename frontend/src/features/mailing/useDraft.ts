"use client";

import { useEffect, useRef, useState } from "react";
import { draftKey } from "./api";
import { TEMPLATE } from "./compose";

/** The text being written (subject, body, language, the kept English copy) and the editor box that shows the
 *  body. The draft keeps what was written if the page is closed by accident. */
export function useDraft(email: string) {
  const editor = useRef<HTMLDivElement>(null);
  const [subject, setSubject] = useState("Our new catalogue is here");
  const [body, setBody] = useState(TEMPLATE);
  const [lang, setLang] = useState("English");
  const [original, setOriginal] = useState<{ subject: string; body: string } | null>(null);

  // draft: keep what was written if the page is closed by accident
  useEffect(() => {
    try {
      const d = JSON.parse(localStorage.getItem(draftKey(email)) || "null");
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
  }, [email]);
  useEffect(() => {
    if (editor.current && editor.current.innerHTML !== body) editor.current.innerHTML = body;
  }, [body]);
  useEffect(() => {
    const t = setTimeout(() => localStorage.setItem(draftKey(email), JSON.stringify({ subject, body, lang, original })), 500);
    return () => clearTimeout(t);
  }, [subject, body, lang, original, email]);

  return { editor, subject, setSubject, body, setBody, lang, setLang, original, setOriginal };
}
