"use client";

import { useEffect, useState } from "react";

import { ExportButton, NumField, Results } from "@/components/tools/ui";
import { fmtNum, fmtPct, fmtVnd } from "@/lib/tools";

interface OppPrice {
  count: number;
  min: number;
  median: number;
  max: number;
}

/** ROI 1 phiếu cơ hội: lãi kỳ vọng = giá trị đơn × biên lãi × tỉ lệ chốt − (giá phiếu + chi phí theo đuổi). Giá phiếu điền sẵn theo sàn. */
export default function RoiTool() {
  const [price, setPrice] = useState(1_500_000);
  const [market, setMarket] = useState<OppPrice | null>(null);
  const [deal, setDeal] = useState(80_000_000);
  const [margin, setMargin] = useState(20);
  const [rate, setRate] = useState(20);
  const [extra, setExtra] = useState(1_000_000);

  useEffect(() => {
    fetch("/api/tools/meta", { credentials: "same-origin" })
      .then((r) => (r.ok ? r.json() : null))
      .then((m) => {
        if (m?.opp_price) {
          setMarket(m.opp_price);
          setPrice(m.opp_price.median);
        }
      })
      .catch(() => undefined);
  }, []);

  const spend = price + extra;
  const grossIfWon = (deal * margin) / 100;
  const expected = (grossIfWon * rate) / 100 - spend;
  const roi = spend > 0 ? (expected / spend) * 100 : 0;
  const breakEven = grossIfWon > 0 ? (spend / grossIfWon) * 100 : Infinity;

  const results: [string, string][] = [
    ["Tổng chi cho cơ hội", fmtVnd(spend)],
    ["Lãi gộp nếu chốt được", fmtVnd(grossIfWon)],
    ["Lãi kỳ vọng (đã tính tỉ lệ chốt)", fmtVnd(expected)],
    ["ROI kỳ vọng", fmtPct(roi, 0)],
    ["Tỉ lệ chốt hoà vốn", Number.isFinite(breakEven) ? fmtPct(Math.min(breakEven, 999)) : "—"],
  ];

  return (
    <div className="tl-tool tl-split">
      <div className="tl-form">
        <NumField label="Giá phiếu cơ hội" value={price} onChange={setPrice} suffix="đ"
          hint={market ? `${fmtNum(market.count)} cơ hội đang bán: ${fmtVnd(market.min)} – ${fmtVnd(market.max)}, trung vị ${fmtVnd(market.median)}.` : undefined} />
        <NumField label="Giá trị đơn hàng ước tính" value={deal} onChange={setDeal} suffix="đ" />
        <NumField label="Biên lợi nhuận gộp" value={margin} onChange={setMargin} suffix="%" step="decimal" max={100} />
        <NumField label="Tỉ lệ chốt bạn kỳ vọng" value={rate} onChange={setRate} suffix="%" step="decimal" max={100} />
        <NumField label="Chi phí theo đuổi (gặp, mẫu, đi lại)" value={extra} onChange={setExtra} suffix="đ" />
      </div>
      <div className="tl-panel">
        <Results rows={results} highlight={3} />
        <p className={expected > 0 ? "tl-verdict ok" : "tl-verdict"}>
          {expected > 0
            ? `Đáng mua nếu tỉ lệ chốt thực tế của bạn trên ${fmtPct(breakEven)}.`
            : `Chưa có lãi: cần tỉ lệ chốt trên ${Number.isFinite(breakEven) ? fmtPct(breakEven) : "—"} hoặc đơn hàng lớn hơn.`}
        </p>
        <ExportButton doc={() => ({
          tool: "roi-phieu-co-hoi", title: "ROI khi mua phiếu cơ hội",
          sections: [
            { title: "Số liệu nhập", rows: [
              { label: "Giá phiếu (đ)", value: price }, { label: "Giá trị đơn (đ)", value: deal }, { label: "Biên lãi gộp (%)", value: margin },
              { label: "Tỉ lệ chốt (%)", value: rate }, { label: "Chi phí theo đuổi (đ)", value: extra },
            ] },
            { title: "Kết quả", rows: results.map(([label, value]) => ({ label, value })) },
          ],
        })} />
      </div>
    </div>
  );
}
