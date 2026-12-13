"use client";

import { useState } from "react";
import { api, type Attachment, type Me } from "./api";
import type { Toast } from "./MailApp";

/** The files attached to the email: upload (checked against the limits first) and remove. */
export function useAttachments(me: Me, toast: Toast) {
  const [files, setFiles] = useState<Attachment[]>([]);
  const [uploading, setUploading] = useState(0);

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

  function remove(f: Attachment) {
    setFiles((cur) => cur.filter((x) => x.id !== f.id));
    api.del(`/attachments/${f.id}`).catch(() => null);
  }

  return { files, setFiles, uploading, upload, remove };
}
