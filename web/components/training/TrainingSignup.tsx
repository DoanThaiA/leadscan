"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";

import type { TrainingPlan } from "@/lib/training";

type Errors = Record<string, string>;

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE_RE = /^(0|\+84)\d{9,10}$/;
const cleanPhone = (s: string) => s.replace(/[\s.\-()]/g, "");

/** Phương án đào tạo (bấm giá = chọn phương án) + form đăng ký nhu cầu → POST /api/training/requests */
export default function TrainingSignup({ plans, departments }: { plans: TrainingPlan[]; departments: string[] }) {
  const [plan, setPlan] = useState<TrainingPlan | null>(null);
  const [v, setV] = useState({ company_name: "", contact_name: "", phone: "", email: "", problem: "", website_url: "" });
  const [depts, setDepts] = useState<string[]>([]);
  const [needHelp, setNeedHelp] = useState(false);
  const [consent, setConsent] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<{ email: string } | null>(null);
  const started = useRef(0);
  const formRef = useRef<HTMLFormElement>(null);
  const doneRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    started.current = Date.now();
    // ?phuong-an=ai-agent (link từ bài viết / quảng cáo) → chọn sẵn phương án
    const id = new URLSearchParams(location.search).get("phuong-an");
    const p = plans.find((x) => x.id === id);
    if (p) setPlan(p);
  }, [plans]);

  useEffect(() => {
    if (done) doneRef.current?.focus();
  }, [done]);

  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => {
    const val = e.target.value;
    setV((s) => ({ ...s, [k]: val }));
    const key = k === "phone" || k === "email" ? "contact" : k;
    if (errors[key] || errors[k]) setErrors(({ [key]: _a, [k]: _b, ...rest }) => rest);
  };

  function choose(p: TrainingPlan) {
    setPlan(p);
    document.getElementById("dang-ky")?.scrollIntoView({ behavior: "smooth", block: "start" });
    window.setTimeout(() => document.getElementById("tr-company")?.focus({ preventScroll: true }), 500);
  }

  function validate(): Errors {
    const e: Errors = {};
    if (!v.company_name.trim()) e.company_name = "Vui lòng nhập tên doanh nghiệp hoặc tổ chức.";
    if (!v.contact_name.trim()) e.contact_name = "Vui lòng nhập họ và tên.";
    const ph = cleanPhone(v.phone), em = v.email.trim();
    if (ph && !PHONE_RE.test(ph)) e.phone = "Số điện thoại chưa đúng định dạng.";
    if (em && !EMAIL_RE.test(em)) e.email = "Email chưa đúng định dạng.";
    if (!ph && !em) e.contact = "Vui lòng nhập ít nhất một số điện thoại hoặc email.";
    if (!consent) e.consent = "Vui lòng đồng ý để LeadScan có thể liên hệ tư vấn.";
    return e;
  }

  async function submit(ev: FormEvent<HTMLFormElement>) {
    ev.preventDefault();
    if (busy) return;
    setMsg("");
    const e = validate();
    setErrors(e);
    if (Object.keys(e).length) {
      window.setTimeout(() => formRef.current?.querySelector<HTMLElement>("[aria-invalid='true'], .tr-err")?.scrollIntoView({ block: "center", behavior: "smooth" }), 0);
      return;
    }
    setBusy(true);
    const q = new URLSearchParams(location.search);
    const body = {
      company_name: v.company_name, contact_name: v.contact_name, phone: v.phone, email: v.email, problem: v.problem,
      departments: depts, needs_consultation: needHelp, plan_id: plan?.id ?? "", consent,
      source: location.pathname, utm_source: q.get("utm_source") ?? "", utm_medium: q.get("utm_medium") ?? "", utm_campaign: q.get("utm_campaign") ?? "",
      website_url: v.website_url, elapsed_ms: Date.now() - started.current,
    };
    try {
      const r = await fetch("/api/training/requests", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const d = (await r.json().catch(() => ({}))) as { ok?: boolean; message?: string; fields?: Errors };
      if (!r.ok || !d.ok) {
        const f = { ...(d.fields ?? {}) };
        if (f.phone && !v.phone.trim()) { f.contact = f.phone; delete f.phone; }
        setErrors(f);
        setMsg(d.message || "Chưa gửi được, vui lòng thử lại.");
        return;
      }
      setDone({ email: v.email.trim() });
    } catch {
      setMsg("Không kết nối được máy chủ. Kiểm tra mạng và thử lại, hoặc gọi hotline +848 7777 0788.");
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setV({ company_name: "", contact_name: "", phone: "", email: "", problem: "", website_url: "" });
    setDepts([]);
    setNeedHelp(false);
    setConsent(false);
    setPlan(null);
    setDone(null);
    started.current = Date.now();
  }

  const err = (k: string) => (errors[k] ? <div className="tr-err" id={`tr-e-${k}`}>{errors[k]}</div> : null);
  const inv = (...k: string[]) => k.some((x) => errors[x]);

  return (
    <div className="tr-two">
      <div>
        <section className="tr-card" aria-labelledby="h-pa">
          <div className="tr-eyebrow">Phương án đào tạo</div>
          <h2 id="h-pa">Phương án đào tạo AI cho doanh nghiệp</h2>
          <p className="tr-muted">Các phương án có thể dùng riêng lẻ hoặc kết hợp theo từng đối tượng. Giá chưa gồm VAT.</p>
          <div className="tr-plans">
            {plans.map((p, i) => (
              <div key={p.id} className={plan?.id === p.id ? "tr-plan on" : "tr-plan"}>
                <div className="tr-plan-h">
                  <span className="tr-num">{String(i + 1).padStart(2, "0")}</span>
                  <div>
                    <b>{p.name}</b>
                    <span>{p.intro}</span>
                  </div>
                </div>
                {p.topics?.length ? (
                  <ul className="tr-topics">
                    {p.topics.map((t) => (
                      <li key={t.title}><b>{t.title}</b><span>{t.text}</span></li>
                    ))}
                  </ul>
                ) : null}
                <div className="tr-tags">
                  <span className="tr-tag">Đối tượng: {p.who}</span>
                  <span className="tr-tag">Hình thức: {p.fmt}</span>
                </div>
                <div className="tr-plan-f">
                  <div className="tr-price"><b>{p.price}</b><span>chưa gồm VAT</span></div>
                  {p.note ? <div className="tr-small">{p.note}.</div> : null}
                  <button type="button" className="btn btn-primary btn-sm" aria-pressed={plan?.id === p.id} onClick={() => choose(p)}>
                    {plan?.id === p.id ? "Đã chọn ✓" : "Chọn phương án này"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
        <div className="tr-help">
          <h3>Chưa biết doanh nghiệp nên bắt đầu từ đâu?</h3>
          <p>LeadScan sẽ cùng bạn xác định bài toán và xây dựng phương án đào tạo AI phù hợp với đội ngũ. Chỉ cần tick &ldquo;cần được tư vấn&rdquo; trong form.</p>
        </div>
      </div>

      <section className="tr-card tr-form" id="dang-ky" aria-labelledby="h-form">
        <div className="tr-eyebrow">Đăng ký</div>
        <h2 id="h-form">Đăng ký nhu cầu đào tạo AI</h2>
        {done ? (
          <div className="tr-done" ref={doneRef} tabIndex={-1} role="status">
            <div className="tr-done-ic" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="28" height="28"><path d="M5 12.5 10 17l9-10" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
            </div>
            <h3>LeadScan đã tiếp nhận nhu cầu đào tạo của bạn</h3>
            <p>Chuyên gia đào tạo sẽ liên hệ trong vòng 1–2 ngày làm việc để trao đổi bài toán và đề xuất phương án phù hợp.</p>
            {done.email ? <p className="tr-small">Email xác nhận đã được gửi tới <b>{done.email}</b> (kiểm tra cả thư mục Spam / Quảng cáo).</p> : null}
            <p className="tr-small">Cần trao đổi gấp: <a href="tel:+84877770788">+848 7777 0788</a></p>
            <button type="button" className="btn btn-outline btn-sm" onClick={reset}>Gửi thêm nhu cầu khác</button>
          </div>
        ) : (
          <>
            <p className="tr-muted">Chia sẻ ngắn gọn về doanh nghiệp và nhu cầu của bạn. LeadScan sẽ trực tiếp liên hệ để tư vấn và xây dựng phương án đào tạo phù hợp.</p>
            <form ref={formRef} onSubmit={submit} noValidate>
              {msg ? <div className="tr-alert" role="alert">{msg}</div> : null}
              <label className="tr-lbl" htmlFor="tr-company">Tên doanh nghiệp / tổ chức *</label>
              <input id="tr-company" type="text" autoComplete="organization" maxLength={200} value={v.company_name} onChange={set("company_name")} aria-invalid={inv("company_name")} aria-describedby={errors.company_name ? "tr-e-company_name" : undefined} />
              {err("company_name")}

              <label className="tr-lbl" htmlFor="tr-name">Họ và tên người liên hệ *</label>
              <input id="tr-name" type="text" autoComplete="name" maxLength={100} value={v.contact_name} onChange={set("contact_name")} aria-invalid={inv("contact_name")} aria-describedby={errors.contact_name ? "tr-e-contact_name" : undefined} />
              {err("contact_name")}

              <div className="tr-row2">
                <div>
                  <label className="tr-lbl" htmlFor="tr-phone">Số điện thoại / Zalo</label>
                  <input id="tr-phone" type="tel" inputMode="tel" autoComplete="tel" maxLength={20} value={v.phone} onChange={set("phone")} aria-invalid={inv("phone", "contact")} />
                  {err("phone")}
                </div>
                <div>
                  <label className="tr-lbl" htmlFor="tr-email">Email</label>
                  <input id="tr-email" type="email" autoComplete="email" maxLength={150} value={v.email} onChange={set("email")} aria-invalid={inv("email", "contact")} />
                  {err("email")}
                </div>
              </div>
              {err("contact")}

              <fieldset className="tr-fs">
                <legend className="tr-lbl">Phòng ban cần đào tạo</legend>
                <div className="tr-chips">
                  {departments.map((d) => (
                    <label key={d} className={depts.includes(d) ? "on" : undefined}>
                      <input type="checkbox" checked={depts.includes(d)} onChange={(e) => setDepts((s) => (e.target.checked ? [...s, d] : s.filter((x) => x !== d)))} /> {d}
                    </label>
                  ))}
                </div>
              </fieldset>

              <label className="tr-lbl" htmlFor="tr-problem">Vấn đề hoặc nhu cầu của doanh nghiệp</label>
              <textarea id="tr-problem" maxLength={4000} value={v.problem} onChange={set("problem")} placeholder="Ví dụ: Đội ngũ kinh doanh cần tối ưu tìm kiếm khách hàng, marketing mất nhiều thời gian sản xuất nội dung hoặc doanh nghiệp muốn tự động hóa quy trình làm việc..." />
              <label className="tr-check">
                <input type="checkbox" checked={needHelp} onChange={(e) => setNeedHelp(e.target.checked)} /> Chưa xác định rõ nhu cầu, cần được tư vấn
              </label>

              {plan ? (
                <div className="tr-planchip">
                  <span>Phương án quan tâm: <b>{plan.name}</b> · {plan.price}</span>
                  <button type="button" onClick={() => setPlan(null)} aria-label="Bỏ chọn phương án">Bỏ chọn</button>
                </div>
              ) : null}

              <div className="tr-hp" aria-hidden="true">
                <label>Website <input type="text" tabIndex={-1} autoComplete="off" value={v.website_url} onChange={set("website_url")} /></label>
              </div>

              <label className="tr-check tr-consent">
                <input type="checkbox" checked={consent} onChange={(e) => { setConsent(e.target.checked); if (errors.consent) setErrors(({ consent: _, ...r }) => r); }} aria-invalid={inv("consent")} />
                <span>Tôi đồng ý để LeadScan liên hệ và xử lý thông tin này nhằm tư vấn đào tạo, theo chính sách bảo mật của LeadScan. Không đăng ký nhận quảng cáo.</span>
              </label>
              {err("consent")}

              <button className="btn btn-primary tr-submit" type="submit" disabled={busy}>
                {busy ? "Đang gửi…" : "Đăng ký tư vấn →"}
              </button>
              <p className="tr-small tr-center">Thông tin chỉ dùng để LeadScan tư vấn đào tạo cho doanh nghiệp của bạn.</p>
            </form>
          </>
        )}
      </section>
    </div>
  );
}
