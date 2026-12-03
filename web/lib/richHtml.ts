/** Nội dung soạn bằng trình soạn thảo (HTML) — dùng chung cho trang admin và trang công khai.
 *  Backend (services/rich_html.py) là chốt lọc an toàn; ở đây chỉ dọn HTML khi dán vào cho gọn,
 *  và chuyển nội dung kiểu cũ (định dạng nhẹ ## / - / **) sang HTML để sửa tiếp trong trình soạn thảo. */

export const isHtml = (s: string | null | undefined) => !!s && s.trimStart().startsWith("<");

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

function inline(s: string): string {
  return s
    .split(/(\*\*[^*]+\*\*|https?:\/\/[^\s)]+)/g)
    .map((part) => {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) return `<strong>${esc(part.slice(2, -2))}</strong>`;
      if (/^https?:\/\//.test(part)) return `<a href="${esc(part)}">${esc(part)}</a>`;
      return esc(part);
    })
    .join("");
}

/** Định dạng nhẹ kiểu cũ → HTML (cùng quy tắc với components/careers/RichText). */
export function mdToHtml(text: string): string {
  if (!text.trim()) return "";
  if (isHtml(text)) return text;
  const out: string[] = [];
  let para: string[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;
  const flushPara = () => {
    if (para.length) out.push(`<p>${para.map(inline).join("<br>")}</p>`);
    para = [];
  };
  const flushList = () => {
    if (list) {
      const tag = list.ordered ? "ol" : "ul";
      out.push(`<${tag}>${list.items.map((i) => `<li>${inline(i)}</li>`).join("")}</${tag}>`);
    }
    list = null;
  };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    const h = line.match(/^#{2,3}\s+(.*)$/);
    const ul = line.match(/^[-•*+]\s+(.*)$/);
    const ol = line.match(/^\d+[.)]\s+(.*)$/);
    if (!line) {
      flushPara();
      flushList();
    } else if (h) {
      flushPara();
      flushList();
      out.push(`<h4>${inline(h[1])}</h4>`);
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
  return out.join("");
}

const KEEP = new Set(["P", "BR", "H3", "H4", "STRONG", "EM", "U", "S", "UL", "OL", "LI", "A", "IMG", "BLOCKQUOTE", "HR"]);
const RENAME: Record<string, string> = { B: "strong", I: "em", STRIKE: "s", DEL: "s", H1: "h3", H2: "h3", H5: "h4", H6: "h4", DIV: "p" };
const DROP = new Set(["SCRIPT", "STYLE", "IFRAME", "OBJECT", "EMBED", "NOSCRIPT", "TEMPLATE", "SVG", "MATH", "HEAD", "TITLE", "META", "LINK", "BUTTON", "INPUT", "TEXTAREA", "SELECT"]);
const SAFE_URL = /^(https?:\/\/|\/(?!\/))/i;

/** HTML dán từ web / Word / Google Docs → chỉ giữ cấu trúc (tiêu đề, đoạn, danh sách, đậm, nghiêng, link, ảnh), bỏ style.
 *  Ảnh data: (ảnh nhúng sẵn trong clipboard) trả về riêng để tải lên kho ảnh. */
export function cleanPastedHtml(html: string): { html: string; dataImages: string[] } {
  const doc = new DOMParser().parseFromString(html, "text/html");
  const dataImages: string[] = [];
  const walk = (node: Node, into: Node) => {
    for (const child of Array.from(node.childNodes)) {
      if (child.nodeType === Node.TEXT_NODE) {
        into.appendChild(document.createTextNode(child.textContent ?? ""));
        continue;
      }
      if (child.nodeType !== Node.ELEMENT_NODE) continue;
      const el = child as Element;
      const tag = el.tagName.toUpperCase();
      if (DROP.has(tag)) continue;
      // Google Docs bọc cả đoạn trong <b style="font-weight:normal"> → không coi là chữ đậm
      const fakeBold = tag === "B" && /font-weight:\s*(normal|400)/i.test(el.getAttribute("style") ?? "");
      const name = fakeBold ? "" : (RENAME[tag] ?? (KEEP.has(tag) ? tag.toLowerCase() : ""));
      if (!name) {
        walk(el, into);
        continue;
      }
      if (name === "img") {
        const src = el.getAttribute("src") ?? "";
        if (src.startsWith("data:image/")) {
          dataImages.push(src);
          const ph = document.createElement("img");
          ph.setAttribute("data-paste", String(dataImages.length - 1));
          into.appendChild(ph);
        } else if (SAFE_URL.test(src)) {
          const img = document.createElement("img");
          img.src = src;
          img.alt = el.getAttribute("alt") ?? "";
          into.appendChild(img);
        }
        continue;
      }
      const out = document.createElement(name);
      if (name === "a") {
        const href = el.getAttribute("href") ?? "";
        if (!SAFE_URL.test(href) && !/^(mailto:|tel:)/i.test(href)) {
          walk(el, into);
          continue;
        }
        out.setAttribute("href", href);
      }
      walk(el, out);
      into.appendChild(out);
    }
  };
  const root = document.createElement("div");
  walk(doc.body, root);
  return { html: root.innerHTML, dataImages };
}

export async function dataUrlToFile(src: string, i: number): Promise<File> {
  const blob = await (await fetch(src)).blob();
  const ext = blob.type.split("/")[1]?.replace("jpeg", "jpg") || "png";
  return new File([blob], `anh-dan-${i + 1}.${ext}`, { type: blob.type });
}
