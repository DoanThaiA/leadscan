/** Khảo sát nhu cầu đào tạo AI (/khao-sat-dao-tao-ai): câu hỏi, lựa chọn + kiểu dữ liệu quản trị.
 *  Danh sách ngành phải khớp TRAINING_SURVEY_INDUSTRIES (backend/app/models_training.py) — máy chủ kiểm tra ngành. */

export const SURVEY_PATH = "/khao-sat-dao-tao-ai";

export const SURVEY_LEVELS = ["Không cần", "Ít", "Vừa", "Cần", "Rất cần"];

/** Công việc chung — hiện cho mọi ngành, sau các dòng gợi ý theo ngành */
export const SURVEY_COMMON_TASKS = [
  "Soạn thảo văn bản, email, báo cáo, biên bản",
  "Marketing: nội dung, ảnh, video, mạng xã hội",
  "Kinh doanh: tìm khách hàng, báo giá, đề xuất",
  "Chăm sóc khách hàng, trả lời tin nhắn, chatbot",
  "Phân tích số liệu, báo cáo quản trị",
  "Kế toán, tài chính, nhân sự, hành chính",
  "Tự động hoá quy trình lặp lại",
  "An toàn thông tin khi dùng AI",
];

/** Ngành nghề → công việc gợi ý riêng của ngành (dòng viền vàng) */
export const SURVEY_INDUSTRIES: Record<string, string[]> = {
  "Sản xuất / Công nghiệp": ["Kế hoạch sản xuất, năng suất", "Kiểm soát chất lượng, xử lý lỗi", "Kho, tồn kho, chuỗi cung ứng", "Quản lý đại lý / nhà phân phối"],
  "Thương mại / Bán lẻ / Phân phối": ["Quản lý đại lý, cửa hàng", "Chương trình khuyến mãi, tích điểm", "Dự báo nhu cầu, tồn kho", "Mô tả sản phẩm, đăng sàn TMĐT"],
  "Tài chính / Ngân hàng / Bảo hiểm": ["Tư vấn sản phẩm, bán chéo", "Rà soát văn bản, tuân thủ", "Phân tích hồ sơ, đánh giá rủi ro"],
  "Logistics / Vận tải": ["Điều phối vận hành, theo dõi đơn", "Báo giá cước, chứng từ, hải quan", "Xử lý khiếu nại, tối ưu chi phí"],
  "Bất động sản / Xây dựng": ["Báo giá, bóc tách khối lượng, hồ sơ thầu", "Nội dung bán hàng, tư vấn dự án", "Quản lý tiến độ, hồ sơ pháp lý"],
  "Giáo dục / Đào tạo": ["Thiết kế giáo án, bài giảng, đề kiểm tra", "Tuyển sinh, tư vấn học viên", "Tạo học liệu: slide, video, bài tập"],
  "Y tế / Dược / Chăm sóc sức khoẻ": ["Tư vấn và chăm sóc khách hàng", "Tài liệu truyền thông, hướng dẫn", "Tra cứu, tổng hợp tài liệu chuyên môn"],
  "Công nghệ / Phần mềm": ["Hỗ trợ lập trình, kiểm thử, tài liệu", "Phân tích yêu cầu, quản lý sản phẩm", "Tích hợp AI vào sản phẩm"],
  "Dịch vụ / Tư vấn / Agency": ["Soạn đề xuất, báo giá, hợp đồng", "Nghiên cứu khách hàng, tổng hợp tài liệu", "Sản xuất nội dung cho khách hàng"],
  "Nhà hàng / Khách sạn / Du lịch": ["Đặt chỗ, tư vấn, chăm sóc khách", "Nội dung quảng bá, phản hồi đánh giá", "Lập ca, quản lý kho, chi phí"],
  "Cơ quan / Hiệp hội / Phi lợi nhuận": ["Soạn công văn, báo cáo", "Truyền thông, kết nối hội viên, sự kiện", "Tổng hợp thông tin, nghiên cứu chính sách"],
  Khác: [],
};

export const SURVEY_AI_USAGE = ["Chưa ai dùng", "Một vài cá nhân tự dùng", "Nhiều người dùng, chưa có quy trình", "Đã triển khai trong một số quy trình"];

export const SURVEY_DEPARTMENTS = [
  "Ban lãnh đạo", "Kinh doanh", "Marketing", "Vận hành / Sản xuất", "Nhân sự / Hành chính", "Tài chính / Kế toán",
  "Chăm sóc khách hàng", "Công nghệ / IT", "Toàn bộ doanh nghiệp",
];

export const SURVEY_MODES = ["Lớp lớn toàn công ty", "Workshop theo bộ phận", "Lớp xây AI agent", "Kèm cặp 1-1", "Chưa rõ, cần tư vấn"];

/** [giá trị lưu, nhãn ngắn trên nút] */
export const SURVEY_GOALS: [string, string][] = [
  ["Hiểu đúng về AI và dùng an toàn", "Hiểu đúng & dùng AI an toàn"],
  ["Tiết kiệm thời gian hằng ngày", "Tiết kiệm thời gian"],
  ["Tự động hoá báo cáo, quy trình", "Tự động hoá quy trình"],
  ["Tìm khách hàng và bán hàng", "Tìm khách & bán hàng"],
  ["Sản xuất nội dung marketing", "Nội dung marketing"],
  ["Xây trợ lý AI / AI agent", "Xây trợ lý AI"],
  ["Chiến lược AI cho lãnh đạo", "Chiến lược AI cho lãnh đạo"],
];

export const SURVEY_BARRIERS: [string, string][] = [
  ["Chưa biết bắt đầu từ đâu", "Chưa biết bắt đầu"],
  ["Lo lộ dữ liệu / bảo mật", "Lo bảo mật"],
  ["Kết quả AI thiếu tin cậy", "Kết quả thiếu tin cậy"],
  ["Thiếu thời gian học", "Thiếu thời gian"],
  ["Nhân sự ngại thay đổi", "Nhân sự ngại thay đổi"],
  ["Chưa có công cụ / ngân sách", "Chưa có công cụ"],
];

/** Tách ô "bài toán tốn thời gian nhất" thành từng việc (khớp pain_items ở máy chủ) */
export const painItems = (s: string) =>
  s.split(/\n|;/).map((x) => x.replace(/^\s*(\d+[.)]|[-•*])\s*/, "").trim()).filter(Boolean);

export interface SurveyTask {
  task: string;
  level: number;
  level_name: string;
  industry: boolean;
}

export interface TrainingSurveyAdmin {
  id: number;
  status: string;
  company_name: string;
  contact_name: string;
  email: string;
  phone: string;
  industry: string;
  ai_usage: string;
  learners: number;
  mode: string;
  answers: {
    tasks?: SurveyTask[];
    pain?: string;
    departments?: string[];
    goals?: string[];
    barriers?: string[];
    extra_note?: string;
    hours?: number | null;
    sessions?: number | null;
    start_date?: string | null;
    place?: string;
    opinion?: string;
  };
  source: string;
  utm_source: string;
  utm_medium: string;
  utm_campaign: string;
  note: string;
  email_sent_at: string | null;
  receipt_sent_at: string | null;
  created_at: string;
}
