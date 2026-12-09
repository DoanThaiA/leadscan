"use client";

import { type FormEvent, useState } from "react";

import { ExportButton, Results } from "@/components/tools/ui";
import { type BusinessInfo, lookupBusiness } from "@/lib/business-lookup";

/** Tra cứu doanh nghiệp theo MST: trình duyệt gọi thẳng API công khai VietQR, LeadScan không lưu mã đã tra. */
export default function TaxLookupTool() {
  const [code, setCode] = useState("");
  const [info, setInfo] = useState<BusinessInfo | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function find(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const r = await lookupBusiness(code);
    setBusy(false);
    if (r.ok) setInfo(r.data);
    else {
      setInfo(null);
      setError(r.message);
    }
  }

  const rows: [string, string][] = info ? [
    ["Mã số thuế", info.taxCode], ["Tên doanh nghiệp", info.name], ...(info.internationalName ? [["Tên quốc tế", info.internationalName] as [string, string]] : []),
    ["Địa chỉ", info.address], ["Tỉnh / thành", info.province || "—"], ["Tình trạng", info.status || "—"],
  ] : [];

  return (
    <div className="tl-tool">
      <form className="tl-search" onSubmit={find}>
        <input value={code} onChange={(e) => setCode(e.target.value)} placeholder="Nhập mã số thuế, vd 0101234567" inputMode="numeric" maxLength={20} aria-label="Mã số thuế" />
        <button className="btn btn-primary" disabled={busy || code.trim().length < 10}>{busy ? "Đang tra…" : "Tra cứu"}</button>
      </form>
      {error ? <p className="tl-err" role="alert">{error}</p> : null}
      {info ? (
        <div className="tl-panel">
          <p className={info.active ? "tl-verdict ok" : "tl-verdict"}>{info.active ? "✓ Doanh nghiệp đang hoạt động" : `⚠ ${info.status || "Không còn hoạt động"} — kiểm tra kỹ trước khi giao dịch`}</p>
          <Results rows={rows} />
          <ExportButton label="Tải thông tin (Excel)" doc={() => ({
            tool: "tra-cuu-mst", title: `Thông tin doanh nghiệp ${info.taxCode}`,
            sections: [{ title: info.name, rows: rows.map(([label, value]) => ({ label, value })) }],
            notes: ["Nguồn: VietQR (tổng hợp từ cơ quan thuế), tra lúc " + new Date().toLocaleString("vi-VN") + "."],
          })} />
        </div>
      ) : null}
    </div>
  );
}
