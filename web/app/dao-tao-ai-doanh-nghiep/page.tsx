import type { Metadata } from "next";

import ExpertMore from "@/components/training/ExpertMore";
import ProgramLibrary from "@/components/training/ProgramLibrary";
import TrainingSignup from "@/components/training/TrainingSignup";
import { SITE_URL } from "@/lib/seo";
import { SURVEY_PATH } from "@/lib/training-survey";
import { fetchTraining, TRAINING_PATH, TRAINING_SECTION, type TrainingPlan } from "@/lib/training";

/* Trang đào tạo AI doanh nghiệp — dựng theo bản thiết kế "Đào tạo AI LeadScan".
   Thư viện chương trình lấy từ bài viết danh mục "Đào tạo" (/bai-viet/dao-tao): mỗi bài = 1 chương trình,
   ảnh = ảnh bìa + ảnh trong nội dung bài. Phương án & phòng ban lấy từ API (backend/app/models_training.py). */

export const dynamic = "force-dynamic";

const TITLE = "Đào tạo AI thực chiến cho doanh nghiệp – LeadScan";
const DESC =
  "Đào tạo AI thực chiến cho đội kinh doanh, marketing và vận hành: lớp Gen AI cho toàn thể cán bộ, lớp AI theo chuyên ngành, kèm cặp online 1-1. Workshop may đo theo bài toán thực tế của từng doanh nghiệp.";

const OG_IMAGE = "/brand/leadscan-og-dao-tao.jpg"; // ảnh lớp BIDV cắt 1200x630, JPG cho Zalo/Facebook

export const metadata: Metadata = {
  title: TITLE,
  description: DESC,
  alternates: { canonical: TRAINING_PATH },
  openGraph: {
    type: "website",
    locale: "vi_VN",
    siteName: "LeadScan B2B",
    url: TRAINING_PATH,
    title: TITLE,
    description: DESC,
    images: [{ url: OG_IMAGE, width: 1200, height: 630, type: "image/jpeg", alt: "Đào tạo AI cho doanh nghiệp cùng LeadScan" }],
  },
  twitter: { card: "summary_large_image", title: TITLE, description: DESC, images: [OG_IMAGE] },
};

