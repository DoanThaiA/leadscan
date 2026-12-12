# LeadScan B2B

Nền tảng phiếu cơ hội B2B: doanh nghiệp đăng ký thành viên, AI tìm – làm giàu – chấm điểm cơ hội, khách mua phiếu bằng điểm thành viên.

Hệ thống **độc lập**: có cơ sở dữ liệu và trang quản trị riêng, không phụ thuộc hệ thống ngoài.

## Cấu trúc

```
backend/            FastAPI + SQLAlchemy + Alembic + Celery (Python 3.12, quản lý bằng uv)
  app/models.py       Company · Contact · Profile (chân dung cơ hội) · Activity · AdminUser · AdminSession
  app/routes/public.py   POST /api/registrations, GET /api/health
  app/routes/admin.py    /api/admin/* — đăng nhập, khách hàng, liên hệ, chân dung, ghi chú, nhân viên, thống kê
  app/routes/admin_commerce.py  /api/admin/* — cơ hội, đơn thanh toán, hoá đơn, enrich, ví & tài khoản thành viên
  app/routes/member.py   /api/member/* — cổng thành viên: đăng nhập, kho cơ hội, mua phiếu, ví, nạp tiền, hoá đơn
  app/routes/payments.py /api/payments/infocms/webhook — InfoCMS báo đã nhận tiền
  app/services/      payments.py (đơn & InfoCMS), einvoice.py (HĐĐT IAM Invoice), vietqr.py (mã QR NAPAS), wallet.py (sổ cái điểm), catalog.py (mua phiếu)
  app/auth.py         phiên đăng nhập (cookie HttpOnly, DB chỉ lưu sha256 token)
  app/worker.py       Celery: email báo đăng ký mới, dọn phiên hết hạn (beat mỗi giờ)
  app/cli.py          create-admin · diagnose · import-legacy
  migrations/         Alembic (PostgreSQL + pgvector trên VPS, SQLite khi dev)
  tests/              pytest
web/                Next.js 16
  app/page.tsx        landing page
  app/admin/          trang quản trị (/admin/...)
  app/thanh-vien/     cổng thành viên (/thanh-vien/...)
  app/su-kien/        trang sự kiện công khai (/su-kien/...)
  app/cong-su-kien/   2 cổng sự kiện c89.leadscan.net / epc.leadscan.net (web/proxy.ts chuyển vào đây)
deploy/nginx.conf   Nginx trên VPS: /api → FastAPI, còn lại → Next.js (HTTPS bằng certbot)
docker-compose.yml  db (pgvector) · redis · migrate · api · worker · beat · web
```

## Chức năng quản trị (`/admin`)

- **Đăng nhập nhân viên**: khoá 15 phút sau 10 lần sai/IP, phiên 7 ngày, đăng xuất mọi thiết bị khi bị khoá hoặc đổi mật khẩu.
- **Tổng quan**: tổng khách hàng, đăng ký hôm nay / 7 ngày, số thành viên, biểu đồ đăng ký 30 ngày, phân bổ theo trạng thái.
- **Khách hàng**: tìm theo tên, mã, MST, email, SĐT; lọc trạng thái (Mới đăng ký → Đã liên hệ → Thành viên / Tạm khoá / Từ chối) và người phụ trách; phân trang.
- **Chi tiết khách hàng**: sửa thông tin doanh nghiệp, chân dung cơ hội, nhiều người liên hệ; đổi trạng thái, giao người phụ trách; ghi chú chăm sóc; lịch sử thay đổi đầy đủ (ai, lúc nào).
- **Nhân viên** (chỉ quản trị viên): thêm tài khoản, gán vai trò, khoá/mở, đặt lại mật khẩu.
- **Vai trò & quyền** (`/admin/vai-tro`, chỉ quản trị viên): tạo vai trò và tick từng quyền, gán cho nhân viên; đổi quyền có hiệu lực ngay, không xoá được vai trò còn người giữ. *Quản trị viên* luôn có mọi quyền và là người duy nhất quản lý nhân viên, vai trò; nhân viên chưa gán vai trò thì không vào được gì. Danh mục quyền: `backend/app/permissions.py`; API mới phải gắn `Depends(require_perm("…"))` (`tests/test_roles.py` kiểm mọi route). Migration `c4f8a2d6e1b9` tạo sẵn vai trò "Nhân viên" với đúng quyền cũ và gán cho mọi nhân viên đang có.

### Kết nối AI quản trị (MCP) — hỏi đáp & sửa dữ liệu từ Claude

Code `backend/app/routes/admin_mcp.py`, bảng `admin_mcp_tokens` (migration `e7a2c9f4b1d6`). Máy chủ MCP **riêng cho quản trị viên**, tách hẳn khỏi MCP đối tác (`/api/mcp`, mục Đối tác bên dưới): đường dẫn khác (`/api/mcp-admin`), bảng khoá khác, tiền tố khoá khác (`lsa_…` vs `lsm_…`). Khoá đối tác không mở được máy chủ quản trị và ngược lại; máy chủ đối tác không có công cụ sửa / xoá nào.

**Kết nối**

1. Đăng nhập `leadscan.net/admin` bằng tài khoản **quản trị viên** → *Tài khoản của tôi* → thẻ *Kết nối AI quản trị (MCP)* → **Tạo URL kết nối**. URL dạng `https://leadscan.net/api/mcp-admin/lsa_…` chỉ hiện 1 lần — giữ như mật khẩu. Nhân viên và tài khoản cổng sự kiện không tạo được (API `/api/admin/mcp/token` dùng `require_admin`).
2. **Claude (web / máy tính)**: Settings → Connectors → *Add custom connector* → Name `LeadScan Quản trị`, Remote MCP server URL = URL vừa tạo → Add. Trong khung chat bật connector ở nút **+**.
3. **Claude Code**:
   ```bash
   claude mcp add --transport http leadscan-admin https://leadscan.net/api/mcp-admin/lsa_...
   # hoặc giữ khoá ngoài URL:
   claude mcp add --transport http leadscan-admin https://leadscan.net/api/mcp-admin --header "Authorization: Bearer lsa_..."
   ```
4. Dev: `http://localhost:8010/api/mcp-admin/<khoá>` (cấu hình "api" trong `.claude/launch.json`).

Tạo URL mới = thu hồi URL cũ; **Thu hồi** ngắt ngay. URL cũng hết hiệu lực khi tài khoản bị khoá, bị hạ xuống nhân viên hoặc chuyển thành tài khoản cổng. Giao thức giống MCP đối tác (Streamable HTTP không giữ phiên, mỗi POST 1 thông điệp JSON-RPC, GET → 405; chặn Origin lạ).

**Công cụ** (21) — mỗi công cụ gọi thẳng hàm xử lý của API quản trị (`admin_commerce`, `articles`, `admin_events`) nên cùng kiểm tra dữ liệu, sinh mã / slug, so khớp lại cơ hội, chặn xoá phiếu đã bán…, và kiểm đúng quyền như trên trang quản trị:

| Nhóm | list / search | get | create | update | delete |
|---|---|---|---|---|---|
| Cơ hội (`/co-hoi`) | `list_opportunities` | `get_opportunity` (id hoặc `CH-…`) | `create_opportunity` | `update_opportunity` | `delete_opportunity` |
| Bài viết (`/bai-viet`, Cẩm nang, Đào tạo…) | `list_articles`, `list_article_sections` | `get_article` (id hoặc slug) | `create_article` (`section` = slug / tên / id) | `update_article` | `delete_article` |
| Sự kiện (`/su-kien`, cổng `c89` / `epc`) | `list_events` (lọc `site`) | `get_event` (id hoặc slug) | `create_event` | `update_event` (đổi `site` = chuyển cổng) | `delete_event` |
| Đăng ký sự kiện | `list_event_registrations` | `get_event_registration` (id hoặc `SK…`) | — (khách tự gửi form) | `update_event_registration` (paid, ghi chú, check-in) | `delete_event_registration` |

Thêm `get_admin_meta`: trạng thái hợp lệ, nguồn / khu vực cơ hội, danh mục bài, các cổng sự kiện.

- **update** chỉ cần gửi trường muốn đổi, trường khác giữ nguyên (máy chủ ghép với bản đang lưu rồi gọi đúng API PUT).
- **create** mặc định ở trạng thái nháp; Claude được dặn tóm tắt và xin xác nhận trước mọi thao tác ghi.
- **delete** mặc định là **ẩn**, giữ dữ liệu: cơ hội → Đã đóng, bài viết → Bản nháp, sự kiện → Bản nháp, đăng ký → Đã huỷ. Xoá vĩnh viễn: `permanent=true` + `confirm` = đúng mã / slug, và cần quyền `*.delete`.
- Mỗi thao tác ghi được ghi log `leadscan.admin_mcp` (email quản trị viên, tên công cụ, mã bản ghi). Test: `backend/tests/test_admin_mcp.py`.

## Cổng thành viên (`/thanh-vien`)

- **Đăng ký** trên landing kèm mật khẩu → tạo luôn tài khoản và tự đăng nhập. Có quên / đặt lại mật khẩu qua email.
- **Phí thành viên** 89.000đ → cộng **89.000 điểm** (1 điểm = 1đ), hiệu lực 365 ngày; gia hạn cộng dồn.
- **Nạp thêm điểm** (gói 5/10/20/50 triệu hoặc tuỳ chọn) — chỉ khi đang là thành viên.
- **Thanh toán qua InfoCMS (VietQR)**: mỗi đơn có mã riêng làm nội dung chuyển khoản; trang thanh toán hiện QR + số tài khoản, tự cập nhật khi InfoCMS báo đã nhận tiền.
- **Xuất hoá đơn điện tử tự động (IAM Invoice)** — bật bằng `LEADSCAN_IAM_ENABLED=true` (xem `.env.example`): thanh toán xong (webhook, admin xác nhận tay, giả lập) hệ thống tự lấy tên/MST/địa chỉ doanh nghiệp đã đăng ký, gọi IAM tạo + ký số hoá đơn (chứng thư IntrustCA + PIN) và lưu số hoá đơn; khách thấy số HĐ ở trang đơn. Thiếu địa chỉ → khách điền form "Thông tin xuất hoá đơn" rồi tự xuất. Mã đơn `LSP…` là mã tra cứu bên IAM (`thirdPartyCode`) nên gọi lại không xuất trùng. IAM lỗi → thử lại 3 lần, vẫn lỗi thì email kế toán kèm lý do; admin bấm **Phát hành HĐĐT** ở trang Hoá đơn. Với method khác GET, client xoá cookie trước khi gọi IAM (yêu cầu của IAM). Code: `backend/app/services/einvoice.py`.
- **Xuất hoá đơn thủ công** (khi tắt IAM): khách nhập thông tin xuất hoá đơn → email gửi tới `LEADSCAN_INVOICE_EMAIL` (mặc định vylyy9999@gmail.com) để kế toán xuất; admin nhập số hoá đơn khi đã xuất.
- **Kho cơ hội**: lọc theo ngành, khu vực, nguồn, điểm; sắp xếp mới nhất / điểm / giá. Xem trước tóm tắt + điểm AI; tên bên có nhu cầu, chi tiết và đầu mối chỉ mở sau khi mua.
- **Mua phiếu**: trừ điểm, giới hạn số lượt bán (1 = độc quyền), không mua trùng; **phiếu đã mua** lưu lại đầy đủ; **yêu cầu enrich** thêm đầu mối.
- **Ví**: số dư, hạn thành viên, lịch sử điểm (sổ cái không sửa/xoá), đơn thanh toán & trạng thái hoá đơn. **Chân dung cơ hội** tự cập nhật.

