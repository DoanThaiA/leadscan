"use client";

import { type ClipboardEvent, type DragEvent, type KeyboardEvent, type MouseEvent, type ReactNode, useEffect, useRef, useState } from "react";

import { articleMdToHtml, cleanPastedHtml, dataUrlToFile, mdToHtml, videoEmbed, videoHtml } from "@/lib/richHtml";

import { uploadErr, uploadImage } from "./CoverImageField";

const IMG_TYPES = ["image/jpeg", "image/png", "image/webp"];
const VIDEO_TYPES = ["video/mp4", "video/webm"];
const isVideo = (f: File) => VIDEO_TYPES.includes(f.type) || /\.(mp4|webm)$/i.test(f.name);
const BLOCKS_EVENT = [
  ["p", "Đoạn văn"],
  ["h3", "Tiêu đề"],
  ["h4", "Tiêu đề nhỏ"],
  ["blockquote", "Trích dẫn"],
] as const;
const BLOCKS_ARTICLE = [
  ["p", "Đoạn văn"],
  ["h2", "Tiêu đề mục (vào mục lục)"],
  ["h3", "Tiêu đề nhỏ"],
  ["blockquote", "Lưu ý / trích dẫn"],
] as const;
const MARKS = ["bold", "italic", "underline", "strikeThrough", "insertUnorderedList", "insertOrderedList"] as const;
const BLOCK_TAGS = /^(P|H2|H3|H4|BLOCKQUOTE|FIGCAPTION)$/;

const escAttr = (s: string) => s.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");

/** Khung video trong ô soạn thảo: cả khối là 1 đối tượng (bấm chọn / xoá), riêng chú thích gõ được. */
function prepare(root: HTMLElement) {
  root.querySelectorAll("figure").forEach((f) => {
    if (!f.querySelector("iframe, video")) return;
    f.setAttribute("contenteditable", "false");
    let cap = f.querySelector("figcaption");
    if (!cap) {
      cap = document.createElement("figcaption");
      f.appendChild(cap);
    }
    cap.setAttribute("contenteditable", "true");
  });
}

/** HTML gửi đi: bỏ các thuộc tính chỉ dùng trong ô soạn thảo. */
function serialize(root: HTMLElement): string {
  const c = root.cloneNode(true) as HTMLElement;
  c.querySelectorAll("[contenteditable]").forEach((n) => n.removeAttribute("contenteditable"));
  c.querySelectorAll(".rte-sel").forEach((n) => {
    n.classList.remove("rte-sel");
    if (!n.getAttribute("class")) n.removeAttribute("class");
  });
  return c.innerHTML;
}

/** Trình soạn thảo kiểu WordPress: thanh công cụ (tiêu đề, đậm, nghiêng, danh sách, link, ảnh), dán / kéo-thả ảnh
 *  là tự tải lên kho ảnh (Cloudflare R2) rồi chèn vào bài. Giá trị là HTML; backend lọc lại trước khi lưu.
 *  Nội dung kiểu cũ (## / - / **) được đổi sang HTML khi mở.
 *  variant="article" (bài viết): thêm tiêu đề mục H2 (mục lục), ảnh có chú thích, chèn video, đường kẻ, toàn màn hình.
 *  videoEndpoint: cho tải video .mp4 / .webm từ máy lên R2 (nút "Tải video", hoặc kéo-thả / dán tệp video vào bài).
 *  Gõ nhanh đầu dòng: "## " tiêu đề, "- " gạch đầu dòng, "1. " đánh số, "> " trích dẫn. */
