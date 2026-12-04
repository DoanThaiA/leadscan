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
// bài viết: h2 = mục (mục lục), h3 = tiêu đề nhỏ, giữ khung ảnh có chú thích
const KEEP_ARTICLE = new Set([...KEEP, "H2", "FIGURE", "FIGCAPTION"]);
const RENAME_ARTICLE: Record<string, string> = { ...RENAME, H1: "h2", H2: "h2", H4: "h3", H5: "h3", H6: "h3" };
const DROP = new Set(["SCRIPT", "STYLE", "IFRAME", "OBJECT", "EMBED", "NOSCRIPT", "TEMPLATE", "SVG", "MATH", "HEAD", "TITLE", "META", "LINK", "BUTTON", "INPUT", "TEXTAREA", "SELECT"]);
const SAFE_URL = /^(https?:\/\/|\/(?!\/))/i;

/** HTML dán từ web / Word / Google Docs → chỉ giữ cấu trúc (tiêu đề, đoạn, danh sách, đậm, nghiêng, link, ảnh), bỏ style.
 *  Ảnh data: (ảnh nhúng sẵn trong clipboard) trả về riêng để tải lên kho ảnh. */
export function cleanPastedHtml(html: string, article = false): { html: string; dataImages: string[] } {
  const keep = article ? KEEP_ARTICLE : KEEP;
  const rename = article ? RENAME_ARTICLE : RENAME;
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
      const name = fakeBold ? "" : (rename[tag] ?? (keep.has(tag) ? tag.toLowerCase() : ""));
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

/** Đổi link video thành địa chỉ nhúng. Chỉ nhận YouTube, Vimeo, Facebook và file video trực tiếp (.mp4/.webm/.ogg).
 *  Backend (services/rich_html.py) chỉ giữ đúng các dạng địa chỉ này. */
export function videoEmbed(u: string): { kind: "frame" | "file"; src: string } | null {
  if (!/^https?:\/\//i.test(u.trim())) return null;
  let url: URL;
  try { url = new URL(u.trim()); } catch { return null; }
  const host = url.hostname.replace(/^(www|m)\./, "");
  if (/\.(mp4|webm|ogg)$/i.test(url.pathname)) return url.protocol === "https:" ? { kind: "file", src: `${url.origin}${url.pathname}` } : null;
  let id = "";
  if (host === "youtu.be") id = url.pathname.slice(1).split("/")[0];
  else if (host === "youtube.com" || host === "youtube-nocookie.com") {
    id = url.searchParams.get("v") ?? url.pathname.match(/^\/(?:embed|shorts|live)\/([\w-]+)/)?.[1] ?? "";
  }
  if (id) return /^[\w-]{6,20}$/.test(id) ? { kind: "frame", src: `https://www.youtube-nocookie.com/embed/${id}` } : null;
  if (host === "vimeo.com" || host === "player.vimeo.com") {
    const vid = url.pathname.match(/(\d{5,})/)?.[1];
    return vid ? { kind: "frame", src: `https://player.vimeo.com/video/${vid}` } : null;
  }
  if (host === "facebook.com" || host === "fb.watch") {
    return { kind: "frame", src: `https://www.facebook.com/plugins/video.php?href=${encodeURIComponent(u.trim())}&show_text=false` };
  }
  return null;
}

/** Khung video (HTML) để chèn vào bài; chú thích để trống cho người soạn gõ. */
export function videoHtml(e: { kind: "frame" | "file"; src: string }, caption = ""): string {
  const media = e.kind === "file"
    ? `<video src="${esc(e.src)}" controls preload="metadata" playsinline></video>`
    : `<iframe src="${esc(e.src)}" title="${esc(caption || "Video")}" loading="lazy" allowfullscreen></iframe>`;
  return `<figure>${media}<figcaption>${esc(caption)}</figcaption></figure>`;
}

function inlineArticle(s: string): string {
  return s
    .split(/(\*\*[^*]+\*\*|\[[^\]]+\]\([^)\s]+\)|https?:\/\/[^\s)]+)/g)
    .map((part) => {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) return `<strong>${esc(part.slice(2, -2))}</strong>`;
      const md = part.match(/^\[([^\]]+)\]\(([^)\s]+)\)$/);
      const href = md ? md[2] : /^https?:\/\//.test(part) ? part : "";
      if (href && /^(\/(?!\/)|#|https?:\/\/|mailto:|tel:)/i.test(href)) return `<a href="${esc(href)}">${esc(md ? md[1] : part)}</a>`;
      return esc(md ? md[1] : part);
    })
    .join("");
}

/** Bài viết kiểu cũ (định dạng nhẹ: ## / ### / - / 1. / > / ![ảnh](…) / @[video](…) / **đậm** / [link](…)) → HTML
 *  để mở trong trình soạn thảo. Cùng quy tắc với components/cam-nang/ArticleBody. */
export function articleMdToHtml(text: string): string {
  if (!text.trim()) return "";
  if (isHtml(text)) return text;
  const out: string[] = [];
  let para: string[] = [];
  let quote: string[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;
  const flushPara = () => {
    if (para.length) out.push(`<p>${para.map(inlineArticle).join("<br>")}</p>`);
    para = [];
  };
  const flushQuote = () => {
    if (quote.length) out.push(`<blockquote>${quote.map((q) => `<p>${inlineArticle(q)}</p>`).join("")}</blockquote>`);
    quote = [];
  };
  const flushList = () => {
    if (list) {
      const tag = list.ordered ? "ol" : "ul";
      out.push(`<${tag}>${list.items.map((i) => `<li>${inlineArticle(i)}</li>`).join("")}</${tag}>`);
    }
    list = null;
  };
  const flushAll = () => { flushPara(); flushQuote(); flushList(); };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    const h = line.match(/^(#{2,3})\s+(.*)$/);
    const img = line.match(/^!\[([^\]]*)\]\(([^)\s]+)\)$/);
    const vid = line.match(/^@\[([^\]]*)\]\(([^)\s]+)\)$/);
    const ul = line.match(/^[-•*+]\s+(.*)$/);
    const ol = line.match(/^\d+[.)]\s+(.*)$/);
    const q = line.match(/^>\s?(.*)$/);
    if (!line) flushAll();
    else if (h) {
      flushAll();
      const t = h[1] === "##" ? "h2" : "h3";
      out.push(`<${t}>${inlineArticle(h[2])}</${t}>`);
    } else if (img && SAFE_URL.test(img[2])) {
      flushAll();
      out.push(`<figure><img src="${esc(img[2])}" alt="${esc(img[1])}">${img[1] ? `<figcaption>${esc(img[1])}</figcaption>` : ""}</figure>`);
    } else if (vid && videoEmbed(vid[2])) {
      flushAll();
      out.push(videoHtml(videoEmbed(vid[2])!, vid[1]));
    } else if (q) {
      flushPara();
      flushList();
      quote.push(q[1]);
    } else if (ul || ol) {
      flushPara();
      flushQuote();
      const ordered = Boolean(ol);
      if (list && list.ordered !== ordered) flushList();
      list ??= { ordered, items: [] };
      list.items.push((ul ?? ol)![1]);
    } else {
      flushQuote();
      flushList();
      para.push(line);
    }
  }
  flushAll();
  return out.join("");
}

/** HTML → chữ thuần (không cần DOM: chạy được ở máy chủ) */
export const htmlText = (s: string) =>
  s.replace(/<\/(p|h2|h3|h4|li|blockquote|figcaption)>|<br>/g, " ").replace(/<[^>]+>/g, "")
    .replace(/&nbsp;/g, " ").replace(/&quot;/g, '"').replace(/&#x27;|&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
