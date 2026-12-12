"use client";

import { type FormEvent } from "react";
import { useAdmin } from "@/components/admin/AdminContext";
import { api } from "@/lib/admin/api";
import { type EpcProfile, meetingTime, memberApi } from "@/lib/epc-member-client";
import { ChapterSelect, EpcFlash, type ChapterOption, useEpcData } from "./EpcActivities";

type Ballot = { id: number; title: string; kind: "vote" | "election"; description: string; closes_at: string;
  status: "draft" | "open" | "closed"; options: { label: string; statement?: string }[]; eligible_count: number;
  counts: Record<string, number>; can_vote: boolean; can_nominate: boolean; choice: number | null };
type Case = { id: number; account_id: number; title: string; status: keyof typeof caseLabels; company?: string;
  notice: string; statement: string; decision: string; appeal: string; final_decision: string; reply_by: string | null; appeal_by: string | null };
const ballotLabel = { draft: "Chuẩn bị", open: "Đang mở", closed: "Đã kết thúc" };
const caseLabels = { submitted: "Đã tiếp nhận", noticed: "Chờ giải trình", stated: "Đã giải trình",
  decided: "Đã có quyết định", appealed: "Đã khiếu nại", final: "Đã có quyết định cuối cùng" };

function BallotInfo({ row }: { row: Ballot }) {
  return <>
    <h3>{row.title}</h3><p>{row.description}</p>
    <p>{row.kind === "vote" ? "Biểu quyết" : "Bầu cử"} · {ballotLabel[row.status]} · Hạn {meetingTime(row.closes_at)}</p>
    {row.status === "closed" ? <ul>{row.options.map((o, i) => <li key={i}>{o.label} · {row.counts[i] ?? 0} phiếu</li>)}</ul> : null}
  </>;
}

function NoteForm({ label, submitLabel, busy, submit }: { label: string; submitLabel: string; busy: boolean; submit: (text: string) => void }) {
  return <form className="ep-portal-form" onSubmit={(e) => {
    e.preventDefault();
    submit(String(new FormData(e.currentTarget).get("text")));
  }}>
    <label className="fld">{label}<textarea className="adm-input" required minLength={3} maxLength={6000} name="text" /></label>
    <button className="btn btn-outline" disabled={busy}>{submitLabel}</button>
  </form>;
}

function Ballots() {
  const d = useEpcData(() => memberApi.get<{ items: Ballot[] }>("/ballots"), "ballots");
  return <>
    <EpcFlash {...d} />
    {d.data?.items.length ? <ul className="ep-cards">{d.data.items.map((r) => <li className="ep-card" key={r.id}>
      <BallotInfo row={r} />
      {r.can_nominate ? <NoteForm label="Giới thiệu ứng viên và chương trình hành động" submitLabel="Gửi hoặc cập nhật ứng cử"
        busy={d.busy} submit={(text) => d.run(() => memberApi.post(`/ballots/${r.id}/nominate`, { text }), "Đã lưu hồ sơ ứng cử.")} /> : null}
      {r.can_vote ? <form onSubmit={(e) => {
        e.preventDefault();
        const choice = Number(new FormData(e.currentTarget).get("choice"));
        void d.run(() => memberApi.post(`/ballots/${r.id}/vote`, { choice }), "Đã ghi nhận phiếu của bạn.");
      }}>
        <fieldset><legend>Chọn một phương án</legend>
          {r.options.map((o, i) => <label key={i} className="fld">
            <span><input required type="radio" name="choice" value={i} /> {o.label}</span>{o.statement ? <span>{o.statement}</span> : null}
          </label>)}
        </fieldset>
        <button className="btn btn-primary" disabled={d.busy}>Gửi phiếu</button>
      </form> : r.choice !== null ? <p>Bạn đã bỏ phiếu.</p> : null}
    </li>)}</ul> : <p className="ep-note">Chi hội chưa có đợt biểu quyết hoặc ứng cử.</p>}
  </>;
}

