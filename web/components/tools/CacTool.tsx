"use client";

import { useState } from "react";

import { ExportButton, NumField } from "@/components/tools/ui";
import { fmtNum, fmtVnd } from "@/lib/tools";

interface Channel {
  key: string;
  name: string;
  costLabel: string;
  cost: number;
  leads: number;
  rate: number;
}

const START: Channel[] = [
  { key: "sales", name: "Sales tự tìm khách", costLabel: "Chi phí sales / tháng (lương, đi lại, điện thoại)", cost: 15_000_000, leads: 200, rate: 2 },
  { key: "data", name: "Mua data doanh nghiệp", costLabel: "Tiền mua data + gọi điện", cost: 8_000_000, leads: 2_000, rate: 0.5 },
  { key: "fair", name: "Đi hội chợ, triển lãm", costLabel: "Gian hàng, đi lại, ấn phẩm", cost: 60_000_000, leads: 80, rate: 5 },
  { key: "opp", name: "Mua cơ hội trên LeadScan", costLabel: "Tiền mua phiếu cơ hội", cost: 10_000_000, leads: 6, rate: 25 },
];

const cacOf = (c: Channel) => {
  const won = (c.leads * c.rate) / 100;
  return won > 0 ? c.cost / won : Infinity;
};

/** CAC theo 4 kênh: chi phí kênh ÷ (số đầu mối × tỉ lệ chốt). */
export default function CacTool() {
  const [rows, setRows] = useState(START);
  const set = (i: number, patch: Partial<Channel>) => setRows((rs) => rs.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const cacs = rows.map(cacOf);
  const finite = cacs.filter(Number.isFinite);
  const best = finite.length ? cacs.indexOf(Math.min(...finite)) : -1;

  return (
    <div className="tl-tool">
      <div className="tl-channels">
        {rows.map((c, i) => (
          <fieldset key={c.key} className={i === best ? "tl-card best" : "tl-card"}>
            <legend>{c.name}{i === best ? <span className="tl-badge">Rẻ nhất</span> : null}</legend>
            <NumField label={c.costLabel} value={c.cost} onChange={(cost) => set(i, { cost })} suffix="đ" />
            <NumField label="Số đầu mối tiếp cận" value={c.leads} onChange={(leads) => set(i, { leads })} />
            <NumField label="Tỉ lệ chốt" value={c.rate} onChange={(rate) => set(i, { rate })} suffix="%" step="decimal" max={100} />
            <p className="tl-out">
              <span>Khách chốt được: <b>{fmtNum((c.leads * c.rate) / 100, 1)}</b></span>
              <span>Chi phí / 1 khách: <b>{Number.isFinite(cacs[i]) ? fmtVnd(cacs[i]) : "—"}</b></span>
            </p>
          </fieldset>
        ))}
      </div>
      <ExportButton doc={() => ({
        tool: "chi-phi-tim-khach", title: "So sánh chi phí tìm 1 khách hàng B2B (CAC)",
        tables: [{
          columns: ["Kênh", "Chi phí (đ)", "Số đầu mối", "Tỉ lệ chốt (%)", "Khách chốt", "CAC (đ / khách)"],
          rows: rows.map((c, i) => [c.name, c.cost, c.leads, c.rate, Math.round(((c.leads * c.rate) / 100) * 10) / 10, Number.isFinite(cacs[i]) ? Math.round(cacs[i]) : "—"]),
        }],
        notes: ["CAC = Chi phí kênh ÷ (Số đầu mối × Tỉ lệ chốt)."],
      })} />
    </div>
  );
}