export function RichEditor({
  id,
  value,
  onChange,
  placeholder,
  uploadEndpoint,
  videoEndpoint,
  minHeight = 220,
  variant = "event",
}: {
  id: string;
  value: string;
  onChange: (html: string) => void;
  placeholder?: string;
  uploadEndpoint: string;
  videoEndpoint?: string;
  minHeight?: number;
  variant?: "event" | "article";
}) {
  const article = variant === "article";
  const BLOCKS = article ? BLOCKS_ARTICLE : BLOCKS_EVENT;
  const ref = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLInputElement>(null);
  const range = useRef<Range | null>(null);
  const [state, setState] = useState<{ block: string; on: Set<string> }>({ block: "p", on: new Set() });
  const [uploading, setUploading] = useState<{ n: number; p: number; what?: "ảnh" | "video" } | null>(null);
  const [msg, setMsg] = useState("");
  const [empty, setEmpty] = useState(!value.trim());
  const [sel, setSel] = useState<HTMLElement | null>(null); // ảnh / video đang chọn
  const [alt, setAlt] = useState("");
  const [full, setFull] = useState(false);

  // nội dung ban đầu đặt 1 lần; sau đó ô soạn thảo tự giữ (không render lại từ value để không mất con trỏ)
  useEffect(() => {
    if (!ref.current) return;
    ref.current.innerHTML = article ? articleMdToHtml(value) : mdToHtml(value);
    prepare(ref.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const onSel = () => {
      const el = ref.current;
      const s = document.getSelection();
      if (!el || !s?.rangeCount || !el.contains(s.anchorNode)) return;
      range.current = s.getRangeAt(0).cloneRange();
      const on = new Set<string>();
      for (const m of MARKS) if (document.queryCommandState(m)) on.add(m);
      let n: Node | null = s.anchorNode;
      while (n && n !== el && !(n instanceof HTMLElement && BLOCK_TAGS.test(n.tagName))) n = n.parentNode;
      if (s.anchorNode && (s.anchorNode instanceof Element ? s.anchorNode : s.anchorNode.parentElement)?.closest("a")) on.add("link");
      setState({ block: n instanceof HTMLElement && n !== el ? n.tagName.toLowerCase() : "p", on });
    };
    document.addEventListener("selectionchange", onSel);
    return () => document.removeEventListener("selectionchange", onSel);
  }, []);

  // toàn màn hình: Esc để thoát, khoá cuộn trang phía sau
  useEffect(() => {
    if (!full) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: globalThis.KeyboardEvent) => e.key === "Escape" && setFull(false);
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      document.removeEventListener("keydown", onKey);
    };
  }, [full]);

  const emit = () => {
    const el = ref.current;
    if (!el) return;
    const isEmpty = !el.textContent?.trim() && !el.querySelector("img, iframe, video");
    setEmpty(isEmpty);
    onChange(isEmpty ? "" : serialize(el));
  };

  const select = (node: HTMLElement | null) => {
    ref.current?.querySelectorAll(".rte-sel").forEach((n) => n.classList.remove("rte-sel"));
    node?.classList.add("rte-sel");
    setSel(node);
    setAlt(node instanceof HTMLImageElement ? node.alt : "");
  };

  /** Đưa con trỏ về chỗ đã chọn trong ô soạn thảo (bấm nút trên thanh công cụ làm mất focus). */
  const restore = () => {
    const el = ref.current!;
    el.focus();
    const s = document.getSelection();
    if (range.current && el.contains(range.current.startContainer)) {
      s?.removeAllRanges();
      s?.addRange(range.current);
    } else {
      const r = document.createRange();
      r.selectNodeContents(el);
      r.collapse(false);
      s?.removeAllRanges();
      s?.addRange(r);
    }
  };

  const exec = (cmd: string, arg?: string) => {
    restore();
    document.execCommand("defaultParagraphSeparator", false, "p");
    document.execCommand(cmd, false, arg);
    if (cmd === "insertHTML" && ref.current) prepare(ref.current);
    emit();
  };

  /** Chèn một khối (ảnh, video, đường kẻ) và luôn để sẵn 1 đoạn trống phía sau để gõ tiếp. */
  const insertBlock = (html: string) => exec("insertHTML", `${html}<p><br></p>`);

  const link = () => {
    const cur = range.current && (range.current.startContainer instanceof Element ? range.current.startContainer : range.current.startContainer.parentElement)?.closest("a");
    const raw = window.prompt("Dán đường dẫn (vd /co-hoi hoặc https://…). Để trống = bỏ link.", cur?.getAttribute("href") ?? "");
    if (raw === null) return;
    const url = raw.trim();
    if (!url) return exec("unlink");
    exec("createLink", /^(https?:\/\/|\/|#|mailto:|tel:)/i.test(url) ? url : `https://${url}`);
  };

  const video = () => {
    const raw = window.prompt("Dán link video YouTube, Vimeo, Facebook hoặc file .mp4:", "");
    if (!raw?.trim()) return;
    const e = videoEmbed(raw);
    if (!e) {
      setMsg("Link video chưa đúng: chỉ nhận YouTube, Vimeo, Facebook hoặc file .mp4 / .webm (https).");
      return;
    }
    setMsg("");
    insertBlock(videoHtml(e));
  };

  async function insertImages(files: File[]) {
    const ok = files.filter((f) => IMG_TYPES.includes(f.type));
    setMsg(ok.length < files.length ? "Chỉ chèn được ảnh JPG, PNG hoặc WebP." : "");
    for (const [i, f] of ok.entries()) {
      setUploading({ n: ok.length - i, p: 0 });
      try {
        const url = await uploadImage(uploadEndpoint, f, (p) => setUploading({ n: ok.length - i, p }));
        const img = `<img src="${escAttr(url)}" alt="">`;
        if (article) insertBlock(`<figure>${img}<figcaption></figcaption></figure>`);
        else exec("insertHTML", img);
      } catch (e) {
        setMsg(uploadErr(e));
        break;
      }
    }
    setUploading(null);
  }

  /** Video .mp4 / .webm từ máy → tải thẳng lên R2 → chèn khung video (có chú thích). */
  async function insertVideos(files: File[]) {
    if (!videoEndpoint) return;
    const ok = files.filter(isVideo);
    setMsg(ok.length < files.length ? "Chỉ tải lên được video MP4 hoặc WebM." : "");
    for (const [i, f] of ok.entries()) {
      setUploading({ n: ok.length - i, p: 0, what: "video" });
      try {
        const url = await uploadImage(videoEndpoint, f, (p) => setUploading({ n: ok.length - i, p, what: "video" }));
        insertBlock(videoHtml({ kind: "file", src: url }));
      } catch (e) {
        setMsg(uploadErr(e));
        break;
      }
    }
    setUploading(null);
  }

  /** Ảnh nhúng sẵn trong HTML vừa dán (data:…) → tải lên kho ảnh, thay src; lỗi thì bỏ ảnh đó. */
  async function uploadPasted(dataImages: string[]) {
    const el = ref.current!;
    const holders = Array.from(el.querySelectorAll<HTMLImageElement>("img[data-paste]"));
    for (const [i, img] of holders.entries()) {
      setUploading({ n: holders.length - i, p: 0 });
      try {
        const file = await dataUrlToFile(dataImages[Number(img.dataset.paste)], i);
        img.src = await uploadImage(uploadEndpoint, file, (p) => setUploading({ n: holders.length - i, p }));
        img.removeAttribute("data-paste");
      } catch (e) {
        img.remove();
        setMsg(uploadErr(e));
      }
    }
    setUploading(null);
    emit();
  }

  const onPaste = (e: ClipboardEvent<HTMLDivElement>) => {
    const cd = e.clipboardData;
    const vids = article && videoEndpoint ? Array.from(cd.files).filter(isVideo) : [];
    if (vids.length) {
      e.preventDefault();
      void insertVideos(vids);
      return;
    }
    const files = Array.from(cd.files).filter((f) => f.type.startsWith("image/"));
    const html = cd.getData("text/html");
    const text = cd.getData("text/plain");
    const htmlText = html ? new DOMParser().parseFromString(html, "text/html").body.textContent?.trim() : "";
    // đang gõ chú thích: chỉ dán chữ
    if ((e.target as HTMLElement).closest?.("figcaption")) {
      e.preventDefault();
      if (text) exec("insertText", text.replace(/\s+/g, " "));
      return;
    }
    if (files.length && !htmlText) {
      // ảnh chụp màn hình / "Sao chép hình ảnh" → tải lên R2 rồi chèn
      e.preventDefault();
      void insertImages(files);
      return;
    }
    // bài viết: dán riêng 1 link video → tự nhúng video (như WordPress)
    const vid = article && text && !/\s/.test(text.trim()) ? videoEmbed(text) : null;
    if (vid) {
      e.preventDefault();
      insertBlock(videoHtml(vid));
      return;
    }
    if (html) {
      e.preventDefault();
      const { html: clean, dataImages } = cleanPastedHtml(html, article);
      exec("insertHTML", clean);
      if (dataImages.length) {
        ref.current!.querySelectorAll<HTMLImageElement>("img[data-paste]").forEach((img) => (img.src = dataImages[Number(img.dataset.paste)]));
        void uploadPasted(dataImages);
      }
      return;
    }
    // chữ thuần: giữ xuống dòng, bỏ định dạng
    if (text) {
      e.preventDefault();
      exec("insertText", text);
    }
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    const all = Array.from(e.dataTransfer.files);
    const files = all.filter((f) => f.type.startsWith("image/"));
    const vids = article && videoEndpoint ? all.filter(isVideo) : [];
    if (!files.length && !vids.length) return;
    e.preventDefault();
    const r = document.caretRangeFromPoint?.(e.clientX, e.clientY);
    if (r) range.current = r;
    if (vids.length) void insertVideos(vids);
    else void insertImages(files);
  };

  /** Đặt con trỏ vào đầu một đoạn mới ngay sau khối (ảnh / video). */
  const paragraphAfter = (block: Element) => {
    const p = document.createElement("p");
    p.appendChild(document.createElement("br"));
    block.after(p);
    const r = document.createRange();
    r.setStart(p, 0);
    r.collapse(true);
    const s = document.getSelection();
    s?.removeAllRanges();
    s?.addRange(r);
    emit();
  };

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const s = document.getSelection();
    const node = s?.anchorNode;
    const elNode = node instanceof Element ? node : node?.parentElement;
    // ảnh / video đang chọn: Delete / Backspace để xoá
    if (sel && (e.key === "Delete" || e.key === "Backspace") && !elNode?.closest("figcaption")) {
      e.preventDefault();
      removeSel();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      link();
      return;
    }
    // Enter trong chú thích → sang đoạn mới dưới ảnh thay vì xuống dòng trong chú thích
    if (e.key === "Enter" && elNode?.closest("figcaption")) {
      e.preventDefault();
      paragraphAfter(elNode.closest("figure") ?? elNode.closest("figcaption")!);
      return;
    }
    // gõ nhanh đầu dòng: "## " / "### " / "- " / "1. " / "> "
    if (e.key !== " " || !node || node.nodeType !== Node.TEXT_NODE || !s?.isCollapsed) return;
    // dòng đầu tiên trong ô trống có thể là chữ nằm thẳng trong ô soạn thảo (chưa có <p>)
    const block = elNode === ref.current ? node : elNode?.closest("p, div");
    if (!block || block === ref.current || (block instanceof Element && block.closest("li, blockquote, figure"))) return;
    const before = (node.textContent ?? "").slice(0, s.anchorOffset);
    if (block.textContent !== node.textContent || before !== node.textContent) return; // chỉ khi tiền tố là toàn bộ dòng
    const actions: Record<string, [string, string?]> = {
      "##": ["formatBlock", article ? "<h2>" : "<h3>"],
      "###": ["formatBlock", article ? "<h3>" : "<h4>"],
      "-": ["insertUnorderedList"],
      "*": ["insertUnorderedList"],
      "1.": ["insertOrderedList"],
      ">": ["formatBlock", "<blockquote>"],
    };
    const act = actions[before];
    if (!act) return;
    e.preventDefault();
    // xoá tiền tố, để lại <br> giữ dòng (đoạn rỗng hẳn thì trình duyệt áp định dạng nhầm sang khối phía trên)
    let line: Element;
    if (block instanceof Element) {
      line = block;
    } else {
      line = document.createElement("p");
      block.parentNode!.replaceChild(line, block);
    }
    line.replaceChildren(document.createElement("br"));
    const r = document.createRange();
    r.setStart(line, 0);
    r.collapse(true);
    s.removeAllRanges();
    s.addRange(r);
    range.current = r.cloneRange();
    exec(act[0], act[1]);
    // Chrome đôi khi lồng danh sách / trích dẫn trong <p> → gỡ <p> bọc ngoài, đặt lại con trỏ vào khối mới
    const a = document.getSelection()?.anchorNode;
    const made = (a instanceof Element ? a : a?.parentElement)?.closest("ul, ol, blockquote, h2, h3, h4");
    const wrap = made?.parentElement;
    if (made && wrap?.tagName === "P" && wrap !== ref.current) {
      wrap.replaceWith(...Array.from(wrap.childNodes));
      const target = made.querySelector("li") ?? made;
      if (!target.textContent) target.replaceChildren(document.createElement("br"));
      const r2 = document.createRange();
      r2.setStart(target, 0);
      r2.collapse(true);
      document.getSelection()?.removeAllRanges();
      document.getSelection()?.addRange(r2);
      emit();
    }
  };

  const onClick = (e: MouseEvent<HTMLDivElement>) => {
    const t = e.target as HTMLElement;
    if (t instanceof HTMLImageElement) return select(t);
    const fig = t.closest("figure");
    if (fig && fig.getAttribute("contenteditable") === "false" && !t.closest("figcaption")) return select(fig as HTMLElement);
    if (sel) select(null);
  };

  const removeSel = () => {
    if (!sel) return;
    const fig = sel.closest("figure");
    (fig && ref.current?.contains(fig) ? fig : sel).remove();
    select(null);
    emit();
  };

  const saveAlt = (v: string) => {
    setAlt(v);
    if (sel instanceof HTMLImageElement) {
      sel.alt = v;
      emit();
    }
  };

  const addCaption = () => {
    if (!(sel instanceof HTMLImageElement)) return;
    let fig = sel.closest("figure");
    if (!fig) {
      fig = document.createElement("figure");
      sel.replaceWith(fig);
      fig.appendChild(sel);
    }
    let cap = fig.querySelector("figcaption");
    if (!cap) {
      cap = document.createElement("figcaption");
      fig.appendChild(cap);
    }
    const r = document.createRange();
    r.selectNodeContents(cap);
    r.collapse(false);
    select(null);
    ref.current?.focus();
    document.getSelection()?.removeAllRanges();
    document.getSelection()?.addRange(r);
    emit();
  };

  const btn = (key: string, title: string, label: ReactNode, onClick: () => void) => (
    <button
      type="button"
      className={state.on.has(key) || (key === "full" && full) ? "on" : undefined}
      title={title}
      aria-label={title}
      aria-pressed={MARKS.includes(key as (typeof MARKS)[number]) ? state.on.has(key) : key === "full" ? full : undefined}
      onMouseDown={(e) => e.preventDefault()}
      onClick={onClick}
    >
      {label}
    </button>
  );

  const isImg = sel instanceof HTMLImageElement;

  return (
    <div className={`rte${article ? " rte-article" : ""}${full ? " rte-full" : ""}`}>
      <div className="rte-bar" role="toolbar" aria-label="Định dạng">
        <select
          value={BLOCKS.some(([k]) => k === state.block) ? state.block : "p"}
          onChange={(e) => exec("formatBlock", `<${e.target.value}>`)}
          aria-label="Kiểu đoạn"
        >
          {BLOCKS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <span className="sep" />
        {btn("bold", "Đậm (Ctrl+B)", <b>B</b>, () => exec("bold"))}
        {btn("italic", "Nghiêng (Ctrl+I)", <i>I</i>, () => exec("italic"))}
        {btn("underline", "Gạch chân (Ctrl+U)", <u>U</u>, () => exec("underline"))}
        {btn("strikeThrough", "Gạch ngang", <s>S</s>, () => exec("strikeThrough"))}
        <span className="sep" />
        {btn("insertUnorderedList", "Danh sách gạch đầu dòng (gõ “- ” đầu dòng)", "• —", () => exec("insertUnorderedList"))}
        {btn("insertOrderedList", "Danh sách đánh số (gõ “1. ” đầu dòng)", "1.", () => exec("insertOrderedList"))}
        {article ? btn("quote", "Lưu ý / trích dẫn (gõ “> ” đầu dòng)", "❝", () => exec("formatBlock", state.block === "blockquote" ? "<p>" : "<blockquote>")) : null}
        <span className="sep" />
        {btn("link", "Chèn / sửa link (Ctrl+K)", "Link", link)}
        {btn("image", "Chèn ảnh (hoặc dán / kéo-thả ảnh vào bài)", "Ảnh", () => fileRef.current?.click())}
        {article ? btn("video", "Chèn video YouTube, Vimeo, Facebook, .mp4 (hoặc dán link video vào dòng trống)", "Video", video) : null}
        {article && videoEndpoint
          ? btn("videoUp", "Tải video MP4 từ máy lên (hoặc kéo-thả tệp video vào bài) · nên xuất MP4 H.264", "⬆ Tải video", () => videoRef.current?.click())
          : null}
        {article ? btn("hr", "Đường kẻ ngăn cách", "—", () => insertBlock("<hr>")) : null}
        <span className="sep" />
        {btn("removeFormat", "Xoá định dạng chữ", "Tx", () => exec("removeFormat"))}
        {btn("undo", "Hoàn tác (Ctrl+Z)", "↶", () => exec("undo"))}
        {btn("redo", "Làm lại (Ctrl+Y)", "↷", () => exec("redo"))}
        {article ? (
          <>
            <span className="grow" />
            {btn("full", full ? "Thu nhỏ (Esc)" : "Soạn toàn màn hình", full ? "⤡ Thu nhỏ" : "⤢ Toàn màn hình", () => setFull((f) => !f))}
          </>
        ) : null}
        <input
          ref={fileRef}
          type="file"
          accept={IMG_TYPES.join(",")}
          multiple
          hidden
          onChange={(e) => {
            const fs = Array.from(e.target.files ?? []);
            e.target.value = "";
            if (fs.length) void insertImages(fs);
          }}
        />
        <input
          ref={videoRef}
          type="file"
          accept=".mp4,.webm,video/mp4,video/webm"
          hidden
          onChange={(e) => {
            const fs = Array.from(e.target.files ?? []);
            e.target.value = "";
            if (fs.length) void insertVideos(fs);
          }}
        />
        {sel ? (
          <div className="rte-media" role="group" aria-label={isImg ? "Ảnh đang chọn" : "Video đang chọn"}>
            {isImg ? (
              <>
                <label>
                  Mô tả ảnh <span className="muted">(cho Google &amp; người khiếm thị)</span>
                  <input className="adm-input" value={alt} onChange={(e) => saveAlt(e.target.value)} maxLength={300} placeholder="VD: Xưởng in bao bì carton tại Bắc Ninh" />
                </label>
                {article && !sel.closest("figure")?.querySelector("figcaption") ? (
                  <button type="button" className="adm-btn sm" onClick={addCaption}>Thêm chú thích</button>
                ) : null}
              </>
            ) : (
              <span>Đã chọn video · gõ chú thích ngay dưới video</span>
            )}
            <button type="button" className="adm-btn sm danger" onClick={removeSel}>{isImg ? "Xoá ảnh" : "Xoá video"}</button>
            <button type="button" className="adm-btn sm" onClick={() => select(null)}>Xong</button>
          </div>
        ) : null}
      </div>
      <div
        id={id}
        ref={ref}
        className={empty ? "rte-body rich is-empty" : "rte-body rich"}
        contentEditable
        suppressContentEditableWarning
        role="textbox"
        aria-multiline="true"
        data-placeholder={placeholder}
        style={{ minHeight }}
        onInput={emit}
        onBlur={emit}
        onPaste={onPaste}
        onDrop={onDrop}
        onKeyDown={onKeyDown}
        onClick={onClick}
        onFocus={() => document.execCommand("defaultParagraphSeparator", false, "p")}
      />
      {uploading ? <div className="rte-status" role="status">Đang tải {uploading.what ?? "ảnh"} lên… {uploading.p}%{uploading.n > 1 ? ` (còn ${uploading.n} ${uploading.what ?? "ảnh"})` : ""}
          {uploading.what === "video" ? " · đừng đóng trang cho tới khi xong" : ""}</div> : null}
      {msg ? <div className="rte-err" role="alert">{msg}</div> : null}
    </div>
  );
}
