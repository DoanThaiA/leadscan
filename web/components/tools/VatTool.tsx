"use client";

import { useState } from "react";

import { ExportButton, NumField, Results } from "@/components/tools/ui";
import { fmtVnd, vndInWords } from "@/lib/tools";

const RATES = [0, 5, 8, 10];

/** Thuế GTGT: cộng thuế vào giá chưa thuế, hoặc tách thuế khỏi giá đã có thuế. */
export default function VatTool() {
  const [mode, setMode] = useState<"add" | "split">("add");
  const [amount, setAmount] = useState(10_000_000);
  const [rate, setRate] = useState(10);

  const base = mode === "add" ? amount : Math.round(amount / (1 + rate / 100));
  const tax = mode === "add" ? Math.round((amount * rate) / 100) : amount - base;
  const total = base + tax;
  const results: [string, string][] = [["Giá chưa thuế", fmtVnd(base)], [`Tiền thuế GTGT ${rate}%`, fmtVnd(tax)], ["Tổng tiền thanh toán", fmtVnd(total)]];

  return (
    <div className="tl-tool tl-split">
      <div className="tl-form">
        <div className="tl-seg" role="radiogroup" aria-label="Cách tính">
          <button type="button" role="radio" aria-checked={mode === "add"} onClick={() => setMode("add")}>Cộng thuế vào giá</button>
          <button type="button" role="radio" aria-checked={mode === "split"} onClick={() => setMode("split")}>Tách thuế từ giá</button>
        </div>
        <NumField label={mode === "add" ? "Giá chưa thuế" : "Giá đã có thuế"} value={amount} onChange={setAmount} suffix="đ" />
        <div className="tl-field">
          <span>Thuế suất</span>
          <div className="tl-seg" role="radiogroup" aria-label="Thuế suất">
            {RATES.map((r) => <button key={r} type="button" role="radio" aria-checked={rate === r} onClick={() => setRate(r)}>{r}%</button>)}
          </div>
        </div>
      </div>
      <div className="tl-panel">
        <Results rows={results} highlight={2} />
        <p className="tl-words">Bằng chữ: <i>{vndInWords(total)}</i></p>
        <ExportButton doc={() => ({
          tool: "thue-gtgt", title: "Tính thuế GTGT",
          sections: [{ title: "Kết quả", rows: [
            { label: "Giá chưa thuế (đ)", value: base }, { label: "Thuế suất (%)", value: rate }, { label: "Tiền thuế (đ)", value: tax },
            { label: "Tổng tiền (đ)", value: total }, { label: "Bằng chữ", value: vndInWords(total) },
          ] }],
        })} />
      </div>
    </div>
  );
}
