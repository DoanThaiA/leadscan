import "./survey.css";

import type { Metadata } from "next";

import TrainingSurvey from "@/components/training/TrainingSurvey";
import { SURVEY_PATH } from "@/lib/training-survey";

/* Khảo sát nhu cầu đào tạo AI — trang công khai, gửi link cho khách hàng trước khi thiết kế chương trình.
   Gửi → lưu DB (quản trị: /admin/dao-tao, tab Khảo sát) + email hộp thư đào tạo + bản sao cho khách. */

const TITLE = "Khảo sát nhu cầu đào tạo AI – LeadScan";
const DESC = "Khảo sát ngắn 3–5 phút giúp LeadScan thiết kế chương trình đào tạo AI sát với công việc thực tế của doanh nghiệp.";

const OG_IMAGE = "/brand/leadscan-og-dao-tao.jpg"; // ảnh lớp BIDV cắt 1200x630, JPG cho Zalo/Facebook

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
    images: [{ url: OG_IMAGE, width: 1200, height: 630, type: "image/jpeg", alt: "Đào tạo AI cho doanh nghiệp cùng LeadScan" }],
  },
  twitter: { card: "summary_large_image", title: TITLE, description: DESC, images: [OG_IMAGE] },
};

export default function SurveyPage() {
  return (
    <div className="ks">
      <main className="ks-wrap" id="main">
        <h1>Khảo sát nhu cầu đào tạo AI</h1>
        <p className="ks-lead">LeadScan · Mất khoảng 3–5 phút</p>
        <TrainingSurvey />
      </main>
    </div>
  );
}
