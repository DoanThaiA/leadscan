import type { CSSProperties } from "react";

import {
  type Block, type CalloutBlock, type CardsBlock, type CycleBlock, type FanoutBlock, type FunnelBlock, type PageDoc,
  type PointsBlock, type RoadmapBlock, type StepsBlock, type TableBlock, parseNum,
} from "@/lib/site-page";

import { Inline, Paras } from "./Rich";
import ModelToc from "./ModelToc";

/* Trang Mô hình (/gioi-thieu/mo-hinh) — render nội dung sửa ở /admin/trang/mo-hinh. CSS: app/gioi-thieu/mo-hinh/model.css.
   Dùng chung cho trang công khai và khung xem trước trong quản trị (không gọi API, không dùng API trình duyệt). */

const two = (i: number) => String(i + 1).padStart(2, "0");

function Check() {
  return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 6 9 17l-5-5" /></svg>;
}
function Arrow() {
  return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>;
}

/* ---------------------------------------------------------------- khối */

function Points({ b }: { b: PointsBlock }) {
  const Tag = b.style === "numbered" ? "ol" : "ul";
  return (
    <Tag className={`mh-points mh-points-${b.style}`}>
      {b.items.map((it, i) => (
        <li key={i}>
          {b.style === "numbered" ? <span className="mh-pnum" aria-hidden="true">{i + 1}</span> : b.style === "check" ? <span className="mh-pchk" aria-hidden="true"><Check /></span> : null}
          <p>{it.title ? <b>{it.title}</b> : null}{it.title && it.text ? " " : null}<Inline text={it.text} /></p>
        </li>
      ))}
    </Tag>
  );
}

function Table({ b }: { b: TableBlock }) {
  const num = b.columns[0] === "#";
  if (b.display === "cards") {
    // Mỗi dòng → 1 thẻ: cột "#" làm số, cột tiêu đề làm tên thẻ, các cột còn lại thành cặp nhãn – nội dung
    const t = num ? 1 : 0;
    return (
      <div className="mh-tcards-wrap">
        {b.title ? <h4 className="mh-btitle">{b.title}</h4> : null}
        <div className="mh-tcards">
          {b.rows.map((r, i) =>
            r.length === 1 ? (
              <div key={i} className="mh-tgroup"><Inline text={r[0]} /></div>
            ) : (
              <article key={i} className="mh-tcard">
                <div className="mh-tcard-head">
                  {num ? <span className="mh-tcard-num">{r[0]}</span> : null}
                  <h4><Inline text={r[t]} /></h4>
                </div>
                <dl>
                  {b.columns.map((c, j) => (j <= t || !r[j] ? null : (
                    <div key={j}>
                      <dt>{c}</dt>
                      <dd><Inline text={r[j]} /></dd>
                    </div>
                  )))}
                </dl>
              </article>
            ),
          )}
        </div>
        {b.note ? <div className="mh-tnote"><Paras text={b.note} /></div> : null}
      </div>
    );
  }
  return (
    <div className="mh-table-block">
      {b.title ? <h4 className="mh-btitle">{b.title}</h4> : null}
      <div className="mh-table-wrap">
        <table className={num ? "mh-table has-num" : "mh-table"}>
          <thead>
            <tr>{b.columns.map((c, i) => <th key={i} scope="col">{c}</th>)}</tr>
          </thead>
          <tbody>
            {b.rows.map((r, i) =>
              r.length === 1 ? (
                <tr key={i} className="mh-trow-group"><th colSpan={b.columns.length} scope="colgroup"><Inline text={r[0]} /></th></tr>
              ) : (
                <tr key={i}>
                  {r.map((cell, j) => <td key={j} data-label={b.columns[j]}><Inline text={cell} /></td>)}
                </tr>
              ),
            )}
          </tbody>
        </table>
      </div>
      {b.note ? <div className="mh-tnote"><Paras text={b.note} /></div> : null}
    </div>
  );
}

