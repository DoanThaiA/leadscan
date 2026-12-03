import "./survey.css";

import type { Metadata } from "next";

import TrainingSurvey from "@/components/training/TrainingSurvey";
import { SURVEY_PATH } from "@/lib/training-survey";

/* Khảo sát nhu cầu đào tạo AI — trang công khai, gửi link cho khách hàng trước khi thiết kế chương trình.
   Gửi → lưu DB (quản trị: /admin/dao-tao, tab Khảo sát) + email hộp thư đào tạo + bản sao cho khách. */

const TITLE = "Khảo sát nhu cầu đào tạo AI – LeadScan";
const DESC = "Khảo sát ngắn 3–5 phút giúp LeadScan thiết kế chương trình đào tạo AI sát với công việc thực tế của doanh nghiệp.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESC,
  alternates: { canonical: SURVEY_PATH },
  robots: { index: false, follow: true }, // link gửi riêng cho khách, không cần lên kết quả tìm kiếm
  openGraph: {
    type: "website",
    locale: "vi_VN",
    siteName: "LeadScan B2B",
    url: SURVEY_PATH,
    title: TITLE,
    description: DESC,
    images: [{ url: "/dao-tao/bidv-1.webp", width: 1400, height: 788, alt: "Đào tạo AI cho doanh nghiệp cùng LeadScan" }],
  },
};

export default function SurveyPage() {
  return (
    <div className="ks">
      <header className="ks-top">
        <div className="in">
          <a href="/dao-tao-ai-doanh-nghiep" aria-label="LeadScan – Đào tạo AI doanh nghiệp">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/brand/leadscan-logo-reverse.svg" alt="LeadScan" className="ks-logo" width={176} height={34} />
          </a>
        </div>
      </header>
      <main className="ks-wrap" id="main">
        <h1>Khảo sát nhu cầu đào tạo AI</h1>
        <p className="ks-lead">LeadScan · Mất khoảng 3–5 phút</p>
        <TrainingSurvey />
      </main>
    </div>
  );
}
