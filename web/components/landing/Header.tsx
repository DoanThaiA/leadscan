"use client";

import "@/components/auth/auth.css";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Logo } from "@/components/brand/Logo";
import { type AuthMe, fetchMe, initials, logout, nextStep, shortName } from "@/lib/account";
import { DEFAULT_SECTION, sectionHref } from "@/lib/blog";

/**
 * base: tiền tố cho link neo khi dùng ngoài trang chủ (vd "/" trên /tuyen-dung → "/#bang-gia").
 * extra: link thêm vào menu (vd mục "Tuyển dụng" đang xem).
 */
type SubLink = { href: string; label: string; desc?: string };
type NavLink = { href: string; label: string; active?: boolean; posts?: boolean; sub?: SubLink[] };

/** Trang riêng luôn có trên menu (không phải link neo trong trang chủ).
 *  posts = xổ xuống các danh mục bài viết; sub = xổ xuống các trang con (rê chuột / bấm mũi tên). */
const PAGES: NavLink[] = [
  {
    href: "/gioi-thieu", label: "Giới thiệu", sub: [
      { href: "/gioi-thieu", label: "Về LeadScan", desc: "Hồ sơ công ty, 3 mảng hoạt động" },
      { href: "/gioi-thieu/mo-hinh", label: "Mô hình", desc: "Phễu nội dung & nền kinh tế điểm" },
    ],
  },
  { href: "/co-hoi", label: "Cơ hội" },
  { href: "/su-kien", label: "Sự kiện" },
  { href: "/dao-tao-ai-doanh-nghiep", label: "Đào tạo" },
  {
    href: "/tai-nguyen", label: "Tài nguyên", sub: [
      { href: "/tai-nguyen", label: "Thư viện tài nguyên", desc: "Video, slide, mẫu, báo cáo B2B" },
      { href: "/cong-cu", label: "Công cụ miễn phí", desc: "Tính CAC, ROI, thuế GTGT, mẫu báo giá" },
    ],
  },
  { href: "/bai-viet", label: "Bài viết", posts: true },
];

type PostSection = { slug: string; name: string; count: number };
// Hiện ngay khi chưa tải xong danh mục; Cẩm nang luôn có trang riêng
const FALLBACK_SECTIONS: PostSection[] = [{ slug: DEFAULT_SECTION, name: "Cẩm nang", count: 0 }];

function Avatar({ me }: { me: AuthMe }) {
  const [broken, setBroken] = useState(false);
  const pic = me.user?.picture;
  return pic && !broken ? (
    // ảnh đại diện Google: thẻ img thường, không qua next/image
    <img className="acct-av" src={pic} alt="" referrerPolicy="no-referrer" onError={() => setBroken(true)} />
  ) : (
    <span className="acct-av" aria-hidden="true">{initials(me.user?.full_name)}</span>
  );
}

/** Các mục menu tài khoản theo hồ sơ đang có (dùng cho cả menu xổ desktop và menu mobile) */
function acctLinks(me: AuthMe): { href: string; label: string; warn?: boolean }[] {
  const out: { href: string; label: string; warn?: boolean }[] = [];
  const step = nextStep(me);
  if (step.pending) out.push({ href: step.href, label: step.label === "Hoàn tất hồ sơ" ? "Hoàn tất hồ sơ (chọn vai trò)" : step.label, warn: true });
  if (me.member?.active) out.push({ href: "/thanh-vien", label: "Cổng thành viên" }, { href: "/thanh-vien/tai-khoan", label: "Tài khoản" });
  if (me.partner?.active && me.partner.verified) out.push({ href: "/doi-tac/tong-quan", label: "Cổng đối tác" });
  if (me.user?.email_verified && (me.member || me.partner) && !(me.member && me.partner)) {
    out.push(me.member ? { href: "/bat-dau?vai-tro=doi-tac", label: "Trở thành đối tác" } : { href: "/bat-dau?vai-tro=thanh-vien", label: "Thêm hồ sơ doanh nghiệp" });
  }
  return out;
}

/** Dòng phụ dưới tên: doanh nghiệp (thành viên) hoặc email */
const subLine = (me: AuthMe) => me.member?.company || me.user?.email || "";