function CaseInfo({ row }: { row: Case }) {
  const fields = [["Yêu cầu giải trình", row.notice], ["Giải trình", row.statement], ["Quyết định", row.decision],
    ["Khiếu nại", row.appeal], ["Quyết định cuối cùng", row.final_decision]];
  return <>
    <h3>{row.title}</h3><p>{caseLabels[row.status]}{row.company ? ` · ${row.company}` : ""}</p>
    {row.reply_by && row.status === "noticed" ? <p>Hạn giải trình {meetingTime(row.reply_by)}</p> : null}
    {row.appeal_by && row.status === "decided" ? <p>Hạn khiếu nại {meetingTime(row.appeal_by)}</p> : null}
    <dl>{fields.filter(([, value]) => value).map(([label, value]) => <div key={label}><dt><b>{label}</b></dt><dd style={{ whiteSpace: "pre-wrap" }}>{value}</dd></div>)}</dl>
  </>;
}

function caseBody(form: HTMLFormElement) {
  const f = Object.fromEntries(new FormData(form));
  return { ...f, chapter_id: Number(f.chapter_id), account_id: Number(f.account_id) || undefined };
}

function Cases({ profile }: { profile: EpcProfile }) {
  const d = useEpcData(() => memberApi.get<{ items: Case[] }>("/cases"), "my-cases");
  return <>
    <EpcFlash {...d} />
    {d.data?.items.length ? <ul className="ep-cards">{d.data.items.map((r) => {
      const action = r.status === "noticed" && r.reply_by && Date.parse(r.reply_by) >= Date.now() ? "statement"
        : r.status === "decided" && r.appeal_by && Date.parse(r.appeal_by) >= Date.now() ? "appeal" : null;
      return <li className="ep-card" key={r.id}><CaseInfo row={r} />
        {action ? <NoteForm label={action === "statement" ? "Nội dung giải trình" : "Lý do khiếu nại"}
          submitLabel={action === "statement" ? "Gửi giải trình" : "Gửi khiếu nại"} busy={d.busy} submit={(text) =>
            d.run(() => memberApi.post(`/cases/${r.id}/${action}`, { text }), "Đã tiếp nhận hồ sơ.")} /> : null}
      </li>;
    })}</ul> : null}
    <form className="form-card ep-form ep-portal-form" onSubmit={(e) => {
      e.preventDefault();
      const form = e.currentTarget;
      void d.run(async () => { await memberApi.post("/cases", caseBody(form)); form.reset(); }, "Đã tiếp nhận hồ sơ.");
    }}>
      <h2>Gửi hồ sơ mới</h2><ChapterSelect chapters={profile.chapters} />
      <label className="fld">Tiêu đề<input name="title" required maxLength={180} /></label>
      <label className="fld">Nội dung<textarea name="text" required minLength={3} maxLength={6000} /></label>
      <button className="btn btn-primary" disabled={d.busy}>Gửi hồ sơ</button>
    </form>
  </>;
}

export function EpcGovernanceContent({ path, profile }: { path: string; profile: EpcProfile }) {
  if (path === "/thanh-vien/bieu-quyet") return <Ballots />;
  if (path === "/thanh-vien/khieu-nai") return <Cases profile={profile} />;
  return null;
}

