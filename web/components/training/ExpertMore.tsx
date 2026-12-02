"use client";

import { useState } from "react";

const LESSONS = [
  ["Bài 1: Tiến hóa hay cách mạng?", "Tự chấm mức độ đưa AI vào doanh nghiệp, phân biệt cải tiến dần với thay đổi cách vận hành."],
  ["Bài 2: Bóc tách công việc của CEO", "Liệt kê 20 việc gần nhất, xếp vào 4 tầng (thao tác, xử lý, phán đoán, định hướng), ghi số giờ và chọn 3 việc giao cho AI đầu tiên."],
  ["Bài 3: Nguyên lý nhân bản trí tuệ", "Viết 5 nguyên tắc ra quyết định có số, có ngưỡng, theo khung 3 lớp: ký ức, nguyên tắc, tác vụ."],
  ["Bài 4: Từ tư duy đến sản phẩm với Lumi", "Hiểu nhân viên AI khác chatbot ra sao và chọn việc đầu tiên theo 4 tiêu chí: lặp lại nhiều, đã có tài liệu, rủi ro thấp, đo được."],
  ["Bài 5: Thực hành tạo Lumi trên Genify", "Lập phiếu giao việc, nạp tri thức doanh nghiệp, thử thách bằng 10 câu hỏi rồi cho chạy trên một kênh ít rủi ro."],
  ["Bài 6: Kiểm soát và lộ trình 90 ngày", "4 cấp độ giao quyền, 4 loại việc không bao giờ giao, 3 chỉ số cấp CEO và phiếu cam kết 90 ngày."],
];

const OUTCOMES = [
  ["Bản đồ công việc của chính bạn", "20 việc xếp vào 4 tầng, có số giờ từng việc và 3 việc đã khoanh để giao cho AI đầu tiên."],
  ["5 nguyên tắc quyết định có số, có ngưỡng", "Cách bạn đang quyết định được viết thành câu, có con số, có điều kiện, có điều không được làm và ngưỡng phải dừng lại hỏi người."],
  ["Nhân viên AI Lumi đầu tiên đang làm việc thật", "Do chính bạn tạo trên nền tảng Genify, đã nạp tri thức của doanh nghiệp, đã qua bài thử thách 10 câu và đang chạy trên một kênh ít rủi ro."],
  ["Cam kết 90 ngày rõ ràng", "Một tác vụ, một người giữ hệ thống, một ngày cụ thể để xem lại kết quả, kèm mục tiêu quý về số giờ lấy lại và tỷ lệ đạt chuẩn."],
  ["Giao việc mà vẫn ngủ ngon", "Nắm 4 cấp độ giao quyền, 4 loại việc không bao giờ giao, các chốt an toàn trên màn hình Lumi và vòng huấn luyện hàng tuần."],
  ["Đo được AI đang giúp hay đang làm mất thêm thời gian", "3 chỉ số cấp CEO: số giờ lấy lại mỗi tuần, tỷ lệ kết quả đạt chuẩn và số tác vụ đã lên cấp 3, cùng công thức tính giá trị kinh doanh."],
];

/** "Xem thêm hồ sơ": chương trình tiêu biểu Nhân bản trí tuệ CEO (6 bài + kết quả đạt được) */
export default function ExpertMore() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <div className="tr-more-bar">
        <button type="button" className="tr-linkbtn" aria-expanded={open} aria-controls="tr-more" onClick={() => setOpen((o) => !o)}>
          {open ? "Thu gọn hồ sơ" : "Xem thêm hồ sơ & chương trình tiêu biểu"}
          <svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true" style={{ transform: open ? "rotate(180deg)" : undefined }}><path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </button>
        <a href="#dang-ky" className="btn btn-primary btn-sm">Đăng ký nhu cầu đào tạo</a>
      </div>
      <div className="tr-more" id="tr-more" hidden={!open}>
        <p>
          Song song với việc xây dựng doanh nghiệp, anh trực tiếp thiết kế và đứng lớp các chương trình AI thực chiến cho đội ngũ kinh doanh, marketing và vận hành,
          giúp lãnh đạo đưa AI vào công việc hằng ngày, không dừng ở lý thuyết. Anh đồng thời điều hành nhiều doanh nghiệp (Matching Việt Nam, Genify CXM,
          Thái Dương Fulfillment) và là diễn giả workshop AI cho CLB CEO1989.
        </p>
        <h3>Chương trình tiêu biểu: Nhân bản trí tuệ CEO</h3>
        <p>
          Giúp CEO lấy lại thời gian cho việc chỉ CEO làm được: viết cách ra quyết định thành nguyên tắc và tạo nhân viên AI đầu tiên chạy thật. Dành cho CEO,
          founder, chủ doanh nghiệp, không cần biết lập trình. Mỗi bài có một bài tập ngắn làm ngay trên doanh nghiệp của học viên.
        </p>
        <div className="tr-cols">
          <div>
            <h4>Nội dung 6 bài</h4>
            <ol className="tr-les">{LESSONS.map(([b, s]) => <li key={b}><b>{b}</b><span>{s}</span></li>)}</ol>
          </div>
          <div>
            <h4>Kết quả đạt được</h4>
            <ul className="tr-out">{OUTCOMES.map(([b, s]) => <li key={b}><b>{b}</b><span>{s}</span></li>)}</ul>
          </div>
        </div>
      </div>
    </>
  );
}