// Dùng khi API lỗi — giữ cho phần phương án + form vẫn hoạt động (khớp TRAINING_PLANS ở backend)
const FALLBACK_PLANS: TrainingPlan[] = [
  {
    "id": "lop-lon",
    "name": "Lớp Gen AI cho toàn thể cán bộ (Offline)",
    "who": "Tối đa 100 người",
    "fmt": "Offline, 3 - 8 giờ, ưu tiên thực hành",
    "intro": "Lớp lớn cho tối đa 100 người: một buổi 3 - 8 giờ, tinh gọn lý thuyết, ưu tiên thực hành với tình huống gắn trực tiếp công việc tại chi nhánh.",
    "price": "4.000.000 đ/giờ",
    "note": "Chưa gồm phụ phí di chuyển",
    "topics": [
      {
        "title": "Tổng quan Gen AI",
        "text": "Tìm hiểu các trợ lý AI phổ biến và xu hướng ứng dụng trong ngân hàng."
      },
      {
        "title": "Xử lý tài liệu",
        "text": "Dùng ChatGPT đọc, tóm tắt quy định, hướng dẫn nghiệp vụ và báo cáo dài."
      },
      {
        "title": "Soạn thảo văn bản",
        "text": "Tạo email, công văn, tờ trình và biên bản họp đúng văn phong."
      },
      {
        "title": "Tư vấn khách hàng",
        "text": "Soạn nội dung giới thiệu sản phẩm và tin nhắn chăm sóc khách hàng."
      },
      {
        "title": "Kỹ thuật Prompt",
        "text": "Thực hành các công thức R-T-F, T-A-G, C-A-R-E và xây dựng bộ prompt mẫu dùng chung."
      },
      {
        "title": "Marketing với AI",
        "text": "Viết bài mạng xã hội, thiết kế poster và banner quảng bá sản phẩm."
      },
      {
        "title": "An toàn thông tin",
        "text": "Nhận diện dữ liệu không nên đưa lên AI, che thông tin nhạy cảm và cảnh giác lừa đảo bằng deepfake."
      },
      {
        "title": "Thực hành poster, banner",
        "text": "Thiết kế poster, banner cho sản phẩm của chi nhánh, có sản phẩm ban đầu chỉ trong vài phút."
      }
    ]
  },
  {
    "id": "ai-agent",
    "name": "Đào tạo AI theo chuyên ngành (offline)",
    "who": "Không quá 30 người",
    "fmt": "Offline, tại địa điểm được chỉ định",
    "intro": "Lớp thực hành không quá 30 người theo chuyên ngành, đào tạo trực tiếp tại địa điểm được chỉ định.",
    "price": "2.000.000 đ/giờ",
    "note": "Chưa gồm phụ phí di chuyển",
    "topics": [
      {
        "title": "Khái niệm & ứng dụng",
        "text": "Khái niệm AI agent và các trường hợp ứng dụng tại chi nhánh."
      },
      {
        "title": "Tự động hóa quy trình",
        "text": "Thiết kế quy trình tự động hóa: tổng hợp báo cáo, soạn thảo văn bản, tra cứu quy định."
      },
      {
        "title": "Thực hành xây dựng agent",
        "text": "Mỗi học viên thực hành xây dựng agent ngay trên máy của mình."
      },
      {
        "title": "Kiểm soát rủi ro",
        "text": "Kiểm soát rủi ro và giới hạn dữ liệu khi dùng agent."
      }
    ]
  },
  {
    "id": "online-1-1",
    "name": "Đào tạo online 1-1",
    "who": "Lãnh đạo, nhân sự chủ chốt có lịch bận",
    "fmt": "Online, 1 giảng viên với 1 học viên",
    "intro": "Kèm cặp trực tuyến một giảng viên kèm một học viên, hợp với lãnh đạo hoặc nhân sự bận lịch.",
    "price": "500.000 đ/giờ",
    "note": "",
    "topics": [
      {
        "title": "Hình thức",
        "text": "Học trực tuyến, 1 giảng viên với 1 học viên."
      },
      {
        "title": "Nội dung theo nhu cầu",
        "text": "Thiết kế theo nhu cầu cá nhân của từng học viên."
      },
      {
        "title": "Thực hành trên công việc",
        "text": "Học đúng vào công việc đang làm, áp dụng được ngay."
      },
      {
        "title": "Đối tượng phù hợp",
        "text": "Lãnh đạo và nhân sự chủ chốt có lịch bận."
      }
    ]
  }
];
const FALLBACK_DEPTS = ["Ban lãnh đạo", "Kinh doanh / Sales", "Marketing", "Vận hành", "Nhân sự / Hành chính", "Tài chính / Kế toán", "Chăm sóc khách hàng", "Công nghệ / IT", "Toàn bộ doanh nghiệp", "Khác", "Chưa xác định, cần tư vấn"];

const FIELDS = ["Kinh doanh", "Marketing automation", "Năng suất làm việc", "Thiết kế lại quy trình (workflow)", "Vận hành", "AI cho CEO"];
const STEPS = [
  "Thống nhất phương án, đối tượng học viên và nhu cầu riêng của doanh nghiệp.",
  "Chốt lịch, địa điểm hoặc nền tảng học và điều chỉnh nội dung cho sát nghiệp vụ.",
  "Tổ chức đào tạo: bắt đầu bằng lớp Gen AI cho toàn thể cán bộ, sau đó lớp AI theo chuyên ngành cho nhóm nghiệp vụ và kèm cặp online 1-1 khi cần.",
  "Tổng kết, thu thập phản hồi và đề xuất bước tiếp theo.",
];

