"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";

import {
  painItems, SURVEY_AI_USAGE, SURVEY_BARRIERS, SURVEY_COMMON_TASKS, SURVEY_DEPARTMENTS, SURVEY_GOALS, SURVEY_INDUSTRIES,
  SURVEY_LEVELS, SURVEY_MODES,
} from "@/lib/training-survey";

type Errors = Record<string, string>;

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE_RE = /^(0|\+84)\d{9,10}$/;
const cleanPhone = (s: string) => s.replace(/[\s.\-()]/g, "");
const MAX_PICK = 3;

const EMPTY = {
  company_name: "", contact_name: "", email: "", phone: "", industry: "", ai_usage: "", pain: "", learners: "", mode: "",
  extra_note: "", hours: "", sessions: "1", start_date: "", place: "", opinion: "", website_url: "",
};

/** Khảo sát nhu cầu đào tạo AI → POST /api/training/surveys (lưu + email hộp thư đào tạo + bản sao cho khách) */
export default function TrainingSurvey() {
  const [v, setV] = useState(EMPTY);
  const [levels, setLevels] = useState<Record<string, number>>({}); // công việc → mức 1..5 (giữ khi đổi ngành)
  const [depts, setDepts] = useState<string[]>([]);
  const [goals, setGoals] = useState<string[]>([]);
  const [barriers, setBarriers] = useState<string[]>([]);
  const [errors, setErrors] = useState<Errors>({});
  const [flash, setFlash] = useState(""); // "goals" | "barriers": vừa chọn quá 3
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const started = useRef(0);
  const formRef = useRef<HTMLFormElement>(null);
  const doneRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    started.current = Date.now();
  }, []);

  useEffect(() => {
    if (done !== null) {
      doneRef.current?.focus();
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }, [done]);

  const industryTasks = SURVEY_INDUSTRIES[v.industry] ?? [];
  const rows = [...industryTasks.map((t) => ({ t, ind: true })), ...SURVEY_COMMON_TASKS.filter((t) => !industryTasks.includes(t)).map((t) => ({ t, ind: false }))];

  const clearErr = (...keys: string[]) => {
    if (keys.some((k) => errors[k])) setErrors((e) => Object.fromEntries(Object.entries(e).filter(([k]) => !keys.includes(k))));
  };
  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string } }) => {
    const val = e.target.value;
    setV((s) => ({ ...s, [k]: val }));
    clearErr(k);
  };

  function toggle(list: string[], setList: (x: string[]) => void, val: string, key: string, max?: number) {
    if (list.includes(val)) {
      setList(list.filter((x) => x !== val));
      return;
    }
    if (max && list.length >= max) {
      setFlash(key);
      window.setTimeout(() => setFlash((f) => (f === key ? "" : f)), 2000);
      return;
    }
    setList([...list, val]);
    clearErr(key);
  }

  function validate(): Errors {
    const e: Errors = {};
    if (!v.company_name.trim()) e.company_name = "Vui lòng nhập tên doanh nghiệp / khách hàng.";
    if (!v.contact_name.trim()) e.contact_name = "Vui lòng nhập họ tên người liên hệ.";
    const em = v.email.trim(), ph = cleanPhone(v.phone);
    if (!em) e.email = "Vui lòng nhập email để nhận bản sao khảo sát.";
    else if (!EMAIL_RE.test(em)) e.email = "Email chưa đúng định dạng.";
    if (ph && !PHONE_RE.test(ph)) e.phone = "Số điện thoại chưa đúng định dạng.";
    if (!v.industry) e.industry = "Vui lòng chọn ngành nghề.";
    if (!v.ai_usage) e.ai_usage = "Vui lòng chọn hiện trạng dùng AI.";
    if (painItems(v.pain).length < 3) e.pain = "Vui lòng ghi tối thiểu 3 việc (mỗi việc một dòng).";
    if (!depts.length) e.departments = "Vui lòng chọn ít nhất một phòng ban / đối tượng học viên.";
    if (!(Number(v.learners) >= 1)) e.learners = "Vui lòng nhập số học viên dự kiến.";
    if (!v.mode) e.mode = "Vui lòng chọn hình thức học.";
    if (!goals.length) e.goals = "Chọn từ 1 đến 3 kết quả mong muốn.";
    return e;
  }

  async function submit(ev: FormEvent<HTMLFormElement>) {
    ev.preventDefault();
    if (busy) return;
    setMsg("");
    const e = validate();
    setErrors(e);
    if (Object.keys(e).length) {
      window.setTimeout(() => formRef.current?.querySelector<HTMLElement>(".ks-err")?.parentElement?.scrollIntoView({ block: "center", behavior: "smooth" }), 0);
      return;
    }
    setBusy(true);
    const q = new URLSearchParams(location.search);
    const body = {
      ...v,
      learners: Number(v.learners),
      tasks: rows.filter((r) => levels[r.t]).map((r) => ({ task: r.t, level: levels[r.t], industry: r.ind })),
      departments: depts, goals, barriers,
      source: location.pathname, utm_source: q.get("utm_source") ?? "", utm_medium: q.get("utm_medium") ?? "", utm_campaign: q.get("utm_campaign") ?? "",
      elapsed_ms: Date.now() - started.current,
    };
    try {
      const r = await fetch("/api/training/surveys", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const d = (await r.json().catch(() => ({}))) as { ok?: boolean; message?: string; fields?: Errors };
      if (!r.ok || !d.ok) {
        setErrors(d.fields ?? {});
        setMsg(d.message || "Chưa gửi được, vui lòng thử lại.");
        return;
      }
      setDone(v.email.trim());
    } catch {
      setMsg("Không kết nối được máy chủ. Kiểm tra mạng và thử lại, hoặc gọi hotline +848 7777 0788.");
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setV(EMPTY);
    setLevels({});
    setDepts([]);
    setGoals([]);
    setBarriers([]);
    setErrors({});
    setMsg("");
    setDone(null);
    started.current = Date.now();
  }

  const err = (k: string) => (errors[k] ? <div className="ks-err" id={`ks-e-${k}`} role="alert">{errors[k]}</div> : null);
  const a11y = (k: string) => ({ "aria-invalid": errors[k] ? true : undefined, "aria-describedby": errors[k] ? `ks-e-${k}` : undefined });

  if (done !== null) {
    return (
      <div className="ks-done" ref={doneRef} tabIndex={-1} role="status">
        <div className="ks-done-ic" aria-hidden="true">✓</div>
        <h2>Cảm ơn anh/chị đã hoàn thành khảo sát</h2>
        <p>
          LeadScan đã nhận câu trả lời và gửi bản sao tới <b>{done}</b>. Chuyên gia đào tạo sẽ liên hệ trong vòng 1–2 ngày làm việc
          để thống nhất phương án phù hợp với đội ngũ.
        </p>
        <p className="ks-mute">Không thấy email? Kiểm tra thư mục Spam / Quảng cáo. Cần trao đổi gấp: Hotline +848 7777 0788.</p>
        <div className="ks-actions">
          <a className="ks-btn primary" href="/dao-tao-ai-doanh-nghiep">Xem chương trình đào tạo</a>
          <button type="button" className="ks-btn ghost" onClick={reset}>Gửi khảo sát khác</button>
        </div>
      </div>
    );
  }

  return (
    <form ref={formRef} onSubmit={submit} noValidate>
      <div className="ks-hp" aria-hidden="true">
        <label>Website <input tabIndex={-1} autoComplete="off" value={v.website_url} onChange={set("website_url")} /></label>
      </div>

      <fieldset>
        <legend><span>1</span>Khách hàng</legend>
        <div className="ks-grid">
          <div className="full">
            <label className="q req" htmlFor="ks-company">Tên doanh nghiệp / khách hàng</label>
            <input id="ks-company" type="text" autoComplete="organization" maxLength={200} value={v.company_name} onChange={set("company_name")} {...a11y("company_name")} />
            {err("company_name")}
          </div>
          <div>
            <label className="q req" htmlFor="ks-contact">Người liên hệ</label>
            <input id="ks-contact" type="text" autoComplete="name" maxLength={100} value={v.contact_name} onChange={set("contact_name")} {...a11y("contact_name")} />
            {err("contact_name")}
          </div>
          <div>
            <label className="q" htmlFor="ks-phone">Điện thoại / Zalo</label>
            <input id="ks-phone" type="tel" autoComplete="tel" inputMode="tel" maxLength={30} value={v.phone} onChange={set("phone")} {...a11y("phone")} />
            {err("phone")}
          </div>
          <div className="full">
            <label className="q req" htmlFor="ks-email">Email <span className="hint">(nhận bản sao câu trả lời)</span></label>
            <input id="ks-email" type="email" autoComplete="email" inputMode="email" maxLength={150} value={v.email} onChange={set("email")} {...a11y("email")} />
            {err("email")}
          </div>
          <div className="full">
            <label className="q req" htmlFor="ks-industry">Ngành nghề</label>
            <select id="ks-industry" value={v.industry} onChange={set("industry")} {...a11y("industry")}>
              <option value="">-- Chọn --</option>
              {Object.keys(SURVEY_INDUSTRIES).map((k) => <option key={k}>{k}</option>)}
            </select>
            {err("industry")}
          </div>
        </div>
      </fieldset>

      <fieldset>
        <legend><span>2</span>Hiện trạng dùng AI</legend>
        <label className="q req" htmlFor="ks-usage">Nhân sự đang dùng AI trong công việc ở mức nào?</label>
        <select id="ks-usage" value={v.ai_usage} onChange={set("ai_usage")} {...a11y("ai_usage")}>
          <option value="">-- Chọn --</option>
          {SURVEY_AI_USAGE.map((x) => <option key={x}>{x}</option>)}
        </select>
        {err("ai_usage")}
      </fieldset>

      <fieldset>
        <legend><span>3</span>Công việc cần AI hỗ trợ</legend>
        <p className="hint" style={{ marginTop: 0 }}>Chọn mức độ cần, bỏ qua dòng không liên quan. Dòng viền vàng là gợi ý theo ngành.</p>
        <div className="ks-scroll">
          <table className="ks-matrix">
            <thead>
              <tr><th>Công việc</th>{SURVEY_LEVELS.map((l, i) => <th key={l}>{i === 0 ? "Không" : l}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.t} className={r.ind ? "ind" : undefined}>
                  <td>{r.t}{r.ind ? <span className="ks-tag">ngành</span> : null}</td>
                  {SURVEY_LEVELS.map((l, j) => (
                    <td key={l}>
                      <input
                        type="radio" name={`m_${r.t}`} checked={levels[r.t] === j + 1} aria-label={`${r.t} – ${l}`}
                        onChange={() => setLevels((s) => ({ ...s, [r.t]: j + 1 }))}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div style={{ marginTop: 14 }}>
          <label className="q req" htmlFor="ks-pain">Bài toán / công việc tốn thời gian nhất cần giải quyết</label>
          <textarea id="ks-pain" maxLength={4000} placeholder={"1. \n2. \n3. "} value={v.pain} onChange={set("pain")} {...a11y("pain")} />
          <div className="hint" style={{ marginTop: 4 }}>Ghi tối thiểu 3 việc, mỗi việc một dòng.</div>
          {err("pain")}
        </div>
      </fieldset>

      <fieldset>
        <legend><span>4</span>Đối tượng &amp; kỳ vọng</legend>
        <div className="ks-grid">
          <div className="full" role="group" aria-labelledby="ks-l-depts">
            <span className="q req" id="ks-l-depts">Phòng ban / đối tượng học viên</span>
            <div className="ks-chips">
              {SURVEY_DEPARTMENTS.map((d) => (
                <label key={d} className="ks-opt">
                  <input type="checkbox" checked={depts.includes(d)} onChange={() => toggle(depts, setDepts, d, "departments")} />{d}
                </label>
              ))}
            </div>
            {err("departments")}
          </div>
          <div>
            <label className="q req" htmlFor="ks-n">Số học viên dự kiến</label>
            <input id="ks-n" type="number" min={1} inputMode="numeric" value={v.learners} onChange={set("learners")} {...a11y("learners")} />
            {err("learners")}
          </div>
          <div>
            <label className="q req" htmlFor="ks-mode">Hình thức học</label>
            <select id="ks-mode" value={v.mode} onChange={set("mode")} {...a11y("mode")}>
              <option value="">-- Chọn --</option>
              {SURVEY_MODES.map((x) => <option key={x}>{x}</option>)}
            </select>
            {err("mode")}
          </div>
          <div className="full" role="group" aria-labelledby="ks-l-goals">
            <span className="q req" id="ks-l-goals">Kết quả mong muốn <span className="hint">(chọn tối đa 3)</span></span>
            <div className="ks-chips">
              {SURVEY_GOALS.map(([val, label]) => (
                <label key={val} className="ks-opt">
                  <input type="checkbox" checked={goals.includes(val)} onChange={() => toggle(goals, setGoals, val, "goals", MAX_PICK)} />{label}
                </label>
              ))}
            </div>
            {flash === "goals" ? <div className="ks-err">Chỉ chọn tối đa 3 kết quả.</div> : err("goals")}
          </div>
          <div className="full" role="group" aria-labelledby="ks-l-barriers">
            <span className="q" id="ks-l-barriers">Rào cản lớn nhất <span className="hint">(chọn tối đa 3)</span></span>
            <div className="ks-chips">
              {SURVEY_BARRIERS.map(([val, label]) => (
                <label key={val} className="ks-opt">
                  <input type="checkbox" checked={barriers.includes(val)} onChange={() => toggle(barriers, setBarriers, val, "barriers", MAX_PICK)} />{label}
                </label>
              ))}
            </div>
            {flash === "barriers" ? <div className="ks-err">Chỉ chọn tối đa 3 rào cản.</div> : null}
          </div>
          <div className="full">
            <label className="q" htmlFor="ks-note">Ghi chú thêm</label>
            <textarea id="ks-note" maxLength={4000} value={v.extra_note} onChange={set("extra_note")} />
          </div>
        </div>
      </fieldset>

      <fieldset>
        <legend><span>5</span>Tổ chức</legend>
        <p className="hint" style={{ margin: "0 0 12px" }}>Vui lòng đặt lịch trước 1 tuần.</p>
        <div className="ks-grid">
          <div>
            <label className="q" htmlFor="ks-hours">Tổng số giờ dự kiến</label>
            <input id="ks-hours" type="number" min={1} step={0.5} inputMode="decimal" value={v.hours} onChange={set("hours")} {...a11y("hours")} />
            {err("hours")}
          </div>
          <div>
            <label className="q" htmlFor="ks-sessions">Số buổi</label>
            <input id="ks-sessions" type="number" min={1} inputMode="numeric" value={v.sessions} onChange={set("sessions")} {...a11y("sessions")} />
            {err("sessions")}
          </div>
          <div>
            <label className="q" htmlFor="ks-start">Thời điểm mong muốn bắt đầu</label>
            <input id="ks-start" type="date" value={v.start_date} onChange={set("start_date")} {...a11y("start_date")} />
            {err("start_date")}
          </div>
          <div>
            <label className="q" htmlFor="ks-place">Địa điểm đào tạo</label>
            <input id="ks-place" type="text" maxLength={300} placeholder="Địa chỉ / hội trường / trực tuyến" value={v.place} onChange={set("place")} />
          </div>
          <div className="full">
            <label className="q" htmlFor="ks-opinion">Ý kiến khác</label>
            <textarea id="ks-opinion" maxLength={4000} value={v.opinion} onChange={set("opinion")} />
          </div>
        </div>
      </fieldset>

      {msg ? <div className="ks-alert" role="alert">{msg}</div> : null}
      <button type="submit" className="ks-btn primary" disabled={busy}>{busy ? "Đang gửi…" : "Gửi khảo sát →"}</button>
      <p className="hint" style={{ marginTop: 10 }}>Thông tin chỉ dùng để LeadScan thiết kế chương trình đào tạo và liên hệ tư vấn.</p>
    </form>
  );
}
