import { Fragment, type ReactNode } from "react";

/* Chữ định dạng nhẹ trong nội dung trang: **đậm**, [chữ](link); xuống dòng trống = đoạn mới.
   Không nhận HTML — mọi ký tự khác hiện nguyên văn (React tự escape). */

const TOKEN = /\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)\s]+)\)/g;

function safeHref(u: string): string | null {
  return /^(https?:\/\/|\/|#|mailto:)/i.test(u) ? u : null;
}

export function Inline({ text }: { text: string }) {
  const out: ReactNode[] = [];
  let last = 0;
  let k = 0;
  for (const m of text.matchAll(TOKEN)) {
    if (m.index > last) out.push(text.slice(last, m.index));
    if (m[1] !== undefined) out.push(<b key={k++}>{m[1]}</b>);
    else {
      const href = safeHref(m[3]);
      const ext = href?.startsWith("http");
      out.push(href ? <a key={k++} href={href} {...(ext ? { target: "_blank", rel: "noopener noreferrer" } : {})}>{m[2]}</a> : m[0]);
    }
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  // xuống dòng đơn → <br>
  return (
    <>
      {out.map((n, i) =>
        typeof n === "string" ? (
          <Fragment key={`t${i}`}>{n.split("\n").map((line, j) => <Fragment key={j}>{j ? <br /> : null}{line}</Fragment>)}</Fragment>
        ) : n,
      )}
    </>
  );
}

export function Paras({ text, className }: { text: string; className?: string }) {
  const parts = text.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
  return <>{parts.map((p, i) => <p key={i} className={className}><Inline text={p} /></p>)}</>;
}
