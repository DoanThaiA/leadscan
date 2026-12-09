"use client";

import { type ReactNode, useRef } from "react";

import { track } from "@/lib/track";

/** Bọc công cụ: đo "dùng công cụ" ở lần nhập / bấm đầu tiên trong trang (không đo mỗi phím gõ). */
export function ToolFrame({ slug, children }: { slug: string; children: ReactNode }) {
  const used = useRef(false);
  const once = () => {
    if (used.current) return;
    used.current = true;
    track("tool_use", { tool: slug });
  };
  return <div onInputCapture={once} onClickCapture={once}>{children}</div>;
}

/** Nút bước tiếp theo cuối trang công cụ — đo lượt bấm. */
export function CtaLink({ slug, href, children }: { slug: string; href: string; children: ReactNode }) {
  return <a className="btn btn-primary" href={href} onClick={() => track("cta", { tool: slug })}>{children}</a>;
}