export function EpcBallotAdmin() {
  const { can } = useAdmin();
  const edit = can("epc_governance.edit");
  const d = useEpcData(() => api.get<{ chapters: ChapterOption[]; items: Ballot[] }>("/epc/ballots"), "admin-ballots");
  function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget, f = Object.fromEntries(new FormData(form));
    void d.run(async () => {
      await api.post("/epc/ballots", { ...f, chapter_id: Number(f.chapter_id), options: String(f.options).split("\n").map((s) => s.trim()).filter(Boolean),
        excluded_ids: String(f.excluded_ids).split(/[,\s]+/).filter(Boolean).map(Number) });
      form.reset();
    }, "Đã tạo đợt.");
  }
  return <>
    <div className="adm-head"><div><h1>Biểu quyết và bầu cử EPC</h1><p>Danh sách cử tri được ghi lại khi mở đợt.</p></div></div>
    <EpcFlash {...d} admin />
    {edit ? <div className="adm-card"><div className="hd"><h2>Tạo đợt</h2></div>
      <form className="adm-form bd" onSubmit={create}><ChapterSelect chapters={d.data?.chapters} />
        <label className="fld">Loại<select className="adm-input" name="kind"><option value="vote">Biểu quyết</option><option value="election">Bầu cử có ứng cử</option></select></label>
        <label className="fld">Tiêu đề<input className="adm-input" name="title" required maxLength={180} /></label>
        <label className="fld">Hạn bỏ phiếu theo giờ Việt Nam<input className="adm-input" name="closes_at" type="datetime-local" required /></label>
        <label className="fld full">Nội dung<textarea className="adm-input" name="description" required maxLength={5000} /></label>
        <label className="fld">Phương án biểu quyết, mỗi dòng một phương án<textarea className="adm-input" name="options" /></label>
        <label className="fld">Mã cử tri có xung đột lợi ích<input className="adm-input" name="excluded_ids" /></label>
        <button className="adm-btn primary" disabled={d.busy}>Tạo đợt</button>
      </form></div> : null}
    {d.data?.items.map((r) => <div key={r.id} className="adm-card"><div className="bd"><BallotInfo row={r} />
      {!!r.eligible_count ? <p>{r.eligible_count} cử tri</p> : null}
      {edit && r.status === "draft" ? <button className="adm-btn primary" disabled={d.busy} onClick={() =>
        d.run(() => api.post(`/epc/ballots/${r.id}/open`), "Đã mở biểu quyết.")}>Mở bỏ phiếu</button> : null}
    </div></div>)}
  </>;
}

export function EpcCaseAdmin() {
  const { can, user } = useAdmin();
  const edit = can("epc_governance.edit");
  const d = useEpcData(() => api.get<{ chapters: ChapterOption[]; items: Case[] }>("/epc/cases"), "admin-cases");
  return <>
    <div className="adm-head"><div><h1>Giải trình và khiếu nại EPC</h1><p>Theo dõi thời hạn, ý kiến hội viên và quyết định.</p></div></div>
    <EpcFlash {...d} admin />
    {edit ? <div className="adm-card"><div className="hd"><h2>Yêu cầu giải trình</h2></div>
      <form className="adm-form bd" onSubmit={(e) => {
        e.preventDefault();
        const form = e.currentTarget;
        void d.run(async () => { await api.post("/epc/cases", caseBody(form)); form.reset(); }, "Đã công bố yêu cầu trong cổng hội viên.");
      }}>
        <ChapterSelect chapters={d.data?.chapters} />
        <label className="fld">Mã tài khoản hội viên<input className="adm-input" name="account_id" type="number" min={1} required /></label>
        <label className="fld full">Tiêu đề<input className="adm-input" name="title" required maxLength={180} /></label>
        <label className="fld full">Nội dung cần giải trình<textarea className="adm-input" name="text" required maxLength={6000} /></label>
        <button className="adm-btn primary" disabled={d.busy}>Gửi yêu cầu</button>
      </form></div> : null}
    {d.data?.items.map((r) => {
      const action = r.status === "appealed" && user.role === "admin" ? "final"
        : ["submitted", "stated"].includes(r.status) || (r.status === "noticed" && r.reply_by && Date.parse(r.reply_by) < Date.now()) ? "decision" : null;
      return <details key={r.id} className="adm-card">
        <summary className="hd">{r.title} · {caseLabels[r.status]}</summary>
        <div className="bd"><CaseInfo row={r} />
          {edit && action ? <NoteForm label={action === "final" ? "Quyết định cuối cùng của Hội" : "Quyết định của Chi hội"} submitLabel="Lưu quyết định" busy={d.busy}
            submit={(text) => d.run(() => api.post(`/epc/cases/${r.id}/${action}`, { text }), "Đã lưu quyết định.")} /> : null}
        </div>
      </details>;
    })}
  </>;
}