Admin có thêm: **Cơ hội & phiếu** (nhập tay, định giá, mở bán), **Thanh toán** (xác nhận tay khi đã đối soát — dự phòng webhook), **Hoá đơn**, **Yêu cầu enrich**, và trong chi tiết khách hàng: **ví điểm, điều chỉnh điểm, tài khoản đăng nhập**.

## Đối tác LeadScan (`/doi-tac`) — Mốc 1–4: tài khoản, gửi & xác minh cơ hội, ví hoa hồng, rút tiền

Người ngoài thực địa giới thiệu cơ hội B2B, LeadScan xác minh, bán phiếu và chia doanh thu qua ví hoa hồng (brief "Tính năng Đối tác" v0.1).

- **Landing `/doi-tac`**: 9 khối theo brief (hero, nhóm đối tác, 3 bước, quyền lợi, ví dụ thu nhập, cơ hội được nhận, cam kết, form đăng ký 7 trường, hỏi đáp). Nhấn vàng để phân biệt cổng thành viên.
- **Tài khoản tách hẳn cổng thành viên**: bảng `partner_users`, cookie `ls_partner` chỉ gửi tới `/api/partner` (cookie thành viên `ls_member` chỉ tới `/api/member`). Cùng một email có thể vừa là thành viên vừa là đối tác. 1 SĐT chỉ 1 tài khoản đối tác.
- **Kích hoạt bằng mã OTP gửi qua email** (`/doi-tac/xac-thuc`, không dùng SMS): mã 6 số gửi tới email đăng nhập, hiệu lực `LEADSCAN_OTP_TTL_MINUTES` (15 phút), chờ 60 giây giữa 2 lần gửi, tối đa 5 mã/giờ, 5 lần nhập sai/mã; DB chỉ lưu hash; đổi email thì mã cũ vô hiệu. Chưa xác thực thì không vào được cổng. SĐT chỉ để liên hệ, không xác thực.
  - Email gửi qua Resend/SMTP như các email khác. Chưa cấu hình gửi mail (máy dev) thì mã chỉ ghi vào log máy chủ. Đối tác không nhận được mã → nhân viên liên hệ đối chiếu rồi bấm **Kích hoạt tay** ở `/admin/doi-tac/<id>`.
  - Đối tác đã xác thực SĐT trước đây giữ nguyên trạng thái kích hoạt (migration `b7e3f9a1c2d4`).
- **Cổng đối tác**: Tổng quan, Tài khoản (đổi mật khẩu), Chính sách & hướng dẫn; quên/đặt lại mật khẩu qua email. Gửi cơ hội, ví, rút tiền: Mốc 2–4.
- **Quản trị `/admin/doi-tac`**: lọc chờ xác thực / đã kích hoạt / tạm khoá, tìm theo tên, mã `DT-…`, email, SĐT, MST; chi tiết có nhật ký (ai, khi nào, vì sao). Nhân viên: kích hoạt tay (xác nhận email), ghi chú. Quản trị viên: khoá (bắt buộc lý do, đăng xuất mọi phiên) / mở khoá, đổi hạng.
- **Gửi cơ hội** (`/doi-tac/gui-co-hoi`, Mốc 2): form theo brief mục 8.3 (doanh nghiệp/MST có tra cứu, khu vực, ngành, loại cơ hội, nhu cầu, quy mô, thời điểm, nguồn, độ chắc chắn, link chứng minh, người liên hệ kèm xác nhận đồng ý, cam kết). Chặn danh sách SĐT/email (dữ liệu cá nhân), tối đa `LEADSCAN_PARTNER_SUBMIT_PER_DAY` cơ hội/ngày, không gửi lại cơ hội mình đã gửi.
  - **Kiểm tra trùng tự động** trong `LEADSCAN_PARTNER_DUP_DAYS` ngày: theo MST, hoặc tên doanh nghiệp (bỏ dấu, bỏ "Công ty TNHH…") + tỉnh; so với phiếu cơ hội và cơ hội đối tác khác. Chỉ là gợi ý cho người duyệt — đối tác không thấy mình trùng với ai.
  - **Điểm chất lượng tự động** (theo quy tắc: MST, độ chi tiết, quy mô, thời điểm, độ chắc chắn, nguồn, bằng chứng, người liên hệ; trừ điểm khi nghi trùng). Người duyệt chốt điểm cuối; Đạt cần ≥ `LEADSCAN_PARTNER_MIN_SCORE` (60). Chưa dùng LLM.
  - **Cơ hội của tôi** (`/doi-tac/co-hoi`): trạng thái Đã gửi → Đang xác minh → Đạt / Trùng / Không đạt (lý do chuẩn hoá) / Đóng góp bổ sung → Đã xuất bản; email báo đối tác khi có kết quả.
- **Xác minh** (`/admin/xac-minh-doi-tac`): hàng đợi theo hạn SLA (`LEADSCAN_PARTNER_SLA_WORKDAYS` ngày làm việc), nhận/giao việc, nghi trùng, điểm, quyết định kèm ghi chú gửi đối tác + ghi chú nội bộ. Đổi quyết định đã đưa ra: chỉ quản trị viên, và chỉ khi chưa có phiếu.
  - **Tạo phiếu nháp** từ cơ hội Đạt: điền sẵn tiêu đề, tóm tắt (không lộ tên bên mua), chi tiết, đầu mối (nếu đồng ý), gắn `source_partner_id` / `source_submission_id` (thành viên không thấy). Mở bán phiếu ở trang Cơ hội & phiếu → cơ hội đối tác tự chuyển "Đã xuất bản" (listener `before_flush` trong `models.py`).
- **Ví hoa hồng** (Mốc 3, `/doi-tac/vi`, code `services/partner_wallet.py`): sổ ghi khoản LeadScan phải trả (bảng `partner_credits`) — không nạp, không chuyển. Số tiền mỗi khoản không sửa; thu hồi = khoản âm mới; số dư = tổng theo trạng thái (Chờ duyệt / Khả dụng). Đang rút / Đã rút: Mốc 4.
  - **Ly cafe**: Đạt xác minh → Chờ duyệt (trong hạn mức ly cafe/tháng theo hạng, tính theo tháng giờ VN); phiếu mở bán → Khả dụng. Vượt hạn mức: không có ly cafe trả trước nhưng vẫn chia doanh thu. Đóng góp bổ sung: 1 ly cafe, Khả dụng ngay. Đổi quyết định → huỷ ly cafe.
  - **Hoa hồng** (gắn trong `catalog.buy` / `catalog.refund`, cùng transaction, khoá dòng cơ hội đối tác): PA2 `max(0; tỷ lệ × doanh thu thuần lũy kế − tổng đã ghi kể cả ly cafe)` hoặc PA1 cộng dồn; giữ N ngày rồi Khả dụng (job `leadscan.partner_release_due` mỗi giờ + khi mở ví). Doanh thu thuần = điểm thực trả − phần hoàn, **tách thuế GTGT** theo `LEADSCAN_IAM_VAT_RATE`. Chỉ tính trong N tháng từ ngày xuất bản; **không tính** khi tài khoản mua trùng SĐT / email / MST với đối tác. Mỗi khoản lưu căn cứ tính (`calc`). Lỗi tính không chặn giao dịch của thành viên — ghi log + nhật ký "LỖI tính thưởng" để điều chỉnh tay.
  - **Hoàn phiếu** → thu hồi phần đã ghi vượt (không thu hồi ly cafe bảo đảm). **Gian lận** (nút trên trang xác minh, quản trị viên): huỷ khoản Chờ duyệt, thu hồi khoản Khả dụng kể cả ly cafe, khoá tài khoản.
  - **Cấu hình thưởng** `/admin/doi-tac/cau-hinh` (quản trị viên, có lịch sử): giá trị ly cafe, PA2/PA1, tỷ lệ theo hạng / cơ hội lớn / trần thoả thuận, hạn mức ly cafe theo hạng, số ngày giữ, số tháng chia sẻ. Áp dụng cho khoản ghi sau khi đổi. Landing, điều khoản, cổng đối tác hiển thị theo cấu hình (`GET /api/partner/reward-config`; landing làm mới tối đa 5 phút).
  - Chi tiết đối tác (admin): ví, lịch sử khoản ghi kèm căn cứ tính, **điều chỉnh tay** và **thoả thuận riêng** (tỷ lệ / hạn mức ly cafe cho hạng Chiến lược) — chỉ quản trị viên.
- **Rút tiền** (Mốc 4, `/doi-tac/rut-tien`, `/doi-tac/ho-so-thanh-toan`, code `services/partner_payouts.py`):
  - **Bắt buộc đặt `LEADSCAN_PARTNER_SECRET_KEY`** (khoá Fernet) trước khi mở: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Số định danh và số tài khoản mã hoá bằng khoá này — **mất khoá = không đọc lại được số tài khoản đã lưu**, sao lưu khoá cùng bí mật khác. Chưa đặt khoá → cổng báo "Rút tiền chưa được mở".
  - Hồ sơ thanh toán (chỉ cần khi rút lần đầu): họ tên, số định danh 12 số, MST (cá nhân không bắt buộc), ngân hàng, số tài khoản, tên chủ tài khoản — **phải trùng tên hồ sơ** (so sau khi bỏ dấu). Không thu ảnh CCCD. Cùng tài khoản ngân hàng với đối tác khác → cờ gian lận trong nhật ký + cảnh báo ở trang duyệt.
  - Lệnh rút: từ `min_withdraw` Khả dụng, mỗi lúc 1 lệnh, tối đa `max_withdrawals_month` lệnh/tháng; đối tác huỷ được khi còn Chờ duyệt. Số dư: Khả dụng = đã ghi khả dụng − Đang rút − Đã rút. Lệnh lưu ảnh chụp tài khoản lúc đặt (đổi hồ sơ sau đó không làm sai lệnh đang chi).
  - **Thuế TNCN** (cá nhân): lệnh từ `tax_threshold` (5.000.000đ) khấu trừ `tax_rate` (10%) — rút 6tr → thực nhận 5,4tr. Tổ chức: không khấu trừ, cần **số hoá đơn** trước khi vào lô chi. Báo cáo thuế theo tháng + nhập số chứng từ khấu trừ ở trang quản trị. ⚠ Kế toán cần xác nhận cách xác định "lần chi trả" theo Nghị định 253/2026.
  - Quản trị `/admin/rut-tien-doi-tac` (quản trị viên): duyệt / từ chối (lý do, tiền trở lại Khả dụng) → **lập lô** theo ngày chi (`payout_days`, mặc định 5 và 20) → **tải file chi CSV** (UTF-8 BOM, có số tài khoản đầy đủ, ghi nhật ký; cột mẫu chung — dán sang mẫu chi hộ của ngân hàng) → chuyển khoản → **đánh dấu đã chi** (mã giao dịch ngân hàng). Đối tác nhận email ở mỗi bước. Chưa kết nối API ngân hàng để chi tự động.