function Callout({ b }: { b: CalloutBlock }) {
  return (
    <aside className={`mh-callout mh-callout-${b.tone}`}>
      <span className="mh-callout-ic" aria-hidden="true">
        {b.tone === "warn" ? (
          <svg className="icon" viewBox="0 0 24 24"><path d="M12 3 2 20h20zM12 10v4M12 17h.01" /></svg>
        ) : b.tone === "gold" ? (
          <svg className="icon" viewBox="0 0 24 24"><path d="M12 3l2.6 5.6 6.1.7-4.5 4.2 1.2 6L12 16.6 6.6 19.5l1.2-6-4.5-4.2 6.1-.7z" /></svg>
        ) : (
          <svg className="icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" /><path d="M12 11v6M12 7.5h.01" /></svg>
        )}
      </span>
      <div>
        {b.title ? <h4>{b.title}</h4> : null}
        <Paras text={b.text} />
      </div>
    </aside>
  );
}

function Cards({ b }: { b: CardsBlock }) {
  return (
    <div className="mh-cards" style={{ "--cols": b.columns } as CSSProperties}>
      {b.items.map((c, i) => (
        <article key={i} className="mh-card">
          {c.tag ? <span className="mh-card-tag">{c.tag}</span> : null}
          {c.title ? <h4><Inline text={c.title} /></h4> : null}
          {c.meta ? <p className="mh-card-meta">{c.meta}</p> : null}
          {c.text ? <Paras text={c.text} /> : null}
          {c.bullets.length ? <ul>{c.bullets.map((x, j) => <li key={j}><Inline text={x} /></li>)}</ul> : null}
        </article>
      ))}
    </div>
  );
}

function Steps({ b }: { b: StepsBlock }) {
  const row = b.items.length <= 4 && !b.meta_label && !b.text_label;
  return (
    <ol className={row ? "mh-steps mh-steps-row" : "mh-steps mh-steps-col"} style={{ "--n": b.items.length } as CSSProperties}>
      {b.items.map((s, i) => (
        <li key={i}>
          <span className="mh-step-dot" aria-hidden="true">{i + 1}</span>
          <div className="mh-step-body">
            {s.label ? <span className="mh-step-label">{s.label}</span> : null}
            {s.title ? <h4><Inline text={s.title} /></h4> : null}
            {s.text ? <p>{b.text_label ? <span className="mh-step-tl">{b.text_label}: </span> : null}<Inline text={s.text} /></p> : null}
          </div>
          {s.meta ? (
            <span className={s.meta.trim().startsWith("−") || s.meta.trim().startsWith("-") ? "mh-step-meta neg" : "mh-step-meta"}>
              {b.meta_label ? <small>{b.meta_label}</small> : null}
              {s.meta}
            </span>
          ) : null}
        </li>
      ))}
    </ol>
  );
}

function Funnel({ b }: { b: FunnelBlock }) {
  const nums = b.stages.map((s) => parseNum(s.target));
  const max = Math.max(...nums.filter((n) => n > 0), 1);
  return (
    <figure className="mh-funnel">
      {b.title ? <figcaption>{b.title}</figcaption> : null}
      <ol>
        {b.stages.map((s, i) => {
          const n = nums[i];
          // thang log: chênh lệch 200.000 ↔ 15 vẫn nhìn được từng tầng
          const w = n > 0 ? 16 + 84 * (Math.log10(n + 1) / Math.log10(max + 1)) : 16;
          return (
            <li key={i}>
              <div className="mh-fn-head">
                <b>{s.label}</b>
                <span>{s.metric}</span>
              </div>
              <div className="mh-fn-bar-row">
                <div className="mh-fn-bar" style={{ width: `${w}%` }}><strong>{s.target}</strong></div>
                {s.rate && s.rate !== "—" ? <span className="mh-fn-rate">{s.rate}</span> : null}
              </div>
            </li>
          );
        })}
      </ol>
    </figure>
  );
}

function DiagramHead({ title, subtitle }: { title: string; subtitle: string }) {
  if (!title && !subtitle) return null;
  return (
    <div className="mh-dg-head">
      {title ? <h4>{title}</h4> : null}
      {subtitle ? <p>{subtitle}</p> : null}
    </div>
  );
}

