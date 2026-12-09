#!/usr/bin/env bash
# Nạp bộ tài nguyên mẫu (backend/data/tai-nguyen/*.json) + Báo cáo nhu cầu B2B tính từ cơ hội đã đăng vào Thư viện tài nguyên.
# Đủ 6 thể loại: Cẩm nang, Mẫu tài liệu, Video, Slide, Khoá học, Báo cáo. Chạy lại an toàn: khớp theo slug → cập nhật, không tạo trùng.
#
# Chạy trên VPS (sau khi bản có backend/data/tai-nguyen đã deploy):
#   bash deploy/nap-tai-nguyen.sh            # kiểm tra trước, hỏi rồi lưu ở trạng thái NHÁP (xem lại ở /admin/tai-nguyen rồi bấm Đăng)
#   bash deploy/nap-tai-nguyen.sh --dang     # lưu và ĐĂNG luôn (video chưa có link YouTube vẫn giữ nháp)
#   BY=ban@congty.vn bash deploy/nap-tai-nguyen.sh   # ghi tên quản trị là người tạo
#   YES=1 bash deploy/nap-tai-nguyen.sh      # không hỏi lại (chạy tự động)
set -euo pipefail
cd "$(dirname "$0")/.."

ARGS=(import-resources data/tai-nguyen --demand-report)
[ "${1:-}" = "--dang" ] && ARGS+=(--status published)
[ -n "${BY:-}" ] && ARGS+=(--by "$BY")

run() { docker compose exec -T api python -m app.cli "${ARGS[@]}" "$@"; }

echo "==> Kiểm tra dữ liệu (chưa lưu)"
run --dry-run

if [ "${YES:-}" != "1" ]; then
  read -r -p "Lưu vào cơ sở dữ liệu? [y/N] " ok
  [ "$ok" = "y" ] || [ "$ok" = "Y" ] || { echo "Đã huỷ, chưa lưu gì."; exit 0; }
fi

echo "==> Lưu"
run
echo
echo "Việc còn lại trên /admin/tai-nguyen:"
echo "  - Thêm ảnh bìa cho từng tài liệu"
echo "  - Video: quay theo kịch bản (_kich_ban trong backend/data/tai-nguyen/03-*.json), dán link YouTube rồi đăng"
echo "  - Slide: dựng 10 trang theo nội dung, xuất PDF, tải lên mục Tệp tải về rồi đăng"
echo "  - Báo cáo nhu cầu: chạy lại script mỗi tháng để ra số mới"
