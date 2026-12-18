/** Đào tạo AI doanh nghiệp (/dao-tao-ai-doanh-nghiep): kiểu dữ liệu + gọi API phía máy chủ. */

export interface ProgramImage {
  src: string;
  caption: string;
}

/** 1 chương trình = 1 bài viết danh mục "Đào tạo" */
export interface TrainingProgram {
  slug: string;
  title: string;
  excerpt: string;
  category: string;
  org: string;
  event_date: string | null;
  status: "upcoming" | "completed";
  images: ProgramImage[];
  published_at: string | null;
}

export interface TrainingPlan {
  id: string;
  name: string;
  who: string;
  fmt: string;
  intro: string;
  price: string;
  note: string;
  /** Thẻ nội dung của phương án (tiêu đề + mô tả) */
  topics?: { title: string; text: string }[];
}

export interface TrainingPage {
  programs: TrainingProgram[];
  plans: TrainingPlan[];
  departments: string[];
}

export interface TrainingRequestAdmin {
  id: number;
  status: string;
  company_name: string;
  contact_name: string;
  phone: string;
  email: string;
  departments: string[];
  problem: string;
  needs_consultation: boolean;
  plan_id: string;
  plan_name: string;
  source: string;
  utm_source: string;
  utm_medium: string;
  utm_campaign: string;
  note: string;
  consent_at: string | null;
  email_sent_at: string | null;
  created_at: string;
}

export interface TrainingMeta {
  statuses: Record<string, string>;
  inbox: string;
  mail_ready: boolean;
  plans: Record<string, string>;
}

export const TRAINING_PATH = "/dao-tao-ai-doanh-nghiep";
export const TRAINING_SECTION = "dao-tao";

export const REQUEST_STATUS_CLASS: Record<string, string> = {
  new: "s-new",
  contacted: "s-contacted",
  proposal: "s-contacted",
  won: "s-active",
  closed: "s-suspended",
};

const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

/** Dữ liệu trang; null nếu API lỗi (trang vẫn hiện phần tĩnh + form). */
export async function fetchTraining(): Promise<TrainingPage | null> {
  try {
    const r = await fetch(`${API}/api/training`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return (await r.json()) as TrainingPage;
  } catch (e) {
    console.error("Không tải được dữ liệu trang đào tạo:", e);
    return null;
  }
}