function Cycle({ b }: { b: CycleBlock }) {
  const n = b.nodes.length;
  const pos = b.nodes.map((_, i) => {
    const a = (-90 + (360 / n) * i) * (Math.PI / 180);
    return { x: 50 + 37 * Math.cos(a), y: 50 + 37 * Math.sin(a), a };
  });
  // mũi tên giữa hai nút liên tiếp (chiều kim đồng hồ)
  const arrows = b.nodes.map((_, i) => {
    const a = (-90 + (360 / n) * (i + 0.5)) * (Math.PI / 180);
    return { x: 50 + 37 * Math.cos(a), y: 50 + 37 * Math.sin(a), deg: (a * 180) / Math.PI + 90 };
  });
  return (
    <figure className="mh-diagram mh-cycle-fig">
      <DiagramHead title={b.title} subtitle={b.subtitle} />
      <div className="mh-cycle" style={{ "--n": n } as CSSProperties}>
        <svg className="mh-cycle-ring" viewBox="0 0 100 100" aria-hidden="true" preserveAspectRatio="none">
          <circle cx="50" cy="50" r="37" />
          {arrows.map((p, i) => (
            <path key={i} d="M-1.6 -1.3 L1.6 0 L-1.6 1.3 z" transform={`translate(${p.x} ${p.y}) rotate(${p.deg})`} />
          ))}
        </svg>
        {b.center ? <div className="mh-cycle-center"><span>{b.center}</span></div> : null}
        <ol>
          {b.nodes.map((nd, i) => (
            <li key={i} className={nd.highlight ? "on" : undefined} style={{ left: `${pos[i].x}%`, top: `${pos[i].y}%` }}>
              <b>{nd.title}</b>
              {nd.text ? <span>{nd.text}</span> : null}
            </li>
          ))}
        </ol>
      </div>
      {/* Màn hình hẹp: danh sách theo thứ tự, quay lại nút đầu */}
      <ol className="mh-cycle-list">
        {b.nodes.map((nd, i) => (
          <li key={i} className={nd.highlight ? "on" : undefined}>
            <b>{nd.title}</b>
            {nd.text ? <span>{nd.text}</span> : null}
          </li>
        ))}
        <li className="mh-cycle-back" aria-hidden="true">↻ quay lại “{b.nodes[0]?.title}”</li>
      </ol>
      {b.center ? <p className="mh-cycle-center-sm">{b.center}</p> : null}
    </figure>
  );
}

function Fanout({ b }: { b: FanoutBlock }) {
  return (
    <figure className="mh-diagram">
      <DiagramHead title={b.title} subtitle={b.subtitle} />
      <div className="mh-fan">
        <div className="mh-fan-src">
          <b>{b.source_title}</b>
          {b.source_text ? <span>{b.source_text}</span> : null}
        </div>
        <ul className="mh-fan-out">
          {b.outputs.map((o, i) => (
            <li key={i} className={o.highlight ? "on" : undefined}>
              <b>{o.title}</b>
              {o.channel ? <span>{o.channel}</span> : null}
            </li>
          ))}
        </ul>
      </div>
    </figure>
  );
}

function Roadmap({ b }: { b: RoadmapBlock }) {
  return (
    <figure className="mh-diagram">
      <DiagramHead title={b.title} subtitle={b.subtitle} />
      <div className="mh-road" style={{ "--n": b.phases.length } as CSSProperties}>
        {b.phases.map((p, i) => (
          <div key={i} className={p.active ? "mh-phase on" : "mh-phase"}>
            <span className="mh-phase-n">Giai đoạn {i + 1}</span>
            <h4>{p.title}</h4>
            {p.period ? <p className="mh-phase-period">{p.period}</p> : null}
            <ul>{p.items.map((x, j) => <li key={j}>{x}</li>)}</ul>
          </div>
        ))}
      </div>
      {b.gates.length ? (
        <div className="mh-gates" style={{ "--n": b.phases.length } as CSSProperties}>
          <div className="mh-gates-track" aria-hidden="true" />
          {b.gates.map((g, i) => (
            <div key={i} className="mh-gate" style={{ "--i": i + 1 } as CSSProperties}>
              <span className="mh-gate-dia" aria-hidden="true" />
              <b>{g.title}</b>
              {g.text ? <span>{g.text}</span> : null}
            </div>
          ))}
        </div>
      ) : null}
    </figure>
  );
}