function Sprite({ id, size = 18 }: { id: string; size?: number }) {
  return <svg className="icon" style={{ width: size, height: size }} aria-hidden="true"><use href={`#${id}`} /></svg>;
}

export default async function TrainingPage() {
  const data = await fetchTraining();
  const programs = data?.programs ?? [];
  const plans = data?.plans?.length ? data.plans : FALLBACK_PLANS;
  const depts = data?.departments?.length ? data.departments : FALLBACK_DEPTS;

  const jsonLd = {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Service",
        name: "Đào tạo AI thực chiến cho doanh nghiệp",
        serviceType: "Đào tạo AI doanh nghiệp",
        description: DESC,
        url: `${SITE_URL}${TRAINING_PATH}`,
        areaServed: "VN",
        provider: { "@type": "Organization", name: "LeadScan", url: SITE_URL },
        offers: plans.map((p) => ({ "@type": "Offer", name: p.name, description: `${p.intro} Giá ${p.price}, chưa gồm VAT.` })),
      },
      {
        "@type": "BreadcrumbList",
        itemListElement: [
          { "@type": "ListItem", position: 1, name: "Trang chủ", item: SITE_URL },
          { "@type": "ListItem", position: 2, name: "Giới thiệu", item: `${SITE_URL}/gioi-thieu` },
          { "@type": "ListItem", position: 3, name: "Đào tạo AI doanh nghiệp", item: `${SITE_URL}${TRAINING_PATH}` },
        ],
      },
    ],
  };

  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }} />

      <section className="tr-hero">
        <div className="tr-hero-dots" aria-hidden="true" />
        <div className="container tr-hero-in">
          <nav className="tr-crumb" aria-label="Đường dẫn">
            <a href="/">Trang chủ</a><span aria-hidden="true">/</span><a href="/gioi-thieu">Giới thiệu</a><span aria-hidden="true">/</span><span aria-current="page">Đào tạo AI doanh nghiệp</span>
          </nav>
          <div className="tr-hero-grid">
            <div>
              <p className="tr-kicker">Đào tạo AI thực chiến cho doanh nghiệp</p>
              <h1 className="tr-slogan">
                <span className="ln"><span className="s1">Đối thủ đang</span> <span className="s2">tăng tốc.</span></span>
                <span className="ln"><span className="s3">Doanh nghiệp bạn</span> <span className="s4">đã sẵn sàng?</span></span>
              </h1>
              <p className="tr-lead">Có ChatGPT, Claude hay Gemini chưa phải là lợi thế.<br /><strong>Lợi thế nằm ở cách đội ngũ biến AI thành hiệu quả công việc.</strong></p>
              <div className="tr-hero-rule" aria-hidden="true" />
              <div className="tr-hero-cta">
                <a href="#dang-ky" className="btn btn-primary">Nâng cao năng lực AI cho đội ngũ <Sprite id="i-arrow" size={16} /></a>
                <a href="#chuong-trinh" className="btn tr-btn-ghost">Xem chương trình đã triển khai</a>
              </div>
              <p className="tr-hero-note">Đào tạo theo bài toán thực tế của từng doanh nghiệp.</p>
            </div>
            <svg className="tr-hero-visual" viewBox="0 0 340 310" aria-hidden="true">
              <g stroke="#DCE8F4" strokeWidth="1" opacity=".14"><path d="M36 250H305 M36 190H305 M36 130H305 M36 70H305" /></g>
              <path d="M44 231 L127 153 L171 188 L289 42 L289 250 H44 Z" fill="#FFCD00" opacity=".07" />
              <path d="M44 231 L127 153 L171 188 L289 42" fill="none" stroke="#FFCD00" strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" />
              <path d="M241 49 L289 42 L296 90" fill="none" stroke="#FFCD00" strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" />
              <circle cx="44" cy="231" r="5" fill="#FFCD00" />
            </svg>
          </div>
        </div>
      </section>

      <ul className="container tr-stats" aria-label="Số liệu đào tạo">
        <li><b>15 năm</b><span>kinh nghiệm công nghệ, martech, vận hành</span></li>
        {programs.length ? <li><b>{programs.length}</b><span>chương trình đào tạo, chia sẻ đã ghi lại</span></li> : null}
        <li><b>1 → 100</b><span>học viên mỗi lớp, từ kèm cặp 1‑1 tới lớp toàn thể cán bộ</span></li>
        <li><b>3 hình thức</b><span>lớp Gen AI · lớp theo chuyên ngành · kèm cặp 1‑1</span></li>
      </ul>

      <div className="tr-wrap">
        <div className="container">
          {/* Chuyên gia đào tạo */}
          <section className="tr-card tr-expert" aria-labelledby="h-gv">
            <div className="tr-eyebrow">Chuyên gia đào tạo</div>
            <div className="tr-profile">
              <div className="tr-person">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img className="tr-avatar" src="/dao-tao/tony-xuan-phuc.webp" alt="Chân dung Tony Xuân Phúc" width={120} height={120} />
                <div>
                  <h2 id="h-gv">Tony Xuân Phúc</h2>
                  <div className="tr-role">Founder &amp; CEO MCV Network</div>
                  <p>15 năm kinh nghiệm trong công nghệ, martech, thương mại số và vận hành sản phẩm. Từng tham gia điều hành và xây dựng tại <b>Phong Vũ</b>, <b>Vnshop</b> và <b>Miraway</b>.</p>
                </div>
              </div>
              <div>
                <h3>Lĩnh vực đào tạo</h3>
                <div className="tr-tags">{FIELDS.map((t) => <span key={t} className="tr-tag">{t}</span>)}</div>
                <p className="tr-small">Trực tiếp đào tạo AI thực chiến cho đội kinh doanh, marketing và vận hành. Workshop may đo theo bài toán thực tế của từng doanh nghiệp.</p>
              </div>
              <div>
                <h3>Quy trình đào tạo</h3>
                <ol className="tr-steps">{STEPS.map((s) => <li key={s}>{s}</li>)}</ol>
              </div>
            </div>
            <ExpertMore />
          </section>

          {/* Thư viện chương trình */}
          <section className="tr-card tr-lib" id="chuong-trinh" aria-labelledby="h-lib">
            {programs.length ? (
              <ProgramLibrary programs={programs} />
            ) : (
              <>
                <div className="tr-eyebrow">Thư viện chương trình</div>
                <h2 id="h-lib">Các chương trình đào tạo đã và sắp triển khai</h2>
                <p className="tr-muted">{data ? "Thư viện chương trình đang được cập nhật." : "Chưa tải được thư viện chương trình, vui lòng tải lại trang sau ít phút."}</p>
              </>
            )}
            <p className="tr-libfoot">
              <a href={`/bai-viet/${TRAINING_SECTION}`} className="link-arrow">Xem tất cả bài viết về đào tạo <Sprite id="i-arrow" size={16} /></a>
            </p>
          </section>

          {/* Phương án + form đăng ký */}
          <TrainingSignup plans={plans} departments={depts} />

          <section className="tr-contact">
            <div>
              <h2>Cần tư vấn phương án đào tạo phù hợp với doanh nghiệp?</h2>
              <p>Trao đổi trực tiếp cùng LeadScan để xác định nhu cầu và lựa chọn hình thức đào tạo phù hợp với đội ngũ của bạn.</p>
              <p className="tr-contact-links">
                <a href="tel:+84877770788"><Sprite id="i-phone" size={16} /> +848 7777 0788</a>
                <a href="mailto:contact@leadscan.net"><Sprite id="i-mail" size={16} /> contact@leadscan.net</a>
              </p>
            </div>
            <a href={SURVEY_PATH} className="btn btn-primary">Gửi nhu cầu đào tạo <Sprite id="i-arrow" size={16} /></a>
          </section>
        </div>
      </div>
    </>
  );
}
