"use client";

import { type ReactNode, useState } from "react";

import { downloadExcel, type ExportDoc, fmtNum, parseNum } from "@/lib/tools";

/** Ô nhập số: hiện dấu chấm ngăn nghìn khi gõ ("1.250.000"), trả số cho công cụ. */
export function NumField({ label, value, onChange, suffix, hint, step, max, bare }: {
  label: string;
  /** Trong ô bảng: không hiện nhãn (nhãn thành aria-label) */
  bare?: boolean;
  value: number;
  onChange: (n: number) => void;
  suffix?: string;
  hint?: string;
  step?: "int" | "decimal";
  max?: number;
}) {
  const [text, setText] = useState(fmtNum(value, step === "decimal" ? 2 : 0));
  const [prev, setPrev] = useState(value);
  if (value !== prev) {  // giá trị đổi từ ngoài (vd điền sẵn giá phiếu) → cập nhật chữ trong ô
    setPrev(value);
    setText(fmtNum(value, step === "decimal" ? 2 : 0));
  }
  return (
    <label className={bare ? "tl-field bare" : "tl-field"}>
      {bare ? null : <span>{label}</span>}
      <span className="tl-input">
        <input
          aria-label={bare ? label : undefined}
          inputMode={step === "decimal" ? "decimal" : "numeric"}
          value={text}
          onChange={(e) => {
            const raw = e.target.value.replace(step === "decimal" ? /[^\d.,]/g : /[^\d.]/g, "");
            let n = parseNum(raw);
            if (max != null) n = Math.min(n, max);
            setText(step === "decimal" && /[.,]$|,\d*0$/.test(raw) ? raw : fmtNum(n, step === "decimal" ? 2 : 0));
            setPrev(n);
            onChange(n);
          }}
        />
        {suffix ? <em>{suffix}</em> : null}
      </span>
      {hint ? <small>{hint}</small> : null}
    </label>
  );
}

export function Results({ rows, highlight }: { rows: [string, ReactNode][]; highlight?: number }) {
  return (
    <dl className="tl-results">
      {rows.map(([k, v], i) => (
        <div key={k} className={i === highlight ? "hl" : undefined}><dt>{k}</dt><dd>{v}</dd></div>
      ))}
    </dl>
  );
}

/** Tải kết quả về Excel — cần đăng nhập (miễn phí); chưa đăng nhập thì mời đăng nhập, quay lại đúng trang công cụ. */
export function ExportButton({ doc, label = "Tải kết quả (Excel)" }: { doc: () => ExportDoc; label?: string }) {
  const [state, setState] = useState<"" | "busy" | "login">("");
  const [error, setError] = useState("");
  async function go() {
    setState("busy");
    setError("");
    try {
      setState((await downloadExcel(doc())) === "login" ? "login" : "");
    } catch (e) {
      setState("");
      setError(e instanceof Error ? e.message : "Không kết nối được máy chủ.");
    }
  }
  const next = typeof window === "undefined" ? "/cong-cu" : location.pathname;
  return (
    <div className="tl-export">
      <button type="button" className="btn btn-outline" onClick={go} disabled={state === "busy"}>{state === "busy" ? "Đang tạo tệp…" : `⬇ ${label}`}</button>
      {state === "login" ? (
        <span>
          Đăng nhập (miễn phí) để tải về. <a href={`/dang-nhap?next=${encodeURIComponent(next)}`}>Đăng nhập</a> ·{" "}
          <a href={`/?next=${encodeURIComponent(next)}#dang-ky`}>Tạo tài khoản</a>
        </span>
      ) : null}
      {error ? <span className="tl-err" role="alert">{error}</span> : null}
    </div>
  );
}
