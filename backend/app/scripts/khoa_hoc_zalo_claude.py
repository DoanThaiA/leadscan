"""Chuyển 12 lớp "Tạo trợ lý ảo cá nhân trên Zalo với Claude Pro" (sự kiện id 5–16) sang loại Khóa học.

Chạy 1 lần sau khi deploy (gọi lại không sao — chỉ ghi đè các mục khóa học bằng cùng nội dung):
    docker compose exec api python -m app.scripts.khoa_hoc_zalo_claude

Nội dung lấy từ tóm tắt / ghi chú đã có của các lớp; giảng viên, lịch, địa điểm, liên hệ, chính sách hoàn phí để trống
cho admin điền trong trang quản trị. Hạng vé 0đ "Vé test" chuyển thành hạng vé ẩn. Mục "notes" (điều kiện đầu vào) chuyển
sang mục "Đối tượng và điều kiện đầu vào".
"""

from app import models  # noqa: F401 (nạp đủ model trước khi truy vấn)
from app.db import new_session
from app.models_events import Event
from app.routes import admin_events
from app.routes.admin_mcp import _event_current
from app.schemas_events import EventIn

IDS = range(5, 17)
PREFIX = "Khóa tạo trợ lý ảo cá nhân trên Zalo với Claude Pro – "

COMMON = {
    "event_type": "course",
    "duration": "1 buổi 4 tiếng",
    "fee_includes": "- Máy chủ chạy trợ lý ảo trong 1 năm\n- Tài liệu khóa học\n- Hỗ trợ 1 tháng sau buổi học",
    "audience": "- Bất kỳ ai dùng Zalo cá nhân cho công việc\n- Dùng máy tính cơ bản, không cần biết lập trình",
    "curriculum": "- Tự dựng trợ lý ảo trên Zalo cá nhân với Claude Pro\n- Cho trợ lý nhắc việc\n- Tóm tắt các nhóm Zalo\n- Soạn nháp trả lời tin nhắn",
    "preparation": "- Laptop có cài trình duyệt Chrome\n- Đăng ký tài khoản Claude Pro trước buổi học",
    "benefits": "- Hỗ trợ 1 tháng sau buổi học\n- Tài liệu khóa học\n- Máy chủ chạy trợ lý ảo trong 1 năm",
    "notes": "",  # đã chuyển sang "Đối tượng và điều kiện đầu vào"; lịch khai giảng trang tự báo khi chưa có ngày
}


def main() -> None:
    with new_session() as db:
        for eid in IDS:
            e = db.get(Event, eid)
            if not e or not e.title.startswith(PREFIX):
                print(f"#{eid}: bỏ qua (không phải lớp Zalo × Claude Pro)")
                continue
            district = e.title.removeprefix(PREFIX).strip()
            cur = _event_current(e)
            tickets = [
                {**t, "hidden": bool(t.get("hidden")) or (int(t.get("price") or 0) == 0 and "test" in str(t.get("name", "")).lower())}
                for t in cur["ticket_types"]
            ]
            body = EventIn(**{**cur, **COMMON, "area": f"{district}, Hà Nội", "ticket_types": tickets})
            admin_events._apply(db, e, body, None)
            db.commit()
            hidden = [t["name"] for t in e.ticket_types if t.get("hidden")]
            print(f"#{eid} {district}: {e.event_type}, {e.status}" + (f", vé ẩn: {', '.join(hidden)}" if hidden else ""))


if __name__ == "__main__":
    main()