function AccountMenu({ me, onLogout }: { me: AuthMe; onLogout: () => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return (
    <div ref={ref} className={open ? "acct open" : "acct"}>
      <button type="button" className="acct-btn" aria-haspopup="menu" aria-expanded={open} aria-controls="acctMenu" onClick={() => setOpen((o) => !o)}>
        <Avatar me={me} />
        <span className="nm">{shortName(me)}</span>
        <svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true"><path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </button>
      <div className="acct-menu" id="acctMenu" role="menu" aria-label="Tài khoản">
        <div className="acct-head">
          <b>{me.user?.full_name}</b>
          <span>{subLine(me)}</span>
        </div>
        {acctLinks(me).map((l) => (
          <a key={l.href} role="menuitem" href={l.href} className={l.warn ? "acct-warn" : undefined}>{l.label}</a>
        ))}
        <button type="button" role="menuitem" className="acct-out" onClick={onLogout}>Đăng xuất</button>
      </div>
    </div>
  );
}

export default function Header({ base = "", extra = [] }: { base?: string; extra?: NavLink[] }) {
  const links: NavLink[] = [...PAGES];
  for (const e of extra) {
    const i = links.findIndex((l) => l.href === e.href); // trùng link sẵn có → thay tại chỗ (vd đánh dấu đang xem)
    if (i >= 0) links[i] = { ...links[i], ...e };
    else links.push(e);
  }
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [sections, setSections] = useState<PostSection[]>(FALLBACK_SECTIONS);
  const [drop, setDrop] = useState<string | null>(null); // menu xổ đang mở (href của mục cha; rê chuột / bấm / bàn phím)
  const hovering = useRef<string | null>(null); // chuột đang ở trên menu nào → bấm mũi tên không đóng menu vừa mở do rê chuột
  const path = usePathname();

  // Danh mục bài viết đang bật: chỉ hiện danh mục đã có bài (Cẩm nang luôn hiện)
  useEffect(() => {
    fetch("/api/articles/sections")
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { items: PostSection[] } | null) => {
        if (d?.items) setSections(d.items.filter((x) => x.count > 0 || x.slug === DEFAULT_SECTION));
      })
      .catch(() => {});
  }, []);

  // Bấm ra ngoài → đóng menu xổ
  useEffect(() => {
    if (!drop) return;
    const onDown = (e: PointerEvent) => {
      if ((e.target as Element | null)?.closest?.(".nav-drop")?.getAttribute("data-drop") !== drop) setDrop(null);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [drop]);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 10);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        setDrop(null);
      }
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  // Đã đăng nhập → thay nút Đăng nhập / Đăng ký bằng nút "bước tiếp theo" + menu tài khoản (GET /api/auth/me)
  const [acct, setAcct] = useState<AuthMe | null>(null);
  useEffect(() => {
    fetchMe().then((m) => setAcct(m.user ? m : null));
  }, []);
  async function signOut() {
    await logout();
    setAcct(null);
    location.reload();
  }

  const close = () => setOpen(false);

  return (
    <>
      <a href="#main" className="skip">Bỏ qua tới nội dung chính</a>
      <div className="announce">
        <a href="/doi-tac">
          Biết cơ hội B2B? Đăng lên sàn, <b>nhận ít nhất 1 ly cafe</b>{" "}
          <svg className="icon" style={{ width: 14, height: 14 }}><use href="#i-arrow" /></svg>
        </a>
      </div>

      <header id="top" className={scrolled ? "scrolled" : undefined}>
        <div className="container nav nav-wide">
          <a href={base || "#top"} className="logo" aria-label={base ? "LeadScan – trang chủ" : "LeadScan – về đầu trang"}>
            <Logo height={26} />
          </a>
          <nav className="nav-links" aria-label="Điều hướng chính">
            {links.map((l) => {
              if (!l.posts && !l.sub) {
                return <a key={l.href} href={l.href} className={l.active ? "on" : undefined} aria-current={l.active ? "page" : undefined}>{l.label}</a>;
              }
              const isOpen = drop === l.href;
              const menuId = l.posts ? "navPosts" : `navSub-${l.href.replace(/\W+/g, "")}`;
              return (
                <div
                  key={l.href}
                  data-drop={l.href}
                  className={isOpen ? "nav-drop open" : "nav-drop"}
                  onPointerEnter={(e) => {
                    if (e.pointerType !== "mouse") return; // cảm ứng: chỉ mở khi bấm mũi tên
                    hovering.current = l.href;
                    setDrop(l.href);
                  }}
                  onPointerLeave={(e) => {
                    if (e.pointerType !== "mouse") return;
                    hovering.current = null;
                    setDrop((d) => (d === l.href ? null : d));
                  }}
                >
                  <a href={l.href} className={l.active ? "on" : undefined} aria-current={l.active ? "page" : undefined}>{l.label}</a>
                  <button type="button" className="nav-drop-btn" aria-expanded={isOpen} aria-controls={menuId} aria-label={l.posts ? "Danh mục bài viết" : `Trang trong mục ${l.label}`} onClick={() => setDrop((d) => (hovering.current === l.href || d !== l.href ? l.href : null))}>
                    <svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true"><path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
                  </button>
                  {l.posts ? (
                    <div className="nav-drop-menu" id={menuId} role="menu" aria-label="Danh mục bài viết">
                      {sections.map((x) => (
                        <a key={x.slug} role="menuitem" href={sectionHref(x.slug)} onClick={() => setDrop(null)}>
                          {x.name}
                          {x.count ? <span>{x.count}</span> : null}
                        </a>
                      ))}
                      <a role="menuitem" href={l.href} className="all" onClick={() => setDrop(null)}>Tất cả bài viết →</a>
                    </div>
                  ) : (
                    <div className="nav-drop-menu nav-drop-pages" id={menuId} role="menu" aria-label={l.label}>
                      {l.sub!.map((x) => (
                        <a key={x.href} role="menuitem" href={x.href} className={path === x.href ? "cur" : undefined} aria-current={path === x.href ? "page" : undefined} onClick={() => setDrop(null)}>
                          <b>{x.label}</b>
                          {x.desc ? <small>{x.desc}</small> : null}
                        </a>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </nav>
          <div className="nav-actions">
            {acct ? (
              <>
                <a href={nextStep(acct).href} className="btn btn-primary btn-sm">{nextStep(acct).label}</a>
                <AccountMenu me={acct} onLogout={signOut} />
              </>
            ) : (
              <>
                <a href="/dang-nhap" className="login">Đăng nhập</a>
                <a href="/doi-tac#dang-ky" className="btn btn-outline btn-sm">Đăng ký đối tác</a>
                <a href={`${base}#dang-ky`} className="btn btn-primary btn-sm">Đăng ký thành viên</a>
              </>
            )}
          </div>
          <button
            className="burger"
            id="burger"
            aria-label={open ? "Đóng menu" : "Mở menu"}
            aria-expanded={open}
            aria-controls="mobileMenu"
            onClick={() => setOpen((o) => !o)}
          >
            <svg className="icon" style={{ width: 26, height: 26 }}><use href="#i-menu" /></svg>
          </button>
        </div>
        <div className={open ? "mobile-menu open" : "mobile-menu"} id="mobileMenu">
          {links.map((l) => (
            <div key={l.href}>
              <a href={l.href} onClick={close}>{l.label}</a>
              {l.posts ? (
                <div className="mobile-sub">
                  {sections.map((x) => <a key={x.slug} href={sectionHref(x.slug)} onClick={close}>{x.name}</a>)}
                </div>
              ) : l.sub ? (
                <div className="mobile-sub">
                  {l.sub.map((x) => <a key={x.href} href={x.href} onClick={close}>{x.label}</a>)}
                </div>
              ) : null}
            </div>
          ))}
          {acct ? (
            <>
              <div className="mobile-acct">
                <Avatar me={acct} />
                <div>
                  <b>{acct.user?.full_name}</b>
                  <span>{subLine(acct)}</span>
                </div>
              </div>
              {acctLinks(acct).map((l) => (
                <a key={l.href} href={l.href} onClick={close}>{l.label}</a>
              ))}
              <button type="button" className="mobile-out" onClick={signOut}>Đăng xuất</button>
            </>
          ) : (
            <>
              <a href="/dang-nhap" onClick={close}>Đăng nhập</a>
              <a href={`${base}#dang-ky`} className="btn btn-primary" onClick={close}>Đăng ký thành viên</a>
              <a href="/doi-tac#dang-ky" className="btn btn-outline" onClick={close}>Đăng ký đối tác</a>
            </>
          )}
        </div>
      </header>
    </>
  );
}
