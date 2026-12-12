import type { ReactNode } from "react";

/**
 * Hiển thị nội dung bài tuyển dụng viết bằng định dạng nhẹ (không dùng HTML → không lo chèn mã độc):
 *   "## Tiêu đề nhỏ"     → tiêu đề nhóm
 *   "- ý" hoặc "• ý"     → gạch đầu dòng
 *   "1. ý"               → danh sách đánh số
 *   **chữ đậm**, [chữ](/duong-dan hoặc https://…), link http(s) tự thành liên kết; dòng trống = sang đoạn mới.
 */
export function RichText({ text, className, headingId }: { text: string; className?: string; headingId?: (title: string) => string | undefined }) {
  const blocks: ReactNode[] = [];
  let para: string[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;

  const flushPara = () => {
    if (para.length) {
      blocks.push(
        <p key={blocks.length}>
          {para.map((l, i) => (
            <span key={i}>
              {i > 0 ? <br /> : null}
              {inline(l)}
            </span>
          ))}
        </p>,
      );
      para = [];
    }
  };
  const flushList = () => {
    if (list) {
      const items = list.items.map((it, i) => <li key={i}>{inline(it)}</li>);
      blocks.push(list.ordered ? <ol key={blocks.length}>{items}</ol> : <ul key={blocks.length}>{items}</ul>);
      list = null;
    }
  };

  const lines = text.split("\n");
  const cells = (line: string) => line.trim().slice(1, -1).split("|").map((c) => c.trim());
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    const h = line.match(/^(#{2,3})\s+(.*)$/);
    const ul = line.match(/^[-•*+]\s+(.*)$/);
    const ol = line.match(/^\d+[.)]\s+(.*)$/);
    if (!line) {
      flushPara();
      flushList();
    } else if (/^\|.*\|$/.test(line) && /^\|(?:\s*:?-{3,}:?\s*\|)+$/.test(lines[i + 1]?.trim() ?? "")) {
      flushPara();
      flushList();
      const header = cells(line);
      const rows: string[][] = [];
      i++;
      while (/^\|.*\|$/.test(lines[i + 1]?.trim() ?? "")) rows.push(cells(lines[++i]));
      blocks.push(
        <div key={blocks.length} className="rich-table" tabIndex={0} role="region" aria-label={header.join(", ")}>
          <table>
            <thead><tr>{header.map((cell, j) => <th key={j} scope="col">{inline(cell)}</th>)}</tr></thead>
            <tbody>{rows.map((row, j) => <tr key={j}>{header.map((_, k) => <td key={k}>{inline(row[k] ?? "")}</td>)}</tr>)}</tbody>
          </table>
        </div>,
      );
    } else if (h) {
      flushPara();
      flushList();
      const Heading = headingId && h[1] === "##" ? "h3" : "h4";
      blocks.push(<Heading key={blocks.length} id={headingId?.(h[2])}>{inline(h[2])}</Heading>);
    } else if (ul || ol) {
      flushPara();
      const ordered = Boolean(ol);
      if (list && list.ordered !== ordered) flushList();
      list ??= { ordered, items: [] };
      list.items.push((ul ?? ol)![1]);
    } else {
      flushList();
      para.push(line);
    }
  }
  flushPara();
  flushList();
  return <div className={className ? `rich ${className}` : "rich"}>{blocks}</div>;
}

function inline(s: string): ReactNode[] {
  return s.split(/(\*\*[^*]+\*\*|\[[^\]]+\]\((?:https:\/\/|\/(?!\/))[^\s)]*\)|https?:\/\/[^\s)]+)/g).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) return <b key={i}>{part.slice(2, -2)}</b>;
    const link = part.match(/^\[([^\]]+)\]\((.+)\)$/);
    if (link)
      return (
        <a key={i} href={link[2]} {...(link[2].startsWith("/") ? {} : { target: "_blank", rel: "noopener noreferrer nofollow" })}>
          {link[1]}
        </a>
      );
    if (/^https?:\/\//.test(part))
      return (
        <a key={i} href={part} target="_blank" rel="noopener noreferrer nofollow">
          {part}
        </a>
      );
    return part;
  });
}