- **Ảnh gắn vào cơ hội gửi**: đối tác tải tối đa `LEADSCAN_PARTNER_ATTACH_MAX` (6) ảnh jpg/png/webp lên R2 (thư mục `partner-submissions/`; xoá EXIF/GPS, tạo ảnh nhỏ), sửa được khi cơ hội còn "Đã gửi"; admin xem ở trang xác minh; tạo phiếu từ cơ hội → **chép ảnh sang phiếu** (phần mở khoá sau khi mua). Ảnh tải lên mà không gửi cơ hội: xoá sau 24 giờ. Chưa cấu hình R2 → form nhắc dán link ảnh.
- **Lọc trùng theo nhu cầu** (`services/partner_dedup.py`): cùng doanh nghiệp (MST / tên) chỉ là điều kiện để so — kết luận theo độ giống mô tả nhu cầu (0.6 × ngữ nghĩa embedding + 0.4 × từ khoá, cùng sản phẩm +10, khác sản phẩm tối đa 25; không tính "thời điểm cần"): ≥ 70% **trùng nhu cầu** (nghi trùng, −30 điểm, đối tác không gửi lại được), 45–70% **gần giống** (−10), dưới 45% **nhu cầu khác** (không trừ điểm). Cùng tỉnh + ngành nhưng khác tên doanh nghiệp mà mô tả giống ≥ 80% → cảnh báo người duyệt (không chặn). Vector mô tả lưu ở `partner_submissions.embedding` (1 lần gọi Cohere mỗi lần gửi / sửa mô tả); vector của phiếu không bị ghi đè. Khoảng cosine Cohere: `LEADSCAN_PARTNER_DUP_COS_LOW/HIGH` (mặc định 0.45 / 0.85 — chỉnh theo dữ liệu thật).
- **Kết nối AI (MCP)** (`/doi-tac/ket-noi-ai`, code `backend/app/routes/partner_mcp.py`): đối tác tạo URL kết nối `https://leadscan.net/api/mcp/lsm_…` rồi dán vào Claude (Connectors → Add custom connector) hoặc ChatGPT (Developer mode → Create, No authentication) để đăng & theo dõi cơ hội bằng lời. MCP Streamable HTTP không giữ phiên (mỗi POST 1 thông điệp JSON-RPC, trả JSON; GET → 405). 5 công cụ: `get_submission_guide`, `submit_opportunity` (dùng đúng `partner_submissions.normalize/create` như form: cùng kiểm tra, giới hạn/ngày, lọc trùng, chấm điểm; nhật ký ghi "qua kết nối AI"), `list_my_opportunities`, `get_opportunity`, `list_open_needs` (nhu cầu thành viên đang tìm, ẩn danh). Khoá nằm trong URL vì Claude.ai / ChatGPT không cho thêm header; ứng dụng nhận header dùng `/api/mcp` + `Authorization: Bearer lsm_…`. DB chỉ lưu sha256 (bảng `partner_mcp_tokens`), URL hiện 1 lần khi tạo, mỗi đối tác 1 URL còn hiệu lực (tạo mới = thu hồi cũ). URL không mở ví / hồ sơ thanh toán / rút tiền. Đối tác bị khoá → URL hết tác dụng.
- **Nhu cầu đang tìm** (`/doi-tac/nhu-cau`, API `GET /api/partner/needs`, code `services/open_needs.py`): phiếu tìm cơ hội "Tìm kiếm liên tục" của thành viên còn hạn, gửi trong 180 ngày, hiện **ẩn danh** cho đối tác (mã `NC-…` = số phiếu; không tên / mã / MST / người gửi; mô tả được che email, SĐT, link, MST và tên doanh nghiệp của chính thành viên). Lọc từ khoá / ngành / khu vực / "chưa có cơ hội phù hợp" (0 phiếu đang bán đã khớp). Nút "Gửi cơ hội phù hợp" mở form gửi cơ hội điền sẵn ngành (`?nhu_cau=NC-…&nganh=…`). Form phiếu tìm cơ hội của thành viên có dòng báo mô tả được hiển thị ẩn danh cho đối tác.
- **Bài viết theo danh mục** (admin `/admin/bai-viet`, danh mục ở `/admin/bai-viet/danh-muc`): bảng `article_sections` (Cẩm nang, Tuyển dụng, Tin tức… biên tập viên tự thêm / ẩn / xoá khi trống; slug cố định sau khi tạo). Mỗi bài thuộc 1 danh mục (`articles.section_id`), trong danh mục có thể gắn *chủ đề* (`category`, chữ tự do). Danh mục `cam-nang` giữ trang `/cam-nang`; danh mục khác ở `/bai-viet/<danh-mục>/<slug>` (code `web/app/bai-viet/`). API: `GET /api/articles?section=<slug>`, `GET /api/articles/sections`, `/api/admin/article-sections`. Ẩn danh mục = ẩn mọi bài trong đó.
- **Cẩm nang (blog SEO)** `/cam-nang` (code `backend/app/routes/articles.py`, `web/app/cam-nang/`): bảng `articles`, nội dung định dạng nhẹ kiểu Markdown (## mục, - danh sách, > lưu ý, **đậm**, [chữ](link), ![ảnh](url)); bài hiện khi `published` và `published_at` ≤ hiện tại (ngày tương lai = hẹn giờ). Ảnh bìa tải lên R2 thư mục `article-covers/`. Bài có thể gắn `area` (slug khu vực trong `web/lib/areas.ts`) → trang `/cam-nang/khu-vuc/<slug>`; API `GET /api/articles?areas=bac-ninh,mien-bac`. Nhập / cập nhật bài từ JSON: `python -m app.cli import-articles <file|thư mục>` (khớp theo slug, mặc định nháp).
- **Điều khoản `/doi-tac/dieu-khoan`**: bản dự thảo, chờ luật sư duyệt. Đổi nội dung → tăng `LEADSCAN_PARTNER_TERMS_VERSION` (lưu phiên bản đối tác đã đồng ý).
- Code: `backend/app/routes/partner.py`, `partner_auth.py`, `services/otp.py`, `routes/admin_partners.py`; `web/app/doi-tac/`, `web/components/partner/`.

## Cơ hội công khai (`/co-hoi`)

- **Ai cũng xem được** danh sách `/co-hoi` (lọc ngành, khu vực, tìm theo mặt hàng / mã) và chi tiết `/co-hoi/<mã CH-…>` — đúng phần thành viên thấy khi **chưa mua**: không có tên bên có nhu cầu, chi tiết, đầu mối, link nguồn, tệp (chỉ đếm số lượng), không có đối tác nguồn. Phiếu nháp không hiện. Có thẻ chia sẻ (Zalo / Facebook) và nút "Chia sẻ cơ hội này". API: `GET /api/public/opportunities[/<mã>]`.
- **Giá "từ"** = giá khi điểm phù hợp chưa vượt ngưỡng tăng giá; giá thật của mỗi thành viên tính theo điểm phù hợp riêng.
- **Mua**: chưa đăng nhập → hộp "Đăng ký thành viên" / "Đăng nhập", xong quay lại đúng cơ hội (`?mua=1` tự tiếp tục). Đã đăng nhập → `POST /api/member/opportunities/<id>/open-shared` **quét cơ hội với các phiếu tìm cơ hội của doanh nghiệp** (`matching.score_shared`: cùng vòng loại + chấm điểm như so khớp thường) để ra điểm phù hợp & giá riêng — không lấy giá "từ" của trang công khai. Khớp phiếu tìm → ghi như so khớp thường; không khớp → vẫn thêm vào "Tất cả cơ hội" + Kho của tôi (`user_opportunities.via_share`, so khớp lại không xoá) với điểm cao nhất chấm được; chưa có phiếu tìm nào → điểm 0 (giá cơ bản). Mỗi lần bấm mua từ link và mỗi khi doanh nghiệp gửi phiếu tìm mới (`rescore_shared`), cơ hội chưa mua được chấm lại. Rồi mở trong cổng thành viên để mua như thường.
- Trang quản trị phiếu có nút **Trang công khai / Sao chép link** khi phiếu đang bán. Menu trang chủ có mục "Cơ hội".

## Quét PROFIT500 (vào phân hệ làm giàu theo MST)

"Kho doanh nghiệp" (`/admin/kho-doanh-nghiep`) **đã gộp** vào phân hệ làm giàu theo MST — đây là nơi duy nhất chứa doanh nghiệp; link cũ chuyển hướng về `/admin/lam-giau`. Crawler PROFIT500 ghi thẳng vào phân hệ, mỗi lượt quét là một lô (bắt buộc khai mục đích sử dụng):

```bash
docker compose exec api python -m app.cli crawl-profit500 --chart 12 --year 2026 --purposes ban_hang_b2b
```

- `--chart`: 12 = Top 500 lợi nhuận tốt nhất, 13 = Top 500 tư nhân, 17 = Top 50 xuất sắc. `--limit 20` để thử.
- Nguồn `profit500` (tin cậy 0,7 — trên nhập lô 0,5, dưới ĐKKD 0,95). Ghi: tên, tên tiếng Anh, địa chỉ / tỉnh, điện thoại, fax, email, website, ngành (→ nhóm ngành), năm thành lập, giới thiệu, mã CK + niêm yết, **xếp hạng** (tín hiệu "Xếp hạng"). **Không** lưu tên CEO (dữ liệu cá nhân) và logo. Doanh nghiệp không có MST bị bỏ qua (MST là khoá).
- Mặc định bỏ qua doanh nghiệp đã có bằng chứng PROFIT500 (không tải lại trang hồ sơ); `--update` tải lại — nội dung không đổi thì không sinh bằng chứng mới.
- Đi chậm 1 giây/request (`--delay`), 500 doanh nghiệp mất khoảng 10 phút. Mỗi bằng chứng trỏ về trang hồ sơ và ghi "Nguồn: Vietnam Report".

Bảng `knowledge_companies` của kho cũ đã chuyển sang phân hệ (501 doanh nghiệp, lô #4 và #5) rồi **xoá** ở migration `c4e1f7a9b3d2` — tên CEO, logo, trạng thái AI, ghi chú nội bộ của kho cũ không còn.

## Làm giàu dữ liệu theo MST (`/admin/lam-giau`) — Giai đoạn 1: nền dữ liệu

Theo tài liệu "Yêu cầu nghiệp vụ — Hệ thống làm giàu dữ liệu doanh nghiệp theo mã số thuế". MST là khoá của toàn hệ thống.

- **Hai kho tách biệt** (`backend/app/models_enrich.py`): PostgreSQL có 3 schema `kho_a` (doanh nghiệp), `kho_b` (dữ liệu cá nhân), `thu_thap` (lô, nguồn, bản gốc, hàng đợi). SQLite khi dev/test bỏ tên schema (`schema_translate_map` trong `app/db.py`).
- **Không ghi đè giá trị**: mỗi lần một nguồn nói một điều là một dòng bằng chứng (`enrich_company_evidence`). Cột trên hồ sơ chỉ là giá trị hiển thị do `app/enrich/merge.py` chọn (biên tập viên > độ tin cậy nguồn > mới hơn); đổi giá trị thì ghi `enrich_company_changes`. **Trường không có bằng chứng thì không hiển thị.**
- **Nhập lô MST** (`/admin/lam-giau/nhap-lo`): CSV hoặc .xlsx ≤ 10 MB, cột "MST" bắt buộc, "Tên doanh nghiệp" tuỳ chọn. Bấm *Kiểm tra file* để xem số dòng hợp lệ / trùng / sai định dạng trước khi nhập. MST 9 hoặc 12 số (Excel làm rơi số 0) được bù số 0 và báo riêng. Mỗi lô bắt buộc khai nguồn danh sách và **mục đích sử dụng được phép**; hồ sơ truy ngược được về lô + dòng trong file. 20.000 MST nhập mất khoảng 5 giây.
  - **Cột phụ nhận theo tiêu đề** (`EXTRA_HEADERS` trong `app/enrich/importer.py`, chỉ đọc sheet đầu): địa chỉ (tự tách tỉnh), tỉnh/thành, điện thoại, email, website, ngành nghề ĐKKD ("ngành nghề kinh doanh…"), **nhóm ngành** ("Ngành nghề" / "Nhóm ngành" trơn — phân loại của danh sách, không phải ngành ĐKKD), **nhóm sản phẩm**, **mã HS**, tình trạng, ngày thành lập, vốn. Mỗi giá trị là bằng chứng của nguồn *nhập lô* (tin cậy 0,5) → dữ liệu ĐKKD / nguồn chính thức nhập sau được ưu tiên hiển thị. Điện thoại / email chung vào bảng liên hệ doanh nghiệp (hiện ở hồ sơ, xuất được); số Excel đã đổi sang dạng khoa học (`8.4E+11`) hoặc thiếu mã vùng bị bỏ và liệt kê trong biên bản. Cột nhạy cảm (CCCD…) bị bỏ qua; cột không nhận ra chỉ nằm trong trích đoạn. Nhóm ngành / nhóm sản phẩm / mã HS lọc được ở Bộ lọc nâng cao và có trong cột xuất. Migration `a7b3c9d1e5f2`.
  - Nhận thêm tiêu đề: tên tiếng Anh, fax, năm thành lập, giới thiệu. Migration `b2c8d4e6f0a1`.
- **Hồ sơ doanh nghiệp** (`/admin/lam-giau/<MST>`): Thông tin pháp lý (mỗi trường kèm nguồn, đường dẫn, thời điểm, số bằng chứng, cờ xung đột) · Người liên quan · Tín hiệu · Lịch sử thay đổi · Nguồn gốc.
- **Quyền**: nhân viên theo các quyền nhóm "Làm giàu theo MST" trong vai trò được gán. Quản trị viên mặc định *Quản trị hệ thống*, giảm được ở cột "Làm giàu theo MST" trang Nhân viên theo các mức (nhân viên có vai trò làm giàu cũ đã được chuyển sang vai trò có đúng quyền tương ứng):

  | Vai trò | Kho A | Tên, chức danh, liên hệ công việc | MST cá nhân, năm sinh | Tra cứu thẳng kho B | Nhập lô |
  |---|---|---|---|---|---|
  | Quản trị hệ thống, Biên tập dữ liệu | ✓ | ✓ | ✓ | ✓ | ✓ |
  | Thẩm định / pháp chế | ✓ | ✓ | ✓ | ✓ | — |
  | Nhân viên kinh doanh | ✓ | ✓ (trong hồ sơ DN) | — | — | — |
  | Phân tích thị trường | ✓ | — | — | — | — |

- **Kho B chỉ đọc qua `app/enrich/khob.py`**: kiểm quyền, lọc trường theo vai trò, ẩn người / email / SĐT trong danh sách từ chối, và ghi `enrich_access_logs`. Nhật ký này **chỉ ghi thêm** — trigger trong CSDL chặn UPDATE/DELETE, nên tài khoản đã từng xem kho B chỉ khoá được, không xoá được.
- Kho B không có cột nào cho CCCD, hộ khẩu, tài khoản ngân hàng, sức khoẻ, quan hệ gia đình (`tests/test_enrich.py` kiểm tra).
- **Nginx**: endpoint nhập lô cần body lớn hơn mức 64 KB của `/api/` — xem block `location ~ ^/api/admin/enrich/batches` trong `deploy/nginx.conf`. Trên VPS đã chạy certbot, **chép riêng block này** vào `/etc/nginx/sites-available/leadscan.conf` (đặt trước `location /api/`) rồi `sudo nginx -t && sudo systemctl reload nginx` — đừng chép đè cả file vì sẽ mất phần HTTPS certbot đã thêm.

### Giai đoạn 2: nguồn chính thức và thu thập

- **Connector** (`backend/app/enrich/connectors/`): mỗi nguồn là một lớp độc lập — thêm nguồn = thêm lớp + đăng ký trong `registry.py`. Ba kiểu: *tự động* (http), *tra cứu thủ công* (nguồn có captcha — không bao giờ tự vượt), *nhập file*. Nguồn hiện có: dữ liệu mua ĐKKD (tin cậy 0,95), tra cứu Cổng ĐKKD và tra cứu người nộp thuế (thủ công), danh sách nợ thuế, kết quả đấu thầu (file). Cơ sở pháp lý từng nguồn là bản nháp — **pháp chế cần duyệt**; nguồn chưa khai cơ sở pháp lý không bật được.
- **Nhập nguồn chính thức** (`/admin/lam-giau/nhap-nguon`): file CSV/.xlsx, tự nhận cột theo tiêu đề (dòng tiêu đề có thể nằm dưới tên bảng). Chỉ ghi cho MST đã có trong hệ thống; cột CCCD / ngày sinh / địa chỉ cá nhân… bị bỏ qua và liệt kê trong biên bản. Dữ liệu ĐKKD sinh người đại diện pháp luật vào kho B (chỉ họ tên + chức danh).
- **Chuẩn hoá** (`normalize.py`, `titles.py`): tỉnh/thành theo 34 đơn vị sau 1/7/2025 (địa chỉ ghi tên tỉnh cũ vẫn tách đúng), loại hình doanh nghiệp, tình trạng hoạt động, điện thoại +84, tiền, ngày, website/tên miền, chức danh → danh mục cố định + cờ người ra quyết định.
- **Điểm tin cậy từng trường**: độ tin cậy nguồn được chọn + 0,05 mỗi nguồn khác đồng thuận (so không phân biệt hoa thường/dấu), × 0,7 khi quá hạn tái thu thập (hiện nhãn "Dữ liệu cũ").
- **Khử trùng**: cùng nội dung (mã băm trang / nội dung dòng file) chỉ sinh một bằng chứng; nhập lại cùng file không tạo gì mới.
- **Vòng thu thập** (`/admin/lam-giau/vong`, `app/enrich/runner.py`): mỗi MST × nguồn là một `CrawlJob` lưu trong CSDL → dừng/chạy lại không mất tiến độ, MST đang có việc mở không bị tạo trùng, việc bị bỏ dở > 30 phút tự trả về hàng đợi. Celery beat giao việc mỗi phút (`leadscan.enrich_dispatch`). Lỗi tạm thời thử lại lùi dần; quá số lần thì "Lỗi".
- **Giới hạn tốc độ**: mỗi request đặt lượt trên `enrich_domain_slots` (khoá dòng) → mọi worker cách nhau ≥ 2 giây/tên miền (cấu hình không cho thấp hơn); tôn trọng robots.txt; mỗi request ghi `enrich_fetch_logs` — trang Nguồn hiện khoảng cách nhỏ nhất theo tên miền làm bằng chứng.
- **Tự tạm dừng nguồn hỏng**: > 20% request lỗi trong 1 giờ (từ 10 request) → tắt nguồn, ghi lý do, email `LEADSCAN_NOTIFY_EMAIL`.
- **Dừng khẩn cấp / khung giờ chạy** ở trang Nguồn & cấu hình (quản trị hệ thống).
- **Bản gốc**: lưu gzip theo mã băm trên R2 (nếu đã cấu hình) hoặc `LEADSCAN_ENRICH_RAW_DIR` (mặc định `backend/data/enrich-raw`). Nút bóc tách lại (API `POST /api/admin/enrich/sources/{code}/reparse`) chạy lại bộ bóc tách trên bản gốc, không tải lại.
- **Hàng đợi thủ công** (`/admin/lam-giau/thu-cong`): mỗi lần một MST + nút mở trang tra cứu + form; giữ việc 15 phút cho người đang mở; "Bỏ qua" đẩy sang 24 giờ sau.
- Quyền mới: *Quản trị hệ thống* cấu hình nguồn, dừng khẩn cấp, tạo vòng; *Biên tập* nhập file nguồn và làm hàng đợi thủ công; *Thẩm định* xem vòng thu thập.
- Nginx: block nhập file lớn nay là `location ~ ^/api/admin/enrich/(batches|imports)(/preview)?$` — trên VPS sửa lại block đã chép ở giai đoạn 1.

### Giai đoạn 3: doanh nghiệp niêm yết (`/admin/lam-giau/niem-yet`)

- **Gắn mã CK**: nhập "Danh sách niêm yết (HOSE, HNX, UPCoM)" ở trang Nhập nguồn chính thức (cột Mã CK + Mã số thuế) → MST trong hệ thống được gắn `ma_ck`, `niem_yet`.
- **Nạp tài liệu công bố thông tin** (báo cáo tình hình quản trị, báo cáo thường niên, nghị quyết): tải file lên (.pdf / .html / .txt) hoặc khai danh sách đường dẫn (mỗi dòng: mã CK hoặc MST, URL, kỳ). Hệ thống **không tự dò cả trang công bố** — chỉ tải đúng đường dẫn được khai, qua cùng giới hạn tốc độ / robots.txt / nhật ký với connector tự động (Celery `leadscan.enrich_fetch_document`, giao việc trong `leadscan.enrich_dispatch`).
- **Bóc tách ba tầng** (`app/enrich/governance.py`): (1) bảng theo mẫu Phụ lục V Thông tư 96/2020/TT-BTC; (2) dòng "Ông/Bà … – chức danh" trong từng mục; (3) mô hình ngôn ngữ (`app/enrich/llm.py`) — **tắt mặc định**. Nhận được cả PDF bị mất dấu khi trích chữ. Ngày sinh, trình độ không bao giờ được đọc; ngày bổ nhiệm / miễn nhiệm được ghi vào vai trò (miễn nhiệm → `den_ngay`).
- **Bảo vệ dữ liệu**: mục "Danh sách người có liên quan / người nội bộ", "Giao dịch cổ phiếu của người nội bộ" và mọi thứ sau đó bị **cắt trước khi bóc tách** (kể cả trước khi gửi mô hình); bảng có cột CCCD / địa chỉ / quan hệ bị bỏ qua. Tài liệu + kết quả bóc tách nằm trong kho B; xem chi tiết hoặc bản gốc cần quyền xem bằng chứng kho B và luôn ghi nhật ký.
- **Tự ghi hay chờ duyệt**: đủ HĐQT + Ban điều hành (≥ 3 người) bằng bảng/luật → ghi luôn. Còn lại (thiếu nhóm, PDF ảnh, kết quả mô hình) → hàng chờ duyệt: biên tập viên sửa / thêm / bỏ người rồi duyệt; phần sửa / thêm ghi là quyết định biên tập (vòng sau không đè).
- **Tín hiệu bổ nhiệm**: tài liệu mới có người ra quyết định mới (so với các tài liệu trước của cùng doanh nghiệp) → tín hiệu "Bổ nhiệm" ở kho A (chỉ ghi chức danh, không ghi tên).
- **Độ phủ**: trang Niêm yết hiện tỷ lệ DN niêm yết có đủ HĐQT + Ban điều hành (mục tiêu ≥ 90%), lọc DN còn thiếu.
- **Mô hình ngôn ngữ (tuỳ chọn)**: `LEADSCAN_ENRICH_LLM_ENABLED=true` + `COHERE_API_KEY` và/hoặc `DEEPSEEK_API_KEY`. Gọi qua cổng AI chung (`app/ai.py`): Cohere Command A+ (JSON theo schema) trước, lỗi / hết lượt Trial → DeepSeek `deepseek-flash`. Chỉ gửi văn bản đã cắt mục nhạy cảm, không gửi file gốc; kết quả lưu đệm theo mã băm nội dung (`kho_b.enrich_llm_cache`) và **luôn qua duyệt**. Gửi văn bản ra API nước ngoài là chuyển dữ liệu cá nhân xuyên biên giới — cần pháp chế đồng ý trước khi bật.
- Nginx: thêm `documents/upload` vào block upload lớn: `location ~ ^/api/admin/enrich/(batches|imports|documents/upload)(/preview)?$`.

### Giai đoạn 4: doanh nghiệp chưa niêm yết, người & quan hệ (`/admin/lam-giau/nguoi`)

- **Connector website** (`app/enrich/connectors/website.py`, mã `website`, tự động — **mặc định tắt**, quản trị bật ở trang Nguồn): chỉ tải website đã có trong hồ sơ (từ ĐKKD / tài liệu / nhập tay, không tìm qua Google), từ trang chủ đi tiếp tối đa `max_pages` (mặc định 5) trang **cùng website** có từ khoá giới thiệu / liên hệ / ban lãnh đạo; trang phụ bị robots.txt chặn thì bỏ qua. Bóc tách JSON-LD schema.org (tầng cấu trúc) rồi dòng "Ông/Bà … – chức danh", "Chức danh: Ông/Bà …", tên + chức danh ở dòng kế (tầng luật). Chỉ nhận người khi từ đầu là họ Việt Nam phổ biến; email chỉ nhận khi cùng tên miền doanh nghiệp, và chỉ gắn cho người khi nằm ngay cạnh tên **và** phần trước @ khớp tên — còn lại là liên hệ chung của doanh nghiệp.
- **Khớp người** (`app/enrich/people.py`, B06): MST cá nhân → cùng doanh nghiệp + cùng tên chuẩn hoá → hồ sơ mới. Cùng tên ở doanh nghiệp khác **không tự gộp**: tạo cặp "Nghi trùng" (điểm < 0,85) chờ biên tập viên chọn Gộp vào A / Gộp vào B / Hai người khác nhau. Chỉ tự gộp khi MST cá nhân chứng minh.
- **Gộp / tách có hoàn tác** (B07): gộp chuyển vai trò, liên hệ, bằng chứng sang hồ sơ giữ lại, hồ sơ kia ẩn (`merged_into_id`) chứ không xoá; tách chuyển các vai trò đã chọn sang hồ sơ mới cùng tên. Mọi thao tác ghi `kho_b.enrich_entity_ops` (ai, lúc nào, đã chuyển gì) và hoàn tác được; hai MST cá nhân khác nhau thì không gộp được.
- **Nhập MST cá nhân nội bộ**: file có MST cá nhân, Họ và tên, MST doanh nghiệp (tuỳ chọn Chức danh). Bắt buộc ghi nguồn và xác nhận **không mua từ bên thứ ba** (T03). MST cá nhân chỉ để khớp người, không bao giờ có trong bản xuất (T04).
- **Hồ sơ người** (C02) + **đồ thị quan hệ** (C03): vai trò hiện tại / trước đây ở các doanh nghiệp, đồ thị người ↔ doanh nghiệp ↔ người cùng doanh nghiệp, **xuất danh sách bên liên quan** (CSV, bắt buộc khai mục đích, không có MST cá nhân, email suy luận chỉ khi tick chọn). Nhân viên kinh doanh xem được hồ sơ + đồ thị (không MST cá nhân), không xuất được.
- **Suy luận email** (`app/enrich/emails.py`, B10/B11): học mẫu đặt tên (an.nguyen, annv, nguyenvanan…) từ email **thật** của người cùng tên miền; không có email thật → không suy luận. Tra **MX** của tên miền trước khi lưu (thư viện `dnspython`); không có MX / không tra được → không lưu. Chỉ cho người ra quyết định đang tại vị, bỏ người / email trong danh sách từ chối. Email suy luận luôn có cờ "Suy luận" + trạng thái `mx_ok` + bằng chứng ghi mẫu đã dùng. Chạy bằng nút "Suy luận email" (trang Người & quan hệ) hoặc API `POST /api/admin/enrich/emails/infer`.
- Quyền mới `people.manage` (Quản trị hệ thống, Biên tập): gộp / tách / hoàn tác, nhập MST cá nhân, suy luận email.
- Nginx: thêm `persons/import-mst` vào block upload lớn: `location ~ ^/api/admin/enrich/(batches|imports|documents/upload|persons/import-mst)(/preview)?$`.

### Giai đoạn 5: vận hành và tuân thủ

**Chạy tự động** (Celery beat — `app/enrich/scheduler.py`):

| Việc | Chu kỳ | Ghi chú |
|---|---|---|
| `enrich_dispatch` | 1 phút | giao việc thu thập + tải tài liệu |
| `enrich_recrawl` | mỗi ngày | A12: MST quá "Tái thu thập sau (ngày)" của từng nguồn tự động / thủ công đang bật → vòng mới (tối đa `daily_limit` MST/nguồn/ngày). Tra cứu ĐKKD mặc định **30 ngày** (mục tiêu phát hiện thay đổi trong 30 ngày), tra cứu NNT 30 ngày, nợ thuế / đấu thầu 7 ngày (nguồn file: trang Nguồn hiện nhắc nhập lại) |
| `enrich_alerts` | 10 phút | C06: thay đổi địa chỉ / tình trạng, tín hiệu nợ thuế / trúng thầu / bổ nhiệm, người ra quyết định thôi giữ chức → cảnh báo cho chủ danh sách theo dõi (chỉ thay đổi sau lúc bắt đầu theo dõi; nội dung không ghi tên người) |
| `enrich_digest` | mỗi giờ | email tổng hợp cảnh báo (danh sách bật email) |
| `enrich_raw_purge` | mỗi ngày | N07: xoá bản gốc quá `LEADSCAN_ENRICH_RAW_RETENTION_DAYS` (365); bằng chứng giữ lại |

- **Lọc nâng cao** (trang Hồ sơ doanh nghiệp → "Bộ lọc nâng cao", `app/enrich/search.py`): mọi trường, AND/OR (nhóm lồng qua API), biểu thức chính quy, trường dẫn xuất (có người ra quyết định, có tín hiệu trong N ngày, thuộc lô, được phép cho mục đích). 20.000 hồ sơ lọc dưới 2 giây (có test). **Lưu bộ lọc**, chia sẻ cho nhóm.
- **Xuất CSV** (`app/enrich/export.py`): bắt buộc khai mục đích; doanh nghiệp mà lô không cho phép mục đích đó bị **chặn** (cả bộ lọc bị chặn → từ chối xuất); cột kho B (người ra quyết định, email) chỉ cho Quản trị / Thẩm định — vai trò khác tự bị loại; **không bao giờ** có MST cá nhân; email suy luận chỉ khi tick; người / email / SĐT từ chối bị loại; dòng đầu file ghi mục đích + **hạn sử dụng** (`LEADSCAN_ENRICH_EXPORT_VALID_DAYS`, 90 ngày); mọi lần xuất (kể cả bị chặn) ghi `thu_thap.enrich_exports`. Phân tích thị trường chỉ xem / tải **Báo cáo thị trường** (số liệu tổng hợp).
- **Theo dõi & cảnh báo** (`/admin/lam-giau/canh-bao`): danh sách theo dõi (chọn loại cảnh báo, email tổng hợp, chia sẻ nhóm); thêm doanh nghiệp từ kết quả lọc ("Theo dõi kết quả").
- **Tuân thủ** (`/admin/lam-giau/tuan-thu`, Quản trị + Thẩm định / pháp chế): danh sách từ chối (C10); **yêu cầu của chủ thể dữ liệu** — tìm theo tên / email / MST cá nhân, "Dữ liệu đang lưu" (T06, tải JSON trả lời), **Ẩn vĩnh viễn** hoặc **Xoá** (T05: xoá vai trò, liên hệ, bằng chứng; email / SĐT vào danh sách từ chối; tên + doanh nghiệp và MST cá nhân lưu dạng **khoá băm** để không thu thập lại); rà soát hồ sơ không dùng 24 tháng (T07, `LEADSCAN_ENRICH_RETENTION_MONTHS`); nhật ký xuất (C09); nhật ký truy cập kho B (N06); **báo cáo đánh giá tác động** (T10, tải JSON).
- **Mã hoá** (N05, `app/enrich/crypto.py`): MST cá nhân lưu bằng **AES-SIV** (tất định — vẫn tìm bằng `==`, vẫn duy nhất); bản gốc trang / file nguồn nén rồi mã hoá **Fernet** trước khi ghi R2 / đĩa. Khoá: `LEADSCAN_ENRICH_DATA_KEY` — tạo bằng `docker compose exec api python -m app.cli gen-data-key`, đặt vào `.env` **trước khi có dữ liệu thật** và cất bản sao ở nơi khác (mất khoá = mất MST cá nhân và bản gốc). Thiếu khoá thì dùng khoá phát triển cố định (có cảnh báo trong log).
- **Sao lưu mã hoá** (N08): `deploy/backup.sh` (pg_dump → gzip → `openssl` AES-256 với `BACKUP_PASSPHRASE`, giữ `BACKUP_KEEP_DAYS` ngày, kèm volume bản gốc), cron 2:30 hằng ngày — cách cài ở đầu file. `deploy/restore-test.sh` phục hồi bản mới nhất vào CSDL tạm, đếm bảng chính, ghi `~/leadscan-restore-test.log` — chạy ít nhất mỗi quý. Hai script chưa chạy thử trên VPS thật.
- Quyền mới: `a.export` (Quản trị, Biên tập, Kinh doanh, Thẩm định), `b.export` (Quản trị, Thẩm định), `compliance.read` / `compliance.manage` (Quản trị, Thẩm định).

Chưa làm: tự dò đường dẫn tài liệu trên trang công bố HOSE / HNX / UBCKNN và connector tự động cho Cổng ĐKKD / nợ thuế / đấu thầu (cần khảo sát trang + pháp chế duyệt); xác minh email sâu hơn MX; tách quyền ở mức **tài khoản CSDL** cho kho B (hiện tách bằng schema + kiểm quyền ở ứng dụng); API nội bộ đọc theo MST (C12 — giai đoạn sau theo tài liệu); tích hợp CRM.

## Tuyển dụng (`/tuyen-dung`)

- **Trang công khai** `/tuyen-dung`: danh sách vị trí đang mở (lọc theo phòng ban), "Vì sao chọn LeadScan", quy trình 4 bước. `/tuyen-dung/<slug>`: mô tả đánh số 01–05 (mục tiêu, mô tả, yêu cầu, quyền lợi, cách ứng tuyển), cột "Thông tin chung", form ứng tuyển, JSON-LD `JobPosting` cho Google Jobs.
- **Form ứng tuyển**: họ tên, SĐT, email, link CV **hoặc** file CV (PDF/DOC/DOCX ≤ 5 MB), portfolio, giới thiệu ngắn. Chống spam: honeypot, thời gian điền tối thiểu, tối đa 5 hồ sơ/IP/giờ.
- **File CV lưu trên Cloudflare R2**, thư mục `CV/<năm-tháng>/<uuid>/<tên file>` (cùng bucket riêng tư `LEADSCAN_R2_*` với tệp phiếu cơ hội); DB chỉ giữ key. File đi qua backend để kiểm tra đúng PDF/DOC/DOCX rồi mới đẩy lên R2. Admin tải CV bằng link ký sẵn ngắn hạn; xoá hồ sơ thì xoá luôn file trên R2. Chưa cấu hình R2 → form chỉ nhận link CV.
- **Email**: mỗi hồ sơ gửi về `LEADSCAN_RECRUIT_EMAIL` (hoặc email riêng đặt trong từng bài; trống thì dùng `LEADSCAN_NOTIFY_EMAIL`), **đính kèm file CV** (lấy từ R2), Reply-To là email ứng viên → bấm Trả lời là liên hệ được ngay. Ứng viên nhận email xác nhận đã nhận hồ sơ.
- **Quản trị** `/admin/tuyen-dung`: đăng / sửa bài (Bản nháp → Đang tuyển → Đã đóng; tự ẩn khi quá hạn nộp), xem trước nội dung. `/admin/tuyen-dung/ho-so`: danh sách hồ sơ, tải CV, đổi trạng thái (Mới nhận → Đang xem xét → Hẹn phỏng vấn → Đã tuyển / Chưa phù hợp), ghi chú, gửi lại email khi lần gửi trước lỗi.
- Nội dung bài viết bằng định dạng nhẹ: `## ` tiêu đề nhóm, `- ` gạch đầu dòng, `1. ` danh sách số, `**đậm**`.
- Nginx: endpoint `/api/jobs/<slug>/apply` được nới `client_max_body_size 8m` (file CV gửi kèm) — cập nhật `deploy/nginx.conf` lên VPS.

## Đào tạo AI doanh nghiệp (`/dao-tao-ai-doanh-nghiep`)

- **Trang công khai**: chuyên gia đào tạo (bấm "Xem thêm hồ sơ" ra chương trình Nhân bản trí tuệ CEO), **thư viện chương trình**, 4 phương án đào tạo kèm giá, form đăng ký nhu cầu. Link từ `/gioi-thieu` (mảng 01) và footer.
- **Thư viện chương trình = bài viết danh mục "Đào tạo"** (`/bai-viet/dao-tao`, slug `dao-tao`). Mỗi bài đang hiện = 1 chương trình: tiêu đề, mô tả ngắn, chủ đề; **Đơn vị được đào tạo** (`org_name`) hiện trên dải chọn; **Ngày đào tạo** (`event_date`) sau hôm nay → nhãn "Sắp triển khai" và lên đầu. Ảnh = ảnh bìa + các ảnh `![chú thích](…)` trong nội dung (tối đa 12). Hai ô Đơn vị / Ngày đào tạo chỉ hiện trong trình soạn khi chọn danh mục Đào tạo.
- **12 bài sẵn có** (từ bản thiết kế, ảnh trong `web/public/dao-tao/`): `uv run python -m app.cli import-articles data/articles/dao-tao` — khớp theo slug, chạy lại = cập nhật; file ghi `"section": "dao-tao"` (lệnh tự tạo danh mục nếu chưa có) và `"status": "published"`.
- **Form đăng ký**: doanh nghiệp, người liên hệ, SĐT **hoặc** email, phòng ban, vấn đề, cần tư vấn, phương án quan tâm (bấm "Chọn phương án này" hoặc link `?phuong-an=ai-agent`), đồng ý liên hệ; lưu nguồn + UTM. Chống spam như form tuyển dụng (honeypot, thời gian điền tối thiểu, tối đa 5 lượt/IP/giờ — `LEADSCAN_TRAINING_RATE_LIMIT_PER_HOUR`).
- **Email**: mỗi đăng ký gửi về `LEADSCAN_TRAINING_EMAIL` (trống = `LEADSCAN_NOTIFY_EMAIL`), Reply-To = email khách; khách để lại email thì nhận thư xác nhận kèm quy trình tiếp theo.
- **Quản trị** `/admin/dao-tao`: danh sách đăng ký, đổi trạng thái (Mới nhận → Đã liên hệ → Đã gửi phương án → Đã chốt lịch / Không tiếp tục), ghi chú, gửi lại email. Quyền `training.view / edit / delete` (vai trò "Nhân viên" có sẵn được cấp xem + xử lý). Phương án & giá sửa ở `backend/app/models_training.py` (`TRAINING_PLANS`).

## Sự kiện (`/su-kien`)

- **Trang công khai** `/su-kien`: danh sách sự kiện đang mở đăng ký (sắp diễn ra trước) và 4 bước đăng ký. `/su-kien/<slug>`: poster, nội dung đánh số 01–05 (tổng quan, chương trình chi tiết, khung nội dung chia sẻ, kết nối giao thương, chuẩn bị & lưu ý), cột "Thông tin chung", form đăng ký, JSON-LD `BusinessEvent`.
- **Hạng vé** (admin → sự kiện → "Hạng vé & phí tham dự"): tự tạo tối đa 20 hạng, mỗi hạng gồm tên, giá (0 = miễn phí), mô tả ngắn; thêm / xoá / đổi thứ tự. Khách tích được **nhiều hạng** trên form và chọn **số lượng** từng hạng (tối đa 50 vé mỗi lần đăng ký, không vượt số vé còn lại); phí cả đơn tính theo giá trên máy chủ, 1 mã đăng ký / 1 mã QR chuyển khoản / 1 mã check-in cho cả đơn. Đơn lưu lại tên hạng, giá và số lượng lúc đăng ký nên sửa hay xoá hạng vé không đổi đăng ký đã nhận. Tổng số vé tính chung cho mọi hạng và đếm theo số vé, không theo số đơn.
- **Đăng ký 3 bước** (component `web/components/events/RegisterFlow.tsx`):
  1. **Điền thông tin** — họ tên, SĐT, email, doanh nghiệp / chức vụ (tuỳ chọn), chọn vé + số lượng (→ quyết định tổng phí), **nhu cầu xúc tiến hợp tác** (bắt buộc, dùng để ghép cặp) và nút đính kèm **profile doanh nghiệp dạng PDF** (≤ `LEADSCAN_EVENT_PROFILE_MAX_MB`, mặc định 20 MB). Chống spam: honeypot, thời gian điền tối thiểu, tối đa `LEADSCAN_EVENT_RATE_LIMIT_PER_HOUR` lượt/IP/giờ.
  2. **Chuyển khoản** — hệ thống cấp **mã đăng ký** dạng `SK……` (dùng luôn làm nội dung chuyển khoản) và vẽ **mã VietQR** đã gồm số tiền + nội dung, kèm thông tin tài khoản để chép tay. Mã lưu trong `localStorage` và nhận qua `?ma=<mã>` nên khách quay lại trang là tiếp tục được.
  3. **Tải ảnh biên lai** — ảnh JPG/PNG/WEBP (≤ `LEADSCAN_EVENT_PROOF_MAX_MB`, mặc định 20 MB) lên R2, backend thu nhỏ bản sao nếu quá 1 MB rồi gọi **OCR.space** đọc chữ rồi so khớp mã đăng ký + số tiền.
- **Đối soát bằng OCR** (`backend/app/services/ocr.py`, khoá `OCR_SPACE_API_KEY`): khớp cả mã đăng ký lẫn số tiền → tự chuyển **Đã thanh toán**; thiếu một trong hai, ảnh không đọc được chữ, OCR lỗi hoặc chưa đặt khoá → **Chờ đối soát** để ban tổ chức tự xác nhận. Chữ đọc được lưu lại (cắt 4.000 ký tự) để admin xem; có nút **Đọc lại ảnh**. So khớp bỏ dấu cách và ký tự lạ; mã đăng ký không dùng chữ/số dễ đọc nhầm (`0/O`, `1/I`, `5/S`, `8/B`).
- **Tệp lưu trên Cloudflare R2** (cùng bucket riêng tư `LEADSCAN_R2_*`): `SUKIEN/profile/<năm-tháng>/<uuid>/<tên file>` và `SUKIEN/thanh-toan/…`; DB chỉ giữ key. Tệp đi qua backend để kiểm đuôi + chữ ký đầu file rồi mới đẩy lên; admin xem/tải bằng link ký sẵn ngắn hạn; xoá đăng ký thì xoá luôn tệp. Chưa cấu hình R2 → form vẫn nhận đăng ký nhưng ẩn phần đính kèm và nộp ảnh.
- **Tài khoản nhận phí**: đặt riêng cho từng sự kiện (BIN NAPAS, số tài khoản, chủ tài khoản) trong trang quản trị; để trống thì dùng tài khoản thu chung `LEADSCAN_PAYMENT_*`. Phí 0đ = miễn phí, bỏ qua bước thanh toán và xác nhận ngay.
- **Email**: mỗi đăng ký gửi về `LEADSCAN_EVENT_EMAIL` (hoặc email riêng của sự kiện; trống thì `LEADSCAN_NOTIFY_EMAIL`), **đính kèm profile PDF** (tới `LEADSCAN_EVENT_EMAIL_ATTACH_MAX_MB`, mặc định 15 MB; lớn hơn thì tải trong trang quản trị), Reply-To là email người đăng ký. Người đăng ký nhận email xác nhận kèm hướng dẫn chuyển khoản; OCR khớp xong thì cả hai bên nhận email đã thanh toán.
- **Dashboard công khai** `/su-kien/<slug>/dashboard` (nút *Dashboard* cạnh *Xem chương trình*): màn hình 16:9 chiếu tại sự kiện, tự cập nhật 4 giây/lần. Lịch trình đọc từ mục "Chương trình chi tiết", nhóm và đầu mối đọc từ mục "Kết nối giao thương" (`## 1. Tên nhóm — đầu mối …`), công ty tự xếp nhóm theo nhu cầu; sửa tay ở cột *Nhóm dashboard* trong Đăng ký sự kiện (lọc theo 1 sự kiện). Không hiện SĐT, email, mã; đơn đã huỷ không tính.
- **Quản trị** `/admin/su-kien` (menu *Nội dung → Sự kiện*): tạo / sửa sự kiện (Bản nháp → Đang mở → Đã đóng; tự đóng khi quá hạn đăng ký), xem trước nội dung, đặt phí và tài khoản thu, tải ảnh poster. `/admin/su-kien/dang-ky`: danh sách đăng ký (lọc theo sự kiện / trạng thái, tìm theo tên, email, SĐT, doanh nghiệp, mã), mở chi tiết xem **nhu cầu xúc tiến, profile PDF, ảnh chuyển khoản và kết quả OCR**, xác nhận thanh toán thủ công, đánh dấu check-in, ghi chú, gửi lại email, xoá. Chân bảng hiện tổng tiền đã thu.
- Nội dung trang sự kiện dùng định dạng nhẹ giống bài tuyển dụng: `## ` tiêu đề nhóm, `- ` gạch đầu dòng, `1. ` danh sách số, `**đậm**`.
- Nginx: `/api/events/<slug>/register` và `/api/events/registrations/<mã>/proof` nới `client_max_body_size 30m` + `proxy_read_timeout 180s`, `/api/admin/event-registrations/<id>/recheck` 120s. Nginx cài thẳng trên VPS nên **deploy code không tự cập nhật** — chạy `sudo bash deploy/nginx-su-kien.sh` (giữ nguyên phần HTTPS của certbot). Chưa cập nhật thì tải tệp bị lỗi 413.
- Migration `e1a7c4d9b63f` tạo bảng `events` / `event_registrations` và **tạo sẵn sự kiện “Business Matching CLB CEO1989 × Coolmate”** (02/12/2026, văn phòng Coolmate Hà Đông; phí 500.000đ / 600.000đ). Ảnh ở `web/public/su-kien/`. Nhớ điền tài khoản nhận phí trong trang quản trị trước khi mời khách đăng ký.

## Cổng sự kiện c89.leadscan.net (CLB CEO 1989) và epc.leadscan.net (EPC)

CEO 1989 dùng trang chủ để liệt kê sự kiện. Trang chủ EPC giới thiệu câu lạc bộ, quyền lợi, biểu phí đề xuất và quy trình gia nhập. Cả hai cổng dùng `/su-kien/<slug>` để xem chi tiết và đăng ký sự kiện, với luồng form → QR → ảnh biên lai → OCR.

Quản trị EPC dùng `/admin/trang` để cập nhật website, `/admin/chi-hoi` để quản lý Chi hội và ghế, `/admin/don-gia-nhap` để xét đơn và xem các hồ sơ quá hạn 30 ngày. Trong **Nội dung website → Cài đặt chung → Phiên cho khách dự thử**, ban thư ký chọn các sự kiện EPC đã công bố cho phép khách đăng ký dự thử. Khi chưa có phiên, biểu mẫu tiếp nhận yêu cầu để ban thư ký xếp lịch.

Khi duyệt đơn hội viên, EPC tạo tài khoản và gửi liên kết dùng một lần qua email. Hội viên vào `/dang-nhap` để quản lý hồ sơ, tối đa hai người đại diện, lịch sinh hoạt và hội phí. Chỉ hồ sơ hội viên đã bật đồng ý mới xuất hiện trong danh bạ công khai.

Quản trị viên khai báo ngân hàng thu hội phí trong Cài đặt chung và phân công Chi hội cho nhân viên EPC tại `/admin/nhan-vien`. Ban thư ký lập khoản thu theo biểu phí được duyệt ở `/admin/hoi-phi` và đối soát bằng mã giao dịch ngân hàng. Trong `/admin/phien-hop`, ban thư ký công bố lịch, mở mã QR tại phiên và xử lý tạm hoãn hoặc đăng cai.

- **Một bản code, 3 container web** (`docker-compose.yml`: `web`, `web-c89`, `web-epc` — cùng mã nguồn, khác biến `SITE`), dùng chung API và CSDL. `web/proxy.ts` chuyển mọi đường dẫn của cổng vào `web/app/cong-su-kien/`; đường dẫn khác của LeadScan trên cổng trả 404. Trang quản trị cổng dùng lại đúng các trang sự kiện của admin LeadScan.
- **Trang của request**: header `X-LeadScan-Site` (`backend/app/sites.py`). Production: Nginx đặt ở từng khối server của cổng (`deploy/nginx-cong-su-kien.conf`) và **xoá** header khách tự gửi ở leadscan.net. Chạy dev: mở `http://c89.localhost:3000` / `http://epc.localhost:3000` (proxy nhận theo tên miền).
- **Dữ liệu**: cột `site` (`leadscan` / `c89` / `epc`) trên `events`, `event_registrations`, `admin_users` (migration `a5c2e8f4b9d1`). Dữ liệu cũ thuộc `leadscan`. Slug sự kiện duy nhất trên mọi trang. Mỗi trang công khai chỉ hiện sự kiện của mình.
- **Phân quyền** (`AdminUser.site`):
  - Tài khoản cổng (`site = c89 / epc`) chỉ đăng nhập được ở `https://<cổng>/admin`, chỉ thấy và sửa sự kiện, đăng ký của cổng mình (sự kiện cổng khác trả 404). `auth.current_user` **chặn mặc định** mọi API admin khác (khách hàng, thanh toán, làm giàu MST…) — API thêm sau này cũng tự động bị chặn. Vai trò trong cổng: *Quản trị* xoá được sự kiện / đăng ký, *Nhân viên* thì không.
  - Nhân viên LeadScan (`site` trống) đăng nhập ở leadscan.net/admin: thấy **tổng hợp mọi trang** — cột "Trang" (LeadScan / CEO 1989 / EPC) và bộ lọc theo trang ở danh sách sự kiện và đăng ký; ô **"Trang đăng"** khi tạo / sửa sự kiện (chuyển sự kiện sang cổng thì đăng ký đã nhận đi theo). Quản trị viên LeadScan cũng đăng nhập được ở admin cổng để hỗ trợ (khi đó chỉ thấy cổng đó).
  - Cấp tài khoản cổng: `/admin/nhan-vien` → **Thêm nhân viên**, ô *Phạm vi* chọn *Cổng CEO 1989* / *Cổng EPC* (đổi phạm vi tài khoản đang có ở cột *Phạm vi*). Hoặc dòng lệnh: `docker compose exec api python -m app.cli create-admin --email ban@ceo1989.vn --name "BTC CEO 1989" --site c89`.
- **Giới tính người đăng ký** (`event_registrations.gender`: male / female / trống, migration `f4c8b2e6a9d3`): ô không bắt buộc trên form đăng ký, sửa được ở chi tiết đăng ký trong admin. Dashboard check-in hiện ảnh chào nam / nữ (`web/public/avatars/khach-nam.svg`, `khach-nu.svg` — thay bằng ảnh khác cùng tên là xong); chưa rõ giới tính thì không hiện ảnh. Migration điền sẵn giới tính cho 24 đăng ký sự kiện CEO1989 × Coolmate theo mã đăng ký (đoán theo tên — Nguyễn Hồ Ân, Phạm Như Hải, Hoài Nghiêm nên xem lại).
- **Hội viên CLB** (chỉ cổng CEO 1989, `c89.leadscan.net/admin/hoi-vien`; bảng `club_members`, migration `e2a7c5d9f4b1`, code `routes/admin_club.py`, `services/club_members.py`): danh sách theo cột file "DANH SÁCH HỘI VIÊN CEO1989.xlsx" (họ tên, ngày sinh, SĐT, ngày gia nhập, người bảo trợ, công ty, địa chỉ giao hoa sinh nhật, website, chức danh, ngành nghề, phí năm, ghi chú). Tìm không dấu theo tên / SĐT / công ty / chức danh / ngành / người bảo trợ, lọc tháng sinh và đã/chưa đóng phí, sắp xếp theo sinh nhật; thêm / sửa / xoá.
  - **Nhập từ Excel**: nút trên trang (xem trước rồi mới lưu) hoặc `docker compose exec api python -m app.cli import-club-members /duong-dan/file.xlsx [--dry-run]`. Cột nhận theo tên tiêu đề; SĐT mất số 0 / có dấu cách được chuẩn hoá; ngày dạng chữ (09/2/1989, 09/6/89) được đọc. Nhập lại không trùng: khớp theo SĐT (không có SĐT thì họ tên + ngày sinh), ô trống trong file không xoá dữ liệu cũ.
  - Quyền `club_members.view / edit / delete` (vai trò cổng có thể tick); quản trị viên cổng có sẵn.
- **Chuyển đăng ký đã nhận trên LeadScan sang bản sự kiện của cổng** (theo email; chung DB nên chỉ đổi `event_id` + `site`, giữ mã đăng ký, thanh toán, check-in, tệp; không gửi email). Mặc định chạy thử, thêm `--apply` mới ghi:
  ```
  docker compose exec api python -m app.cli move-event-registrations --email a@b.vn --email c@d.vn
  docker compose cp ds.csv api:/tmp/ds.csv && docker compose exec api python -m app.cli move-event-registrations --emails-file /tmp/ds.csv --apply
  ```
  Mặc định từ sự kiện CEO1989 × Coolmate sang bản `-c89`; đổi bằng `--to-site epc`, `--from-event <slug>`, `--to-event <slug>`. `--all` = chuyển hết. Sự kiện đích đã có đăng ký cùng email → bỏ qua (trừ khi `--allow-duplicate`).
- **Email** đăng ký của cổng dùng link theo tên miền cổng (`LEADSCAN_C89_URL`, `LEADSCAN_EPC_URL`) và dòng "Trang".
- **Triển khai lần đầu**: trỏ DNS `c89.leadscan.net`, `epc.leadscan.net` về IP VPS → `git pull && docker compose up -d --build` → cài `deploy/nginx-cong-su-kien.conf` (hướng dẫn ở đầu file) → `sudo certbot --nginx -d c89.leadscan.net -d epc.leadscan.net` → chạy lại `sudo bash deploy/nginx-su-kien.sh` để leadscan.net xoá header `X-LeadScan-Site` khách tự gửi.

## Tích hợp InfoCMS — cần hoàn tất khi có tài liệu

InfoCMS (Smart Collect của InfoPlus) chưa công bố tài liệu API công khai. Hệ thống đã làm sẵn:

1. VietQR chuẩn NAPAS tới tài khoản thu: điền `LEADSCAN_PAYMENT_BANK_BIN`, `..._ACCOUNT_NO`, `..._ACCOUNT_NAME`, `..._BANK_NAME`.
2. Webhook `POST https://<tên miền>/api/payments/infocms/webhook`, xác thực **HMAC-SHA256 trên body** với `LEADSCAN_INFOCMS_WEBHOOK_SECRET` (header `X-Signature`), đọc mã giao dịch / số tiền / nội dung chuyển khoản và tìm mã đơn `LSP…` trong nội dung. Giao dịch trùng không cộng điểm 2 lần; chuyển thiếu tiền không cộng và ghi chú để admin xử lý.

Khi InfoCMS gửi tài liệu (định dạng webhook, cách ký), chỉ cần chỉnh hàm `parse_infocms_webhook()` trong `backend/app/services/payments.py`. Trong lúc chờ, có thể đặt `LEADSCAN_PAYMENT_PROVIDER=mock` để chạy thử (có nút giả lập thanh toán) — **không dùng mock trên production**.

## Gửi email (Resend)

Các email hệ thống gửi:

| Khi nào | Gửi tới |
|---|---|
| Khách gửi form đăng ký | Quản trị (`LEADSCAN_NOTIFY_EMAIL`): báo đăng ký mới · Khách: email chào mừng + link đăng nhập, bước tiếp theo |
| Đơn phí thành viên / nạp điểm được ghi nhận (webhook, admin xác nhận tay) | Khách: kích hoạt thành viên / nạp điểm thành công, số dư, link xuất hoá đơn · Quản trị: đã nhận thanh toán |
| Khách gửi thông tin xuất hoá đơn | Kế toán (`LEADSCAN_INVOICE_EMAIL`) |
| Khách bấm "Quên mật khẩu" | Khách: link đặt lại mật khẩu (60 phút) |
| Ứng viên gửi hồ sơ trên /tuyen-dung | Tuyển dụng (`LEADSCAN_RECRUIT_EMAIL` hoặc email riêng của bài): hồ sơ + file CV đính kèm · Ứng viên: xác nhận đã nhận hồ sơ |
| Khách gửi form trên /dao-tao-ai-doanh-nghiep | Đào tạo (`LEADSCAN_TRAINING_EMAIL`, trống = `LEADSCAN_NOTIFY_EMAIL`): thông tin + nhu cầu + phương án · Khách (nếu có email): xác nhận đã nhận nhu cầu |
| Khách đăng ký sự kiện trên /su-kien | Ban tổ chức (`LEADSCAN_EVENT_EMAIL` hoặc email riêng của sự kiện): thông tin + nhu cầu + profile PDF đính kèm · Khách: xác nhận đã nhận đăng ký kèm hướng dẫn chuyển khoản |
| Ảnh chuyển khoản khớp mã + số tiền (OCR) | Ban tổ chức: đã nhận phí tham dự · Khách: xác nhận đăng ký hoàn tất |

Email gửi qua [Resend](https://resend.com) bằng HTTP API.
Cấu hình `LEADSCAN_RESEND_API_KEY`, `LEADSCAN_NOTIFY_FROM` (vd `no-reply@mcv.network` — tên miền phải được xác minh trong Resend) và `LEADSCAN_MAIL_FROM_NAME`.
Không có Resend thì hệ thống dùng SMTP (`LEADSCAN_SMTP_*`). Gửi lỗi không làm hỏng thao tác của khách; admin thấy "Chưa gửi được" ở trang Hoá đơn và bấm gửi lại.

## Chạy trên máy dev

Cần Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 24. Redis tuỳ chọn (không có thì chỉ không gửi email nền).

```bash
cd backend && uv sync && uv run alembic upgrade head
```

```bash
cd backend && uv run python -m app.cli create-admin --email ban@congty.vn --name "Tên bạn"
```

```bash
cd backend && LEADSCAN_COOKIE_SECURE=false uv run uvicorn app.main:app --reload --port 8000
```

```bash
cd web && npm install && npm run dev
```

Mở http://localhost:3000 (landing) và http://localhost:3000/admin (quản trị). Next.js chuyển tiếp `/api/*` sang backend cổng 8000. Cấu hình backend đặt trong `backend/.env` (các biến `LEADSCAN_*`, xem `.env.example`).

```bash
cd backend && uv run pytest
```

Chạy test trên PostgreSQL (giống production): đặt `LEADSCAN_TEST_DATABASE_URL=postgresql+psycopg://user:pass@host:5432/db_test` trước khi chạy pytest.

## Deploy lên VPS (Ubuntu)

> Hướng dẫn chi tiết từng bước (chuẩn bị VPS, DNS, deploy key, `.env`, HTTPS, Resend, sao lưu, xử lý sự cố): xem **[DEPLOY.md](DEPLOY.md)**. Dưới đây là bản tóm tắt.

Kiến trúc: **Nginx cài trên VPS** nhận cổng 80/443 (HTTPS bằng certbot) → chuyển `/api/*` vào container `api` (127.0.0.1:8012), còn lại vào container `web` (127.0.0.1:3012). Các container khác không mở cổng ra ngoài.

1. Cài Docker, Nginx, certbot; mở firewall cho SSH, 80, 443:
   ```bash
   curl -fsSL https://get.docker.com | sh
   sudo apt install -y nginx certbot python3-certbot-nginx
   sudo ufw allow OpenSSH && sudo ufw allow 'Nginx Full' && sudo ufw enable
   ```
2. Trỏ DNS `leadscan.net` (bản ghi A) về IP VPS.
3. Lấy code và tạo cấu hình:
   ```bash
   git clone <repo> leadscan && cd leadscan && cp .env.example .env
   ```
   Điền trong `.env`: `SITE_URL`, `LEADSCAN_ADMIN_URL`, `LEADSCAN_MEMBER_URL`, `POSTGRES_PASSWORD` (vd `openssl rand -hex 32`), `LEADSCAN_RESEND_API_KEY` để gửi email, và cấu hình thanh toán. Nếu VPS đã có ứng dụng khác chiếm cổng 8012/3012 thì đổi `API_PORT` / `WEB_PORT`.
4. Khởi động (migration chạy tự động mỗi lần deploy):
   ```bash
   docker compose up -d --build
   ```
5. Cấu hình Nginx + HTTPS (sửa `server_name` trong file nếu dùng tên miền khác, và 2 `upstream` nếu đã đổi cổng):
   ```bash
   sudo cp deploy/nginx.conf /etc/nginx/sites-available/leadscan.conf
   sudo ln -s /etc/nginx/sites-available/leadscan.conf /etc/nginx/sites-enabled/leadscan.conf
   sudo nginx -t && sudo systemctl reload nginx
   sudo certbot --nginx -d leadscan.net
   ```
   Certbot tự thêm chứng chỉ, chuyển hướng HTTP → HTTPS và tự gia hạn.
6. Tạo tài khoản quản trị đầu tiên:
   ```bash
   docker compose exec api python -m app.cli create-admin --email ban@congty.vn --name "Tên bạn"
   ```
7. Kiểm tra:
   ```bash
   docker compose exec api python -m app.cli diagnose
   ```

Cập nhật phiên bản mới: `git pull && docker compose up -d --build` (không cần đụng vào Nginx).

> **Lưu ý bảo mật:** cổng của `api`/`web` phải giữ dạng `127.0.0.1:...` trong `docker-compose.yml`. Docker tự mở firewall cho cổng nó publish (bỏ qua `ufw`), nên nếu bỏ `127.0.0.1` thì backend lộ ra Internet và khách có thể gửi `X-Real-IP` giả để lách giới hạn đăng nhập/đăng ký.

## Vận hành

| Việc | Lệnh |
|---|---|
| Tạo / đặt lại mật khẩu quản trị | `docker compose exec api python -m app.cli create-admin --email ...` |
| Gửi thử 1 email (kiểm tra Resend/SMTP) | `docker compose exec api python -m app.cli send-test-mail --to ban@gmail.com` |
| Chẩn đoán DB, Redis, email (Resend/SMTP) | `docker compose exec api python -m app.cli diagnose` |
| Quét PROFIT500 vào phân hệ làm giàu MST | `docker compose exec api python -m app.cli crawl-profit500 --chart 12 --year 2026 --purposes ban_hang_b2b` (thêm `--limit 20` để thử, `--update` để tải lại DN đã có) |
| Nhập hồ sơ JSON từ bản PHP cũ | copy thư mục `storage/submissions` vào container rồi `python -m app.cli import-legacy <thư mục>` |
| Xem log | `docker compose logs -f api worker` |
| Sao lưu DB | `docker compose exec db pg_dump -U leadscan leadscan > backup.sql` |

## Trợ lý LeadScan (chatbot hỏi đáp về hệ thống)

Nút "Hỏi trợ lý" góc phải dưới ở trang chủ, `/doi-tac`, `/co-hoi`, `/gioi-thieu`, `/cam-nang`, `/bai-viet` (khách), cổng thành viên và cổng đối tác. Code: `backend/app/assistant/`, `backend/app/routes/assistant.py`, `web/components/assistant/`.

- **Kiến thức** viết tay, bám đúng code: `app/assistant/kb/chung.md` (mọi người), `thanh_vien.md`, `doi_tac.md` — nạp vào system prompt theo đối tượng (khách nhận cả 3). **Đổi tính năng / chính sách thì sửa các file này** (khởi động lại API để nạp lại). Con số cấu hình được (phí, gói nạp, thưởng…) không ghi cứng mà để AI gọi công cụ.
- **Công cụ** (`app/assistant/tools.py`, chỉ đọc): công khai — `get_pricing`, `get_partner_rewards`, `search_opportunities`, `get_opportunity`, `list_options`; thành viên — `get_my_account`, `get_my_wallet`, `list_my_orders`, `list_my_search_requests`, `list_my_purchases`, `list_my_matches`; đối tác — `get_my_partner_account`, `list_my_submissions`, `get_my_submission`, `list_my_withdrawals`, `list_open_needs`. Dữ liệu chỉ của chính người hỏi; không gửi email / SĐT / tên người liên hệ / số tài khoản ra API AI. Trợ lý không mua, nạp, gửi, rút được — chỉ hướng dẫn kèm link.
- **API**: `POST /api/public/assistant` (khách, giới hạn theo IP), `/api/member/assistant`, `/api/partner/assistant` (cookie của cổng) + `…/feedback` (👍/👎). Body `{"messages": [{role, content}], "page": "/duong-dan"}` — lịch sử nằm ở trình duyệt (sessionStorage), máy chủ không lưu hội thoại; log `leadscan.assistant` ghi câu hỏi, câu trả lời rút gọn, công cụ đã gọi, token, chi phí → dùng để rà soát và bổ sung kiến thức.
- **Mô hình**: `LEADSCAN_ASSISTANT_PROVIDERS` (mặc định `deepseek,cohere` — DeepSeek trước để không tiêu lượt Cohere Trial của tính năng khác), function calling, tối đa 4 vòng công cụ, tổng ≤ 52 giây/câu (Nginx cắt `/api/` sau 60 giây).
- **Giới hạn**: `LEADSCAN_ASSISTANT_PER_HOUR` (40/tài khoản), `LEADSCAN_ASSISTANT_GUEST_PER_HOUR` (15/IP), `LEADSCAN_ASSISTANT_MONTHLY_LIMIT` (6.000 câu/tháng thành viên + đối tác), `LEADSCAN_ASSISTANT_GUEST_MONTHLY_LIMIT` (3.000). Tắt: `LEADSCAN_ASSISTANT_ENABLED=false` hoặc chỉ tắt khách `LEADSCAN_ASSISTANT_GUEST_ENABLED=false`.
