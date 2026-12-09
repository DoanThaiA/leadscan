"use client";

import { useState } from "react";

import { ExportButton, NumField, Results } from "@/components/tools/ui";
import { fmtNum, fmtVnd } from "@/lib/tools";

/** LTV = giá trị đơn × biên lãi gộp × số đơn / năm × số năm; hoàn vốn = CAC ÷ lãi gộp mỗi tháng. */
export default function LtvTool() {
  const [order, setOrder] = useState(50_000_000);
  const [margin, setMargin] = useState(25);
  const [perYear, setPerYear] = useState(6);
  const [years, setYears] = useState(3);
  const [cac, setCac] = useState(10_000_000);

  const profitPerOrder = (order * margin) / 100;
  const ltv = profitPerOrder * perYear * years;
  const monthly = (profitPerOrder * perYear) / 12;
  const payback = monthly > 0 ? cac / monthly : Infinity;
  const ratio = cac > 0 ? ltv / cac : Infinity;
  const verdict = ratio >= 3 ? "Kênh tìm khách hiệu quả" : ratio >= 1 ? "Có lãi nhưng mỏng — xem lại chi phí tìm khách" : "Đang lỗ trên mỗi khách";

  const results: [string, string][] = [
    ["Lãi gộp mỗi đơn", fmtVnd(profitPerOrder)],
    ["Giá trị vòng đời khách (LTV)", fmtVnd(ltv)],
    ["LTV / CAC", Number.isFinite(ratio) ? `${fmtNum(ratio, 1)} lần` : "—"],
    ["Thời gian hoàn vốn", Number.isFinite(payback) ? `${fmtNum(payback, 1)} tháng` : "Không hoàn vốn"],
  ];

  return (
    <div className="tl-tool tl-split">
      <div className="tl-form">
        <NumField label="Giá trị trung bình 1 đơn hàng" value={order} onChange={setOrder} suffix="đ" />
        <NumField label="Biên lợi nhuận gộp" value={margin} onChange={setMargin} suffix="%" step="decimal" max={100} />
        <NumField label="Số đơn khách đặt mỗi năm" value={perYear} onChange={setPerYear} step="decimal" />
        <NumField label="Số năm khách tiếp tục mua" value={years} onChange={setYears} step="decimal" />
        <NumField label="Chi phí để có 1 khách (CAC)" value={cac} onChange={setCac} suffix="đ" hint="Chưa biết? Tính ở công cụ Chi phí tìm khách." />
      </div>
      <div className="tl-panel">
        <Results rows={results} highlight={1} />
        <p className={ratio >= 3 ? "tl-verdict ok" : "tl-verdict"}>{verdict}</p>
        <ExportButton doc={() => ({
          tool: "gia-tri-vong-doi-khach", title: "Giá trị vòng đời khách (LTV) & thời gian hoàn vốn",
          sections: [
            { title: "Số liệu nhập", rows: [
              { label: "Giá trị 1 đơn (đ)", value: order }, { label: "Biên lãi gộp (%)", value: margin },
              { label: "Số đơn / năm", value: perYear }, { label: "Số năm mua", value: years }, { label: "CAC (đ)", value: cac },
            ] },
            { title: "Kết quả", rows: results.map(([label, value]) => ({ label, value })) },
          ],
          notes: [verdict],
        })} />
      </div>
    </div>
  );
}