function BlockView({ b }: { b: Block }) {
  switch (b.type) {
    case "text": return <div className="mh-text"><Paras text={b.text} /></div>;
    case "heading": return <h3 className="mh-h3">{b.text}</h3>;
    case "points": return <Points b={b} />;
    case "table": return <Table b={b} />;
    case "callout": return <Callout b={b} />;
    case "cards": return <Cards b={b} />;
    case "steps": return <Steps b={b} />;
    case "funnel": return <Funnel b={b} />;
    case "cycle": return <Cycle b={b} />;
    case "fanout": return <Fanout b={b} />;
    case "roadmap": return <Roadmap b={b} />;
    default: return null;
  }
}

/* ---------------------------------------------------------------- trang */

export default function ModelPage({ doc, preview = false }: { doc: PageDoc; preview?: boolean }) {
  const { hero, sections } = doc;
  const toc = sections.map((s, i) => ({ id: s.id, label: s.nav || s.title, n: two(i) }));
  return (
    <div className="mh">
      <section className="mh-hero">
        <div className="container mh-hero-in">
          <div className="mh-hero-text">
            <nav className="mh-crumb" aria-label="Vị trí trang">
              <a href="/gioi-thieu">Giới thiệu</a>
              <span aria-hidden="true">/</span>
              <span aria-current="page">Mô hình</span>
            </nav>
            {hero.eyebrow ? <span className="mh-eyebrow">{hero.eyebrow}</span> : null}
            <h1>{hero.title}</h1>
            {hero.lead ? <p className="mh-hero-lead"><Inline text={hero.lead} /></p> : null}
            <div className="mh-hero-meta">
              {hero.date ? <span>Cập nhật {hero.date}</span> : null}
              <span>{sections.length} phần</span>
              <a href={`#${sections[0]?.id ?? ""}`} className="mh-hero-start">Đọc mô hình <Arrow /></a>
            </div>
          </div>
          {hero.stats.length ? (
            <aside className="mh-hero-stats" aria-label={hero.stats_note || "Số liệu"}>
              <ol>
                {hero.stats.map((s, i) => (
                  <li key={i}>
                    <strong>{s.value}</strong>
                    <span>{s.label}</span>
                  </li>
                ))}
              </ol>
              {hero.stats_note ? <p>{hero.stats_note}</p> : null}
            </aside>
          ) : null}
        </div>
      </section>

      <div className="container mh-body">
        <ModelToc items={toc} preview={preview} />
        <div className="mh-main">
          {sections.map((s, i) => (
            <section key={s.id} id={s.id} className="mh-sec" aria-labelledby={`${s.id}-t`}>
              <div className="mh-sec-head">
                <span className="mh-sec-num" aria-hidden="true">{two(i)}</span>
                <div>
                  <h2 id={`${s.id}-t`}>{s.title}</h2>
                  {s.lead ? <div className="mh-sec-lead"><Paras text={s.lead} /></div> : null}
                </div>
              </div>
              <div className="mh-sec-body">
                {s.blocks.map((b, j) => <BlockView key={j} b={b} />)}
              </div>
            </section>
          ))}

          <section className="mh-cta">
            <div>
              <h2>Tham gia cộng đồng LeadScan</h2>
              <p>Chia sẻ cơ hội, học và dạy, kết nối người mua – người bán B2B.</p>
            </div>
            <div className="mh-cta-btns">
              <a href="/#dang-ky" className="btn btn-primary">Đăng ký thành viên</a>
              <a href="/doi-tac#dang-ky" className="btn mh-btn-ghost">Đăng ký đối tác</a>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
