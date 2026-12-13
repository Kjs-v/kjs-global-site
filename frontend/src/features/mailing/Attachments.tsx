"use client";

import { useRef, useState } from "react";
import { size, type Attachment } from "./api";
import { cx, Icon } from "./ui";

/** The drop zone and the attached files, with how much of the size cap is used. */
export default function Attachments({ fileView, uploading, upload, remove, maxAttachMb }: {
  fileView: (Attachment & { inside: boolean })[]; uploading: number; upload: (list: FileList | File[]) => void;
  remove: (f: Attachment) => void; maxAttachMb: number;
}) {
  const [over, setOver] = useState(false);
  const fileIn = useRef<HTMLInputElement>(null);
  const running = fileView.filter((f) => f.inside).reduce((a, f) => a + f.size, 0);

  return (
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
              <button type="button" aria-label={`Remove ${f.filename}`} onClick={() => remove(f)}>×</button>
            </span>
          ))}
          <span className={cx("small")}>Attached {size(running)} of {maxAttachMb} MB</span>
        </div>
      )}
    </div>
  );
}
