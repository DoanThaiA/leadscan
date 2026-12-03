"use client";

import { type ClipboardEvent, type DragEvent, type ReactNode, useEffect, useRef, useState } from "react";

import { cleanPastedHtml, dataUrlToFile, mdToHtml } from "@/lib/richHtml";

import { uploadErr, uploadImage } from "./CoverImageField";

const IMG_TYPES = ["image/jpeg", "image/png", "image/webp"];
const BLOCKS = [
  ["p", "Đoạn văn"],
  ["h3", "Tiêu đề"],
  ["h4", "Tiêu đề nhỏ"],
  ["blockquote", "Trích dẫn"],
] as const;
const MARKS = ["bold", "italic", "underline", "strikeThrough", "insertUnorderedList", "insertOrderedList"] as const;

const escAttr = (s: string) => s.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");

/** Trình soạn thảo kiểu WordPress: thanh công cụ (tiêu đề, đậm, nghiêng, danh sách, link, ảnh), dán / kéo-thả ảnh
 *  là tự tải lên kho ảnh (Cloudflare R2) rồi chèn vào bài. Giá trị là HTML; backend lọc lại trước khi lưu.
 *  Nội dung kiểu cũ (## / - / **) được đổi sang HTML khi mở. */
export function RichEditor({
  id,
  value,
  onChange,
  placeholder,
  uploadEndpoint,
  minHeight = 220,
}: {
  id: string;
  value: string;
  onChange: (html: string) => void;
  placeholder?: string;
  uploadEndpoint: string;
  minHeight?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const range = useRef<Range | null>(null);
  const [state, setState] = useState<{ block: string; on: Set<string> }>({ block: "p", on: new Set() });
  const [uploading, setUploading] = useState<{ n: number; p: number } | null>(null);
  const [msg, setMsg] = useState("");
  const [empty, setEmpty] = useState(!value.trim());

  // nội dung ban đầu đặt 1 lần; sau đó ô soạn thảo tự giữ (không render lại từ value để không mất con trỏ)
  useEffect(() => {
    if (ref.current) ref.current.innerHTML = mdToHtml(value);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const onSel = () => {
      const el = ref.current;
      const sel = document.getSelection();
      if (!el || !sel?.rangeCount || !el.contains(sel.anchorNode)) return;
      range.current = sel.getRangeAt(0).cloneRange();
      const on = new Set<string>();
      for (const m of MARKS) if (document.queryCommandState(m)) on.add(m);
      let n: Node | null = sel.anchorNode;
      while (n && n !== el && !(n instanceof HTMLElement && /^(P|H3|H4|BLOCKQUOTE)$/.test(n.tagName))) n = n.parentNode;
      if (sel.anchorNode && (sel.anchorNode instanceof Element ? sel.anchorNode : sel.anchorNode.parentElement)?.closest("a")) on.add("link");
      setState({ block: n instanceof HTMLElement && n !== el ? n.tagName.toLowerCase() : "p", on });
    };
    document.addEventListener("selectionchange", onSel);
    return () => document.removeEventListener("selectionchange", onSel);
  }, []);

  const emit = () => {
    const el = ref.current;
    if (!el) return;
    const isEmpty = !el.textContent?.trim() && !el.querySelector("img");
    setEmpty(isEmpty);
    onChange(isEmpty ? "" : el.innerHTML);
  };

  /** Đưa con trỏ về chỗ đã chọn trong ô soạn thảo (bấm nút trên thanh công cụ làm mất focus). */
  const restore = () => {
    const el = ref.current!;
    el.focus();
    const sel = document.getSelection();
    if (range.current && el.contains(range.current.startContainer)) {
      sel?.removeAllRanges();
      sel?.addRange(range.current);
    } else {
      const r = document.createRange();
      r.selectNodeContents(el);
      r.collapse(false);
      sel?.removeAllRanges();
      sel?.addRange(r);
    }
  };

  const exec = (cmd: string, arg?: string) => {
    restore();
    document.execCommand("defaultParagraphSeparator", false, "p");
    document.execCommand(cmd, false, arg);
    emit();
  };

  const link = () => {
    const raw = window.prompt("Dán đường dẫn (https://…). Để trống = bỏ link.", "");
    if (raw === null) return;
    const url = raw.trim();
    if (!url) return exec("unlink");
    exec("createLink", /^(https?:\/\/|\/|mailto:|tel:)/i.test(url) ? url : `https://${url}`);
  };

  async function insertImages(files: File[]) {
    const ok = files.filter((f) => IMG_TYPES.includes(f.type));
    setMsg(ok.length < files.length ? "Chỉ chèn được ảnh JPG, PNG hoặc WebP." : "");
    for (const [i, f] of ok.entries()) {
      setUploading({ n: ok.length - i, p: 0 });
      try {
        const url = await uploadImage(uploadEndpoint, f, (p) => setUploading({ n: ok.length - i, p }));
        exec("insertHTML", `<img src="${escAttr(url)}" alt="">`);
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
    const files = Array.from(cd.files).filter((f) => f.type.startsWith("image/"));
    const html = cd.getData("text/html");
    const htmlText = html ? new DOMParser().parseFromString(html, "text/html").body.textContent?.trim() : "";
    if (files.length && !htmlText) {
      // ảnh chụp màn hình / "Sao chép hình ảnh" → tải lên R2 rồi chèn
      e.preventDefault();
      void insertImages(files);
      return;
    }
    if (html) {
      e.preventDefault();
      const { html: clean, dataImages } = cleanPastedHtml(html);
      exec("insertHTML", clean);
      if (dataImages.length) {
        ref.current!.querySelectorAll<HTMLImageElement>("img[data-paste]").forEach((img) => (img.src = dataImages[Number(img.dataset.paste)]));
        void uploadPasted(dataImages);
      }
      return;
    }
    // chữ thuần: giữ xuống dòng, bỏ định dạng
    const text = cd.getData("text/plain");
    if (text) {
      e.preventDefault();
      exec("insertText", text);
    }
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    const files = Array.from(e.dataTransfer.files).filter((f) => f.type.startsWith("image/"));
    if (!files.length) return;
    e.preventDefault();
    const r = document.caretRangeFromPoint?.(e.clientX, e.clientY);
    if (r) range.current = r;
    void insertImages(files);
  };

  const btn = (key: string, title: string, label: ReactNode, onClick: () => void) => (
    <button
      type="button"
      className={state.on.has(key) ? "on" : undefined}
      title={title}
      aria-label={title}
      aria-pressed={MARKS.includes(key as (typeof MARKS)[number]) ? state.on.has(key) : undefined}
      onMouseDown={(e) => e.preventDefault()}
      onClick={onClick}
    >
      {label}
    </button>
  );

  return (
    <div className="rte">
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
        {btn("insertUnorderedList", "Danh sách gạch đầu dòng", "• —", () => exec("insertUnorderedList"))}
        {btn("insertOrderedList", "Danh sách đánh số", "1.", () => exec("insertOrderedList"))}
        <span className="sep" />
        {btn("link", "Chèn / sửa link", "Link", link)}
        {btn("image", "Chèn ảnh (hoặc dán / kéo-thả ảnh vào bài)", "Ảnh", () => fileRef.current?.click())}
        <span className="sep" />
        {btn("removeFormat", "Xoá định dạng chữ", "Tx", () => exec("removeFormat"))}
        {btn("undo", "Hoàn tác (Ctrl+Z)", "↶", () => exec("undo"))}
        {btn("redo", "Làm lại (Ctrl+Y)", "↷", () => exec("redo"))}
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
        onFocus={() => document.execCommand("defaultParagraphSeparator", false, "p")}
      />
      {uploading ? <div className="rte-status" role="status">Đang tải ảnh lên… {uploading.p}%{uploading.n > 1 ? ` (còn ${uploading.n} ảnh)` : ""}</div> : null}
      {msg ? <div className="rte-err" role="alert">{msg}</div> : null}
    </div>
  );
}
