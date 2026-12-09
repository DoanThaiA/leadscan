"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import ResourcesNav from "@/components/admin/resources/ResourcesNav";
import { Skeleton } from "@/components/admin/ui";
import { api, errMsg, qs } from "@/lib/admin/api";
import { fmtDateTime, fmtNum } from "@/lib/admin/format";

type Metrics = Record<"views" | "viewers" | "plays" | "downloads" | "unlock_clicks" | "unlocks" | "points" | "asks" | "unanswered" | "signups" | "purchases", number>;

interface Stats {
  days: number;
  totals: Metrics;
  resources: (Metrics & { id: number; title: string; slug: string; access: string })[];
  tools: { slug: string; uses: number; users: number; exports: number }[];
  sources: { source: string; views: number }[];
  unanswered: { question: string; at: string; title: string; slug: string }[];
  tool_names: Record<string, string>;
}

const RANGES = [7, 30, 90, 180];
const pct = (a: number, b: number) => (b ? `${Math.round((a / b) * 1000) / 10}%` : "—");

/** Phễu thư viện: xem → tải → đăng ký → mở khoá → mua phiếu; công cụ dùng nhiều; nguồn truy cập; câu hỏi AI chưa trả lời được. */
export default function ResourceStatsPage() {
  const [days, setDays] = useState(30);
  const [d, setD] = useState<Stats | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    document.title = "Thống kê · Thư viện tài nguyên";
    setD(null);
    api.get<Stats>("/resource-stats" + qs({ days })).then(setD, (e) => setError(errMsg(e)));
  }, [days]);

  const t = d?.totals;
  const steps: [string, number, string][] = t ? [
    ["Người xem", t.viewers, `${fmtNum(t.views)} lượt xem`],
    ["Tải tệp", t.downloads, "lượt tải"],
    ["Đăng ký sau khi xem", t.signups, `${pct(t.signups, t.viewers)} người xem`],
    ["Mở khoá", t.unlocks, `${fmtNum(t.points)} điểm · ${pct(t.unlocks, t.unlock_clicks)} người bấm mở khoá`],
    ["Mua phiếu trong 7 ngày", t.purchases, "doanh nghiệp"],
  ] : [];

  return (
    <>
      <div className="adm-head">
        <div><h1>Thư viện tài nguyên</h1><p>Phễu theo tài liệu. Đăng ký / mua phiếu được tính khi cùng trình duyệt đã xem tài liệu trước đó.</p></div>
      </div>
      <ResourcesNav />
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}
      <div className="adm-tabs" style={{ padding: 0, marginBottom: 16 }}>
        {RANGES.map((n) => <button key={n} className={days === n ? "on" : undefined} onClick={() => setDays(n)}>{n} ngày</button>)}
      </div>
      {!d ? <Skeleton h={300} /> : (
        <>
          <div className="adm-grid rs-funnel">
            {steps.map(([label, n, sub]) => (
              <section key={label} className="adm-card adm-stat"><small>{label}</small><b>{fmtNum(n)}</b><span>{sub}</span></section>
            ))}
          </div>

          <section className="adm-card" style={{ marginTop: 16 }}>
            <div className="hd"><h2>Theo tài liệu</h2><span className="sub">Xếp theo đăng ký, mở khoá, mua phiếu, lượt xem</span></div>
            {!d.resources.length ? <div className="adm-empty">Chưa có lượt xem nào trong {d.days} ngày.</div> : (
              <div className="adm-table-wrap">
                <table className="adm-table">
                  <thead><tr><th>Tài liệu</th><th>Xem</th><th>Người xem</th><th>Phát video</th><th>Tải</th><th>Hỏi AI</th><th>Bấm mở khoá</th><th>Mở khoá</th><th>Đăng ký</th><th>Mua phiếu</th></tr></thead>
                  <tbody>
                    {d.resources.map((r) => (
                      <tr key={r.id}>
                        <td><Link className="name" href={`/admin/tai-nguyen/${r.id}`}>{r.title}</Link>{r.access === "points" ? <div className="sub">Trả điểm</div> : null}</td>
                        <td>{fmtNum(r.views)}</td><td>{fmtNum(r.viewers)}</td><td>{fmtNum(r.plays)}</td><td>{fmtNum(r.downloads)}</td>
                        <td>{fmtNum(r.asks)}{r.unanswered ? <div className="sub">{r.unanswered} chưa trả lời được</div> : null}</td>
                        <td>{fmtNum(r.unlock_clicks)}</td>
                        <td>{fmtNum(r.unlocks)}{r.points ? <div className="sub">{fmtNum(r.points)} điểm</div> : null}</td>
                        <td><b>{fmtNum(r.signups)}</b></td><td>{fmtNum(r.purchases)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <div className="adm-grid side" style={{ marginTop: 16 }}>
            <section className="adm-card">
              <div className="hd"><h2>Công cụ miễn phí</h2></div>
              {!d.tools.length ? <div className="adm-empty">Chưa có lượt dùng.</div> : (
                <table className="adm-table">
                  <thead><tr><th>Công cụ</th><th>Lượt dùng</th><th>Người dùng</th><th>Tải kết quả</th></tr></thead>
                  <tbody>
                    {d.tools.map((x) => (
                      <tr key={x.slug}>
                        <td><a className="name" href={`/cong-cu/${x.slug}`} target="_blank" rel="noreferrer">{d.tool_names[x.slug] ?? x.slug}</a></td>
                        <td>{fmtNum(x.uses)}</td><td>{fmtNum(x.users)}</td><td>{fmtNum(x.exports)} <span className="sub">({pct(x.exports, x.users)})</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
            <section className="adm-card">
              <div className="hd"><h2>Nguồn truy cập</h2></div>
              {!d.sources.length ? <div className="adm-empty">Chưa có dữ liệu nguồn.</div> : (
                <table className="adm-table"><tbody>{d.sources.map((s) => <tr key={s.source}><td>{s.source}</td><td>{fmtNum(s.views)}</td></tr>)}</tbody></table>
              )}
            </section>
          </div>

          <section className="adm-card" style={{ marginTop: 16 }}>
            <div className="hd"><h2>Câu hỏi AI chưa trả lời được</h2><span className="sub">Gợi ý nội dung nên bổ sung vào tài liệu</span></div>
            {!d.unanswered.length ? <div className="adm-empty">Không có.</div> : (
              <table className="adm-table">
                <tbody>
                  {d.unanswered.map((q, i) => (
                    <tr key={i}><td>{q.question}</td><td className="sub">{q.title}</td><td style={{ whiteSpace: "nowrap" }}>{fmtDateTime(q.at)}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}
    </>
  );
}
