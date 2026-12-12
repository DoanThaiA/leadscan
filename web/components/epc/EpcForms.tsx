"use client";

import { type FormEvent, type InputHTMLAttributes, useEffect, useRef, useState } from "react";

import { type EpcChapter, type EpcGuestEvent, type EpcSeat, guestEventLabel, TIERS } from "@/lib/epc";

type Errors = Record<string, string>;
type Reply = { ok?: boolean; message?: string; code?: string; fields?: Errors };

const BLANK = {
  tier: "factory", chapter_id: "", seat_id: "", guest_event_id: "", industry: "", company: "", tax_code: "", website: "", address: "",
  full_name: "", position: "", phone: "", email: "", referrer: "", message: "", website_url: "",
};
type Values = typeof BLANK;

const seatLabel = (s: EpcSeat) => [s.vsic, s.name, s.segment].filter(Boolean).join(" · ");

/** Form nộp đơn hội viên (kind="member") và đăng ký dự thử (kind="guest"). ?ghe=<id> chọn sẵn ghế. */
export function ApplyForm({ kind, chapters, seats, guestEvents, consentText }: {
  kind: "member" | "guest"; chapters: EpcChapter[]; seats: EpcSeat[]; guestEvents: EpcGuestEvent[]; consentText: string;
}) {
  const member = kind === "member";
  const [v, setV] = useState<Values>(BLANK);
  const [founding, setFounding] = useState(false);
  const [consent, setConsent] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [code, setCode] = useState("");
  const started = useRef(0);
  const form = useRef<HTMLFormElement>(null);
  const done = useRef<HTMLDivElement>(null);
  const selectedSeat = seats.find((s) => String(s.id) === v.seat_id);
  const waitlist = selectedSeat?.status === "taken";

  useEffect(() => {
    started.current = Date.now();
    const seat = seats.find((s) => String(s.id) === new URLSearchParams(location.search).get("ghe"));
    if (member && seat) setV((s) => ({ ...s, tier: seat.kind, seat_id: String(seat.id), chapter_id: String(seat.chapter_id) }));
  }, [member, seats]);

  useEffect(() => {
    if (code) done.current?.focus();
  }, [code]);

  const set = (k: keyof Values) => (e: { target: { value: string } }) => {
    const val = e.target.value;
    // đổi hạng / Chi hội → ghế đã chọn có thể không còn hợp lệ
    setV((s) => ({ ...s, [k]: val, ...(k === "tier" || k === "chapter_id" ? { seat_id: "" } : {}) }));
    setErrors(({ [k]: _, ...rest }) => rest);
  };

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setMsg("");
    try {
      const body = {
        ...v, founding, consent, chapter_id: Number(v.chapter_id) || null, seat_id: Number(v.seat_id) || null,
        guest_event_id: Number(v.guest_event_id) || null, waiting_for_seat: waitlist,
        elapsed_ms: Date.now() - started.current,
      };
      const r = await fetch(member ? "/api/epc/applications" : "/api/epc/guests", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      const d = (await r.json().catch(() => ({}))) as Reply;
      if (r.ok && d.ok) {
        setCode(d.code || "—");
        return;
      }
      setErrors(d.fields ?? {});
      setMsg(d.message || "Chưa gửi được, vui lòng thử lại.");
      window.setTimeout(() => (form.current?.querySelector<HTMLElement>("[aria-invalid=true]") ?? form.current)?.scrollIntoView({ block: "center", behavior: "smooth" }), 0);
    } catch {
      setMsg("Không kết nối được máy chủ. Kiểm tra mạng và thử lại.");
    } finally {
      setBusy(false);
    }
  }

  const bind = (k: keyof Values) => ({
    id: `ep-${k}`, value: v[k], onChange: set(k), "aria-invalid": !!errors[k] || undefined, "aria-describedby": errors[k] ? `ep-${k}-e` : undefined,
  });
  const err = (k: string) => (errors[k] ? <span className="err show" id={`ep-${k}-e`}>{errors[k]}</span> : null);
  const input = (k: keyof Values, label: string, opt: { req?: boolean; full?: boolean; hint?: string } & InputHTMLAttributes<HTMLInputElement> = {}) => {
    const { req, full, hint, ...rest } = opt;
    return (
      <div className={full ? "fld full" : "fld"}>
        <label htmlFor={`ep-${k}`}>{label}{req ? <span className="req"> *</span> : null}</label>
        <input type="text" required={req} {...bind(k)} {...rest} />
        {hint ? <span className="hint">{hint}</span> : null}
        {err(k)}
      </div>
    );
  };

  if (code)
    return (
      <div className="form-card ep-form">
        <div className="reg-done show" ref={done} tabIndex={-1}>
          <div className="tick"><svg className="icon" aria-hidden="true"><use href="#i-check" /></svg></div>
          <h3>{waitlist ? "Đã nhận đăng ký chờ ghế" : member ? "Đã nhận đơn" : "Đã nhận đăng ký dự thử"}</h3>
          <p>Lưu lại mã đơn này. Bạn cần mã và số điện thoại <span style={{ whiteSpace: "nowrap" }}>{v.phone}</span> để tra cứu trạng thái.</p>
          <div className="reg-code">{code}</div>
          <div><a className="btn btn-outline" href="/gia-nhap/tra-cuu">Tra cứu đơn</a></div>
        </div>
      </div>
    );

  const choices = seats.filter((s) => s.kind === v.tier && (!v.chapter_id || s.chapter_id === Number(v.chapter_id)));

  return (
    <form className="form-card ep-form" ref={form} onSubmit={submit} noValidate>
      <div className={msg ? "form-alert show" : "form-alert"} role="alert">{msg}</div>

      {!member && guestEvents.length ? (
        <div className="fld full">
          <label htmlFor="ep-guest_event_id">Phiên dự thử <span className="req">*</span></label>
          <select {...bind("guest_event_id")} required>
            <option value="">Chọn phiên</option>
            {guestEvents.map((event) => <option key={event.id} value={event.id}>{guestEventLabel(event)}</option>)}
          </select>
          {err("guest_event_id")}
        </div>
      ) : null}
      {member ? (
        <fieldset className="fs">
          <legend>Hạng hội viên và phân ngành</legend>
          <div className="fgrid">
            <div className="fld full">
              <span className="lbl">Hạng hội viên <span className="req">*</span></span>
              <div className="checks">
                {Object.entries(TIERS).map(([k, name]) => (
                  <label key={k}><input type="radio" name="tier" value={k} checked={v.tier === k} onChange={set("tier")} /><span>{name}</span></label>
                ))}
              </div>
            </div>
            {chapters.length ? (
              <div className="fld">
                <label htmlFor="ep-chapter_id">Chi hội</label>
                <select {...bind("chapter_id")}><option value="">Chưa chọn</option>{chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
                {err("chapter_id")}
              </div>
            ) : null}
            {choices.length ? (
              <div className="fld">
                <label htmlFor="ep-seat_id">Ghế phân ngành</label>
                <select {...bind("seat_id")}>
                  <option value="">Tự mô tả phân ngành</option>
                  {choices.map((s) => (
                    <option key={s.id} value={s.id}>
                      {seatLabel(s)}{v.chapter_id ? "" : ` (${chapters.find((c) => c.id === s.chapter_id)?.name})`}{s.status === "held" ? " – đang giữ chỗ" : s.status === "taken" ? " – đăng ký chờ" : ""}
                    </option>
                  ))}
                </select>
                {waitlist ? <span className="hint">Ban thư ký có thể chuyển hồ sơ sang xét duyệt khi có ghế trống.</span> : null}
                {err("seat_id")}
              </div>
            ) : null}
            {v.seat_id ? null : input("industry", "Phân ngành hoặc nhóm giải pháp", { req: true, full: true, maxLength: 300, hint: "Ghi mã VSIC cấp 4 nếu biết, kèm sản phẩm chính." })}
            <label className="agree fld full ep-check"><input type="checkbox" checked={founding} onChange={(e) => setFounding(e.target.checked)} />Đề nghị xét suất hội viên sáng lập</label>
          </div>
        </fieldset>
      ) : null}

      <fieldset className="fs">
        <legend>Doanh nghiệp</legend>
        <div className="fgrid">
          {input("company", "Tên doanh nghiệp", { req: true, full: true, maxLength: 255, autoComplete: "organization" })}
          {member ? (
            <>
              {input("tax_code", "Mã số thuế", { req: v.tier !== "international", maxLength: 20 })}
              {input("website", "Website", { maxLength: 255 })}
              {input("address", "Địa chỉ nhà máy hoặc trụ sở", { full: true, maxLength: 300 })}
            </>
          ) : (
            <>
              {input("industry", "Ngành nghề", { full: !chapters.length, maxLength: 300 })}
              {chapters.length ? (
                <div className="fld">
                  <label htmlFor="ep-chapter_id">Chi hội muốn dự</label>
                  <select {...bind("chapter_id")}><option value="">Chưa chọn</option>{chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
                  {err("chapter_id")}
                </div>
              ) : null}
            </>
          )}
        </div>
      </fieldset>

      <fieldset className="fs">
        <legend>Người đại diện</legend>
        <div className="fgrid">
          {input("full_name", "Họ và tên", { req: true, maxLength: 150, autoComplete: "name" })}
          {input("position", "Chức danh", { maxLength: 150, autoComplete: "organization-title" })}
          {input("phone", "Số điện thoại", { req: true, type: "tel", maxLength: 30, autoComplete: "tel", hint: "Số quốc tế cần dấu + và mã quốc gia." })}
          {input("email", "Email", { req: true, type: "email", maxLength: 150, autoComplete: "email" })}
          {input("referrer", "Hội viên giới thiệu hoặc đơn vị đề cử", {
            full: true, req: member, maxLength: 200,
            hint: member ? "Ghi tên hội viên EPC hiện hữu đã giới thiệu bạn, hoặc ghi đơn vị đề cử là EPC hay Hội." : undefined,
          })}
          <div className="fld full">
            <label htmlFor="ep-message">Lời nhắn</label>
            <textarea {...bind("message")} maxLength={3000} />
            {err("message")}
          </div>
        </div>
      </fieldset>

      <div className="hp" aria-hidden="true"><label>Bỏ trống ô này<input type="text" tabIndex={-1} autoComplete="off" value={v.website_url} onChange={set("website_url")} /></label></div>
      <label className="agree"><input type="checkbox" checked={consent} aria-invalid={!!errors.consent || undefined} onChange={(e) => { setConsent(e.target.checked); setErrors(({ consent: _, ...rest }) => rest); }} /><span>{consentText}</span></label>
      {err("consent")}
      <div className="form-actions"><button className="btn btn-primary" disabled={busy}>{busy ? "Đang gửi…" : member ? "Nộp đơn" : "Đăng ký dự thử"}</button></div>
    </form>
  );
}

interface Found { code: string; kind: string; status: string; status_name: string; company: string; tier_name: string; guest_event_title: string; note: string; created_at: string; due_at: string | null; waiting_for_seat: boolean }

const day = (s: string) => new Date(s).toLocaleDateString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" });

export function LookupForm() {
  const [code, setCode] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [d, setD] = useState<Found | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg("");
    setD(null);
    try {
      const r = await fetch("/api/epc/lookup", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code, phone }) });
      const x = await r.json().catch(() => ({}));
      if (r.ok) setD(x as Found);
      else setMsg(typeof x.detail === "string" ? x.detail : "Chưa tra cứu được, vui lòng thử lại.");
    } catch {
      setMsg("Không kết nối được máy chủ. Kiểm tra mạng và thử lại.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="form-card ep-form ep-lookup">
      <form onSubmit={submit}>
        <div className={msg ? "form-alert show" : "form-alert"} role="alert">{msg}</div>
        <div className="fgrid">
          <div className="fld"><label htmlFor="lk-code">Mã đơn</label><input id="lk-code" type="text" required value={code} onChange={(e) => setCode(e.target.value)} placeholder="EPC-XXXXXXXX" maxLength={30} /></div>
          <div className="fld"><label htmlFor="lk-phone">Số điện thoại</label><input id="lk-phone" type="tel" required value={phone} onChange={(e) => setPhone(e.target.value)} maxLength={30} /></div>
        </div>
        <div className="form-actions"><button className="btn btn-primary" disabled={busy}>{busy ? "Đang tra cứu…" : "Tra cứu"}</button></div>
      </form>
      {d ? (
        <dl className="ep-contact" role="status">
          <div><dt>Trạng thái</dt><dd><b>{d.waiting_for_seat ? "Đang chờ ghế" : d.status_name}</b></dd></div>
          <div><dt>Đơn</dt><dd>{d.code}, {d.kind === "guest" ? "đăng ký dự thử" : d.tier_name}</dd></div>
          <div><dt>Doanh nghiệp</dt><dd>{d.company}</dd></div>
          {d.guest_event_title ? <div><dt>Phiên dự thử</dt><dd>{d.guest_event_title}</dd></div> : null}
          <div><dt>Ngày gửi</dt><dd>{day(d.created_at)}</dd></div>
          {d.due_at ? <div><dt>Trả lời trước</dt><dd>{day(d.due_at)}</dd></div> : null}
          {d.note ? <div><dt>Ghi chú của EPC</dt><dd style={{ whiteSpace: "pre-line" }}>{d.note}</dd></div> : null}
        </dl>
      ) : null}
    </div>
  );
}
