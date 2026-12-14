# Hướng dẫn deploy LeadScan lên VPS (từ đầu)

Triển khai thủ công, không dùng CI/CD: **máy bạn → GitHub → VPS**.

```
Máy bạn (Windows)            GitHub                       VPS (Ubuntu)
  sửa code
  git commit + push  ─────►  DoanThaiA/leadscan (main)
                                    │
                                    └──── git pull ◄─────  docker compose up -d --build
                                                           Nginx (80/443, HTTPS) → api / web
```

Trên VPS:

| Thành phần | Chạy ở đâu | Vai trò |
|---|---|---|
| Nginx + certbot | Cài thẳng trên VPS | Nhận 80/443, HTTPS, `/api/*` → api, còn lại → web |
| `api` | Docker, `127.0.0.1:8012` | FastAPI |
| `web` | Docker, `127.0.0.1:3012` | Next.js (landing, `/admin`, `/thanh-vien`) |
| `worker`, `beat` | Docker | Celery: gửi email nền, việc định kỳ |
| `db` | Docker | PostgreSQL 17 + pgvector (dữ liệu trong volume `pgdata`) |
| `redis` | Docker | Hàng đợi Celery |
| `migrate` | Docker, chạy xong tự thoát | Cập nhật cấu trúc DB mỗi lần deploy |

---

## Phần 0 — Chuẩn bị

- [ ] **VPS** Ubuntu 22.04 hoặc 24.04, tối thiểu **2 vCPU / 4 GB RAM / 40 GB ổ**, có IP public và quyền SSH (root hoặc user có `sudo`).
- [ ] **Tên miền** `leadscan.net`, có quyền sửa DNS.
- [ ] **Resend** (gửi email): tài khoản + API key, tên miền gửi đã xác minh (xem Phần 9).
- [ ] **Cổng thanh toán MCV**: API Key `mcvpk_live_…` + Secret `mcvsk_…` do admin MCV cấp (xem *Thanh toán* ở Phần env).
- [ ] Code mới nhất đã ở trên GitHub nhánh `main`.

---

## Phần 1 — Đẩy code từ máy bạn lên GitHub

Chạy trong thư mục dự án trên máy bạn:

```bash
git status
```

```bash
git add -A && git commit -m "mô tả thay đổi" && git push origin main
```

> `.env` đã nằm trong `.gitignore` nên không bị đẩy lên. Không bao giờ commit mật khẩu, API key, khoá RSA.

---

## Phần 2 — Trỏ DNS về VPS

Vào trang quản lý DNS của tên miền, tạo bản ghi:

| Loại | Tên | Giá trị |
|---|---|---|
| A | `@` | IP của VPS |

Làm sớm vì DNS có thể mất vài phút đến vài giờ mới cập nhật. Kiểm tra từ máy bạn:

```bash
nslookup leadscan.net
```

---

## Phần 3 — Vào VPS và chuẩn bị máy

### 3.1. SSH vào VPS

```bash
ssh root@IP_VPS
```

### 3.2. (Khuyên dùng) Tạo user riêng, không chạy bằng root

Bỏ qua nếu nhà cung cấp đã cho sẵn user thường có `sudo` (vd `ubuntu`).

```bash
adduser deploy && usermod -aG sudo deploy
```

```bash
rsync --archive --chown=deploy:deploy ~/.ssh /home/deploy
```

Thoát ra và SSH lại bằng user mới:

```bash
ssh deploy@IP_VPS
```

Từ đây trở đi mọi lệnh chạy bằng user này.

### 3.3. Cập nhật hệ thống

```bash
sudo apt update && sudo apt upgrade -y
```

### 3.4. Cài Docker

```bash
curl -fsSL https://get.docker.com | sudo sh
```

Cho user hiện tại dùng Docker không cần `sudo`:

```bash
sudo usermod -aG docker $USER && newgrp docker
```

Kiểm tra:

```bash
docker --version && docker compose version
```

### 3.5. Cài Nginx, certbot, git

```bash
sudo apt install -y nginx certbot python3-certbot-nginx git
```

### 3.6. Firewall: chỉ mở SSH, 80, 443

```bash
sudo ufw allow OpenSSH && sudo ufw allow 'Nginx Full' && sudo ufw enable
```

```bash
sudo ufw status
```

### 3.7. Swap (bắt buộc nếu RAM ≤ 2 GB, nên có với 4 GB)

Bước build Next.js tốn RAM; thiếu RAM thì build bị kill giữa chừng.

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
```

```bash
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### 3.8. Múi giờ (để log và backup đúng giờ Việt Nam)

```bash
sudo timedatectl set-timezone Asia/Ho_Chi_Minh
```

---

## Phần 4 — Lấy code về VPS

Repo là private nên VPS cần một **deploy key** (khoá SSH chỉ đọc, chỉ dùng cho repo này).

### 4.1. Tạo khoá trên VPS

```bash
ssh-keygen -t ed25519 -C "leadscan-vps" -f ~/.ssh/id_ed25519 -N ""
```

```bash
cat ~/.ssh/id_ed25519.pub
```

### 4.2. Thêm vào GitHub

GitHub → repo **DoanThaiA/leadscan** → **Settings** → **Deploy keys** → **Add deploy key**:
- Title: `VPS leadscan`
- Key: dán dòng vừa in ra (bắt đầu bằng `ssh-ed25519`)
- **Không** tick *Allow write access*

### 4.3. Clone

```bash
ssh -T git@github.com
```

(Gõ `yes` nếu được hỏi; thấy "successfully authenticated" là được.)

```bash
git clone git@github.com:DoanThaiA/leadscan.git ~/leadscan && cd ~/leadscan
```

---

## Phần 5 — Tạo file cấu hình `.env`

```bash
cd ~/leadscan && cp .env.example .env
```

Sinh mật khẩu DB:

```bash
openssl rand -hex 32
```

Mở file để sửa:

```bash
nano .env
```

(Lưu: `Ctrl+O` → Enter. Thoát: `Ctrl+X`.)

### Biến bắt buộc

| Biến | Điền gì |
|---|---|
| `POSTGRES_PASSWORD` | Chuỗi vừa sinh bằng `openssl`. **Đặt 1 lần, không đổi về sau** (DB đã khởi tạo bằng mật khẩu này) |
| `SITE_URL` | `https://leadscan.net` |
| `LEADSCAN_ALLOWED_HOSTS` | `["leadscan.net"]` |
| `LEADSCAN_COOKIE_SECURE` | `true` |
| `LEADSCAN_MAIL_MAILER` | `resend` |
| `LEADSCAN_RESEND_API_KEY` | API key Resend (`re_...`) |
| `LEADSCAN_NOTIFY_FROM` | Địa chỉ gửi, vd `no-reply@leadscan.net` — tên miền phải đã xác minh trên Resend |
| `LEADSCAN_MAIL_FROM_NAME` | Tên hiển thị người gửi, vd `LeadScan B2B` |
| `LEADSCAN_NOTIFY_EMAIL` | Email nhận báo khi có đăng ký mới (để trống = không gửi) |
| `LEADSCAN_ADMIN_URL` | `https://leadscan.net/admin` |
| `LEADSCAN_MEMBER_URL` | `https://leadscan.net/thanh-vien` |
| `LEADSCAN_GOOGLE_CLIENT_ID` | OAuth client ID loại "Web application" (Google Cloud Console → Credentials). Để trống = ẩn nút "Tiếp tục với Google" |
| `LEADSCAN_GOOGLE_CLIENT_SECRET` | Client secret của OAuth client trên |
| `LEADSCAN_GOOGLE_REDIRECT_URI` | `https://leadscan.net/api/auth/google/callback` — khai báo đúng URI này trong "Authorized redirect URIs" của OAuth client (URI cũ `/api/member/auth/google/callback` vẫn chạy nếu đã khai báo) |
| `LEADSCAN_SITE_URL` | `https://leadscan.net` — gốc các link trong email: `/dang-nhap`, `/dat-lai-mat-khau`, `/xac-thuc-email` |
| `LEADSCAN_INVOICE_EMAIL` | Email kế toán nhận yêu cầu xuất hoá đơn |

### Tài khoản đăng nhập (1 tài khoản cho mọi cổng)

Đăng ký / đăng nhập dùng chung cho cổng thành viên và cổng đối tác (code: `backend/app/accounts.py`, `backend/app/routes/auth.py`):

1. `/dang-ky` (Google, hoặc họ tên + email + mật khẩu) → 2. `/xac-thuc-email` (mã 6 số qua email; Google bỏ qua) → 3. `/bat-dau` chọn vai trò: hồ sơ doanh nghiệp (thành viên) hoặc hồ sơ đối tác → vào cổng.
- `/dang-nhap`, `/quen-mat-khau`, `/dat-lai-mat-khau` dùng chung. Trang cũ `/thanh-vien/dang-nhap`, `/doi-tac/dang-nhap`, `/doi-tac/xac-thuc`, `/hoan-tat-dang-ky`… tự chuyển sang trang mới (link trong email đã gửi vẫn dùng được).
- Bản cập nhật có migration `c4d8e2f6a1b3` gộp `member_users` / `partner_users` / tài khoản Google thành bảng `users` — **backup DB trước khi cập nhật** (Phần 12). Không ai bị đăng xuất: phiên cũ và link đặt lại mật khẩu đang chờ được chuyển sang.
- Mã xác thực email cần gửi được email (Resend/SMTP, Phần 9). Chưa cấu hình → mã chỉ ghi trong log API (`docker compose logs api | grep OTP`).

### Thanh toán

| Biến | Điền gì |
|---|---|
| `LEADSCAN_PAYMENT_PROVIDER` | `mcv` — **không để `mock` trên production** (mock có nút giả lập đã trả tiền) |
| `MCV_API_KEY` | `mcvpk_live_…` (admin MCV cấp). Khoá `mcvpk_test_…` chỉ để chạy thử: không có QR thật |
| `MCV_SECRET` | `mcvsk_…` — chỉ nằm trong `.env` trên server, không bao giờ ra trình duyệt |
| `MCV_BASE_URL` | `https://api.mcv.network` (mặc định) |
| `LEADSCAN_MCV_ALLOW_TEST_MODE` | `false` trên production — webhook/thanh toán `test_mode: true` bị bỏ qua, nút giả lập bị tắt |
| `LEADSCAN_MCV_RETURN_URL` | `https://leadscan.net/thanh-vien/nap-tien/ket-qua` (https, tên miền đã đăng ký với MCV) |
| `LEADSCAN_MCV_EXPIRES_MINUTES` | Hạn mã QR, 5–60 phút (mặc định 15). Hết hạn khách bấm "Tạo mã QR mới" |

Luồng: thành viên tạo đơn → LeadScan gọi `POST /v1/payments` (ký HMAC) → trang nạp tiền vẽ QR từ `qr_data` →
khách chuyển khoản vào tài khoản công ty qua InfoCMS → MCV gửi webhook `payment.paid` (đã ký) tới
`https://leadscan.net/api/mcv/webhook` → cộng điểm / kích hoạt thành viên (mỗi `payment_code` đúng 1 lần).
Trong lúc đợi, backend tra `GET /v1/payments/{payment_code}` tối đa 5 giây/lần.

**Việc cần làm với MCV trước khi bật:**

1. Gửi admin MCV: webhook URL `https://leadscan.net/api/mcv/webhook` và tên miền return_url `leadscan.net`.
2. Nhận khoá live (`mcvpk_live_…` + `mcvsk_…`), điền vào `.env`, `docker compose up -d` lại api.
3. Chạy `docker compose exec api alembic upgrade head` (bảng `mcv_payments`).
4. Giao dịch thật **10.000₫**: tạm đặt `LEADSCAN_MEMBERSHIP_FEE=10000` + `LEADSCAN_MEMBERSHIP_POINTS=10000` trên server (hoặc
   tài khoản test riêng), tạo đơn phí thành viên, quét QR bằng app ngân hàng → trang tự chuyển "Đã thanh toán", ví +10.000 điểm,
   log api có `MCV … (webhook): đã cộng`. Xong đặt lại phí 89.000 rồi khởi động lại api.

Dự phòng: nếu khách chuyển sai số tiền (MCV báo `needs_attention`) hoặc chuyển 2 lần, đơn **không** tự cộng điểm —
xem ghi chú ở đơn / lịch sử khách hàng và xác nhận tay ở mục *Thanh toán* (hoặc hoàn tiền).

### So khớp cơ hội (Cohere)

| Biến | Điền gì |
|---|---|
| `COHERE_API_KEY` | Khoá API lấy ở https://dashboard.cohere.com/api-keys. Chỉ cần biến này — model (`embed-v5.0-pro` / `embed-v5.0-fast`, 1024 chiều) và endpoint đã cài sẵn |

> **Khoá Trial (miễn phí):** dùng được các model trên, không mất phí, nhưng tối đa **1.000 lần gọi/tháng** và **2.000 văn bản/phút**; Cohere **không cho dùng khoá Trial cho mục đích thương mại/production**. Hệ thống đếm lượt gọi (trang Tổng quan admin và lệnh `diagnose` hiện số đã dùng). Hết lượt → tới tháng sau so khớp chỉ dùng tiêu chí + từ khoá, không lỗi. Khi chuyển sang khoá Production, đặt `LEADSCAN_COHERE_MONTHLY_LIMIT=0`.
> Mỗi phiếu tìm hoặc phiếu cơ hội mới tốn khoảng 1 lượt; nhập file/`rematch` gộp 96 phiếu vào 1 lượt.
>
> Khi khách gửi phiếu tìm cơ hội, **worker** (Celery) nhúng mô tả bằng Cohere, lấy ứng viên gần nhất bằng pgvector rồi chấm điểm hybrid. Worker dừng thì phiếu sẽ đứng ở trạng thái "đang tìm".
> Lần đầu thêm khoá (hoặc sau khi đổi model): `docker compose exec api python -m app.cli rematch` để nhúng và so khớp lại toàn bộ.

### Ảnh & tài liệu của phiếu cơ hội (Cloudflare R2)

Admin gắn ảnh/tài liệu vào phiếu ngay trong form tạo/sửa phiếu (khối "Phần mở khoá sau khi mua"); thành viên chỉ xem/tải được **sau khi mua**. Tệp không đi qua VPS: trình duyệt upload thẳng lên R2 bằng link ký sẵn, xem/tải bằng link ký hết hạn sau 15 phút. Không cấu hình thì tính năng tự tắt, phần còn lại vẫn chạy.

1. Cloudflare Dashboard → **R2 Object Storage** → **Create bucket**, tên ví dụ `leadscan-files`. **Không** bật "Public access" / r2.dev / custom domain (bucket phải riêng tư).
2. R2 → **Manage API tokens** → **Create API token**: quyền **Object Read & Write**, áp dụng **chỉ bucket `leadscan-files`**. Lưu lại *Access Key ID* và *Secret Access Key* (chỉ hiện 1 lần). *Account ID* nằm ở trang tổng quan R2.
3. Bucket → **Settings** → **CORS policy** → dán:

   ```json
   [
     {
       "AllowedOrigins": ["https://leadscan.net", "https://www.leadscan.net", "https://c89.leadscan.net", "https://epc.leadscan.net", "https://epcvn.net"],
       "AllowedMethods": ["PUT", "GET", "HEAD"],
       "AllowedHeaders": ["Content-Type"],
       "MaxAgeSeconds": 3600
     }
   ]
   ```

   (Admin của cổng sự kiện chạy ở `c89.leadscan.net/admin`, `epcvn.net/admin` cũng tải ảnh bìa thẳng lên R2 nên phải có trong danh sách; thiếu thì trình duyệt chặn và báo "Không tải được tệp lên kho lưu trữ". Chạy thử trên máy thì thêm `"http://localhost:3000"` vào `AllowedOrigins`.)
4. Điền vào `.env`:

| Biến | Điền gì |
|---|---|
| `LEADSCAN_R2_ACCOUNT_ID` | Account ID của Cloudflare |
| `LEADSCAN_R2_ACCESS_KEY_ID` / `LEADSCAN_R2_SECRET_ACCESS_KEY` | Khoá của API token ở bước 2 |
| `LEADSCAN_R2_BUCKET` | Tên bucket, vd `leadscan-files` |

5. `docker compose up -d` để nạp biến mới. Kiểm tra: vào admin → Thêm cơ hội → khối "Ảnh & tài liệu" phải hiện ô kéo thả (không còn "Chưa cấu hình lưu trữ"); thử kéo 1 ảnh vào.

> Giới hạn mặc định: 20 tệp/phiếu; ảnh jpg/png/webp/gif ≤ 10 MB (tự xoá EXIF/GPS và tạo ảnh nhỏ); tài liệu pdf/doc(x)/xls(x)/ppt(x)/csv/txt/zip ≤ 25 MB (luôn tải về, không mở trong trình duyệt). Chặn svg/html.
> Tệp upload nhưng không lưu vào phiếu nào tự xoá sau 24 giờ (việc dọn dẹp hằng giờ của **beat**); xoá phiếu / bỏ tệp khỏi phiếu thì **worker** xoá tệp trên R2.

### Webhook nhận đăng ký thành viên (tuỳ chọn)

Cho hệ thống ngoài (landing page riêng, form quảng cáo qua n8n / Zapier / Make, CRM…) tạo hồ sơ thành viên LeadScan
giống như khách đăng ký trên web.

| Biến | Điền gì |
|---|---|
| `LEADSCAN_REGISTRATION_WEBHOOK_SECRET` | Khoá bí mật dài, ngẫu nhiên — tạo bằng `openssl rand -hex 32`. **Để trống = webhook tắt** |
| `LEADSCAN_REGISTRATION_SETUP_DAYS` | Hạn link đặt mật khẩu gửi khách khi bên gửi không kèm mật khẩu (mặc định 7 ngày) |

Đổi khoá xong chạy `docker compose up -d` để api đọc lại `.env`. Chỉ đưa khoá cho hệ thống gửi, không đặt trong trang web.

Gửi thử:

```bash
curl -X POST https://leadscan.net/api/registrations/webhook \
  -H "Authorization: Bearer <KHOÁ>" -H "Content-Type: application/json" \
  -d '{"company_name":"Công ty ABC","tax_code":"0312345678","contact_name":"Nguyễn Văn A","email":"a@abc.vn","phone":"0901234567","source":"facebook-ads"}'
```

- **Bắt buộc:** `company_name`, `tax_code` (10 hoặc 13 số), `contact_name`, `email`, `phone`.
- **Tuỳ chọn:** `position`, `province`, `address`, `website`, `company_size`, `industries` (mảng hoặc chuỗi cách nhau dấu phẩy, tối đa 8 — nên theo danh mục ngành của form web), `notes`, `source` (tên nguồn — hiện trong hồ sơ khách là `webhook:<nguồn>`), `password` (≥ 8 ký tự).
- Không gửi `password` → khách nhận email chào mừng kèm **link tự đặt mật khẩu**. Email đã là đối tác → dùng chung tài khoản đối tác (1 email = 1 tài khoản).
- Bên gửi chịu trách nhiệm đã có sự đồng ý của khách khi thu thập thông tin.

| Kết quả | Ý nghĩa |
|---|---|
| `201` `{"ok":true,"code":"LS-…","account":"created",…}` | Đã tạo thành viên, quản trị nhận email "Đăng ký mới" như đăng ký trên web |
| `200` `{"ok":true,"duplicate":true,…}` | Gửi lại đúng đăng ký đã có (cùng MST + email) — an toàn khi hệ thống gửi tự retry |
| `401` / `429` | Sai khoá / IP sai khoá quá 20 lần trong 15 phút |
| `409` | MST hoặc email đã thuộc khách khác (`fields` cho biết trường nào) |
| `422` | Dữ liệu sai, `fields` = `{tên trường: lỗi}` |

### Biến tuỳ chọn

| Biến | Mặc định | Khi nào đổi |
|---|---|---|
| `API_PORT` / `WEB_PORT` | `8012` / `3012` | VPS đã có ứng dụng khác dùng cổng này (nhớ sửa `upstream` trong `deploy/nginx.conf`) |
| `LEADSCAN_MEMBERSHIP_FEE`, `..._POINTS`, `..._DAYS` | 89.000đ / 89.000 điểm / 365 ngày | Đổi giá gói thành viên |
| `LEADSCAN_TOPUP_PACKS`, `LEADSCAN_TOPUP_MIN` | 5/10/20/50tr, tối thiểu 1tr | Đổi gói nạp |
| `LEADSCAN_ORDER_EXPIRE_HOURS` | 24 | Thời hạn đơn thanh toán |
| `LEADSCAN_COHERE_MONTHLY_LIMIT` | 1000 | Hạn mức lượt gọi Cohere/tháng (khoá Trial). Khoá Production: đặt `0` |
| `LEADSCAN_MATCH_MIN_FIT` | 35 | Điểm "khớp yêu cầu" tối thiểu (0–100) để cơ hội được xem là phù hợp |
| `LEADSCAN_COHERE_COS_LOW` / `..._HIGH` | 0.20 / 0.60 | Cosine Cohere quy ra 0 / 100 điểm ngữ nghĩa — chỉnh theo dữ liệu thật |
| `LEADSCAN_MATCH_CANDIDATES` | 500 | Số phiếu gần nhất (pgvector) đưa vào chấm điểm mỗi lần so khớp |

Bảo vệ file (chỉ user của bạn đọc được):

```bash
chmod 600 .env
```

---

## Phần 6 — Build và chạy

```bash
cd ~/leadscan && docker compose up -d --build
```

Lần đầu mất khoảng 5–10 phút (tải image, cài thư viện, build Next.js).

Kiểm tra trạng thái:

```bash
docker compose ps
```

Kết quả đúng:
- `db`, `redis`, `api`: `running (healthy)`
- `web`, `worker`, `beat`: `running`
- `migrate`: `exited (0)` — bình thường, nó chạy xong migration rồi thoát

Kiểm tra API và web từ chính VPS:

```bash
curl -s http://127.0.0.1:8012/api/health
```

```bash
curl -sI http://127.0.0.1:3012 | head -1
```

Lỗi thì xem log:

```bash
docker compose logs --tail=100 migrate api web
```

---

## Phần 7 — Nginx và HTTPS

### 7.1. Cài cấu hình Nginx

Nếu dùng tên miền khác `leadscan.net`, sửa `server_name` trong `deploy/nginx.conf` trước.

```bash
sudo cp ~/leadscan/deploy/nginx.conf /etc/nginx/sites-available/leadscan.conf
```

```bash
sudo ln -s /etc/nginx/sites-available/leadscan.conf /etc/nginx/sites-enabled/leadscan.conf
```

> Đặt tên file có đuôi **`.conf`**: nhiều VPS cấu hình `nginx.conf` chỉ nạp `sites-enabled/*.conf`
> (kiểm tra bằng `grep -n include /etc/nginx/nginx.conf`). Thiếu đuôi `.conf` thì Nginx bỏ qua file,
> certbot không tìm thấy block của tên miền và sẽ ghi chứng chỉ nhầm vào block mặc định.

VPS mới chưa có site nào khác thì tắt trang mặc định của Nginx:

```bash
sudo rm -f /etc/nginx/sites-enabled/default
```

Kiểm tra cú pháp và nạp lại:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

Lúc này `http://leadscan.net` (chưa HTTPS) đã vào được trang chủ.

### 7.2. Bật HTTPS

DNS phải trỏ đúng về VPS trước (Phần 2).

```bash
sudo certbot --nginx -d leadscan.net
```

Certbot hỏi email (để báo khi chứng chỉ sắp hết hạn) và đồng ý điều khoản. Nó tự thêm chứng chỉ vào cấu hình Nginx, tự chuyển hướng HTTP → HTTPS và tự gia hạn.

Kiểm tra gia hạn tự động:

```bash
sudo certbot renew --dry-run
```

---

## Phần 8 — Tạo tài khoản quản trị đầu tiên

```bash
cd ~/leadscan && docker compose exec api python -m app.cli create-admin --email ban@congty.vn --name "Tên bạn"
```

Lệnh hỏi mật khẩu (tối thiểu 10 ký tự). Chạy lại cùng email = đặt lại mật khẩu.

---

## Phần 9 — Xác minh tên miền gửi email trên Resend

Không làm bước này thì email (đặt lại mật khẩu, hoá đơn, báo đăng ký) không gửi được.

1. Resend → **Domains** → **Add domain** → nhập tên miền của `LEADSCAN_NOTIFY_FROM` (vd `leadscan.net`).
2. Resend đưa ra vài bản ghi DNS (MX, TXT cho SPF, TXT cho DKIM). Thêm đúng từng bản ghi vào trang quản lý DNS.
3. Chờ Resend báo **Verified**.
4. **API Keys** → tạo key → điền vào `LEADSCAN_RESEND_API_KEY` trong `.env`, rồi:

```bash
cd ~/leadscan && docker compose up -d
```

---

## Phần 10 — Kiểm tra toàn bộ

```bash
cd ~/leadscan && docker compose exec api python -m app.cli diagnose
```

Mọi dòng phải là `[ OK ]` (DB, Redis, email).

Mở trình duyệt và thử:

- [ ] `https://leadscan.net` — trang chủ có ổ khoá HTTPS
- [ ] Gửi 1 đăng ký thử trên trang chủ → nhận email thông báo (nếu đặt `LEADSCAN_NOTIFY_EMAIL`)
- [ ] `https://leadscan.net/admin` — đăng nhập, thấy đăng ký vừa gửi
- [ ] `https://leadscan.net/thanh-vien` — đăng nhập bằng tài khoản vừa đăng ký
- [ ] Tạo đơn nạp tiền → trang thanh toán hiện QR MCV, số tiền, chủ tài khoản, đếm ngược; giao dịch thật 10.000₫ được cộng điểm tự động
- [ ] Quên mật khẩu → nhận được email đặt lại

Kiểm tra cổng nội bộ không lộ ra ngoài — chạy **từ máy bạn**, phải bị từ chối / hết thời gian:

```bash
curl -m 5 http://IP_VPS:8012/api/health
```

---

## Phần 11 — Sao lưu tự động

Tạo thư mục backup:

```bash
mkdir -p ~/backups
```

Mở crontab:

```bash
crontab -e
```

Thêm dòng sau (backup 2 giờ sáng mỗi ngày, giữ 14 ngày; đổi `/home/deploy` nếu user khác):

```
0 2 * * * cd /home/deploy/leadscan && docker compose exec -T db pg_dump -U leadscan leadscan | gzip > /home/deploy/backups/leadscan_$(date +\%F).sql.gz && find /home/deploy/backups -name '*.sql.gz' -mtime +14 -delete
```

Chạy thử backup ngay:

```bash
cd ~/leadscan && docker compose exec -T db pg_dump -U leadscan leadscan | gzip > ~/backups/leadscan_test.sql.gz && ls -lh ~/backups
```

> Backup chỉ nằm trên VPS thì mất VPS là mất luôn. Định kỳ tải về máy bạn hoặc đẩy sang nơi khác:
> ```bash
> scp deploy@IP_VPS:~/backups/leadscan_YYYY-MM-DD.sql.gz .
> ```

Khôi phục từ một bản backup (**ghi đè dữ liệu hiện tại**):

```bash
cd ~/leadscan && gunzip -c ~/backups/leadscan_YYYY-MM-DD.sql.gz | docker compose exec -T db psql -U leadscan leadscan
```

---

## Phần 12 — Cập nhật phiên bản mới (lặp lại mỗi lần)

**1. Máy bạn:** đẩy code lên GitHub

```bash
git add -A && git commit -m "mô tả thay đổi" && git push origin main
```

**2. VPS:** (nên backup trước nếu thay đổi lớn hoặc có migration)

```bash
cd ~/leadscan && docker compose exec -T db pg_dump -U leadscan leadscan | gzip > ~/backups/truoc_cap_nhat_$(date +\%F_\%H\%M).sql.gz
```

```bash
cd ~/leadscan && git pull && docker compose up -d --build
```

Hoặc gộp 1 lệnh chạy từ máy bạn:

```bash
ssh deploy@IP_VPS "cd ~/leadscan && git pull && docker compose up -d --build"
```

`docker compose up -d --build` chỉ build lại phần thay đổi, tự chạy migration trước khi API khởi động lại, web gián đoạn vài giây.

**3. Nếu bản cập nhật ghi cần so khớp lại** (đổi thuật toán / model embedding): `docker compose exec api python -m app.cli rematch`.

**4. Nếu `.env.example` có biến mới:** thêm biến đó vào `.env` trên VPS rồi chạy lại `docker compose up -d`.

**5. Nếu `deploy/nginx.conf` thay đổi:** copy lại (giữ phần SSL certbot đã thêm — nên sửa tay file trong `/etc/nginx/sites-available/leadscan.conf` cho khớp thay vì ghi đè), rồi `sudo nginx -t && sudo systemctl reload nginx`.

Dọn image cũ cho đỡ đầy ổ (thỉnh thoảng):

```bash
docker image prune -f
```

> **Không sửa code trực tiếp trên VPS** — lần `git pull` sau sẽ xung đột. Mọi thay đổi sửa ở máy bạn rồi push.

---

## Phần 13 — Lệnh vận hành hay dùng

| Việc | Lệnh (chạy trong `~/leadscan`) |
|---|---|
| Xem trạng thái | `docker compose ps` |
| Xem log trực tiếp | `docker compose logs -f api worker web` |
| Khởi động lại 1 dịch vụ | `docker compose restart api` |
| Dừng toàn bộ | `docker compose down` (dữ liệu DB vẫn giữ trong volume) |
| Chạy lại toàn bộ | `docker compose up -d` |
| Tạo / đặt lại mật khẩu admin | `docker compose exec api python -m app.cli create-admin --email ...` |
| Chẩn đoán DB, Redis, email | `docker compose exec api python -m app.cli diagnose` |
| Nhúng embedding mọi phiếu (kể cả nháp), không so khớp | `docker compose exec api python -m app.cli embed` (`--force` nhúng lại tất cả) |
| So khớp lại toàn bộ cơ hội ↔ phiếu tìm | `docker compose exec api python -m app.cli rematch` (thêm `--reembed` để gọi lại Cohere cho tất cả) |
| Nạp tài nguyên mẫu (đủ 6 thể loại) + Báo cáo nhu cầu B2B tháng này vào /tai-nguyen | `bash deploy/nap-tai-nguyen.sh` (lưu nháp; `--dang` để đăng luôn; chạy lại mỗi tháng để ra báo cáo mới) |
| Đăng / cập nhật bài tuyển dụng từ file JSON (khớp theo slug) | `docker compose exec api python -m app.cli import-job data/jobs/truong-phong-kinh-doanh.json` (`--dry-run` để kiểm tra trước) |
| Vào DB bằng psql | `docker compose exec db psql -U leadscan leadscan` |
| Log Nginx | `sudo tail -f /var/log/nginx/error.log` |
| Dung lượng ổ | `df -h` và `docker system df` |

> **Không bao giờ chạy `docker compose down -v`** — `-v` xoá luôn volume, mất toàn bộ dữ liệu DB.

---

## Phần 14 — Xử lý sự cố

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Build `web` bị dừng, log có `Killed` | Thiếu RAM | Tạo swap (3.7) rồi build lại |
| `migrate` exit khác 0, `api` không lên | Sai `POSTGRES_PASSWORD` hoặc lỗi migration | `docker compose logs migrate`. Nếu đã đổi mật khẩu sau lần chạy đầu: đặt lại mật khẩu cũ |
| `docker compose up` báo `Đặt POSTGRES_PASSWORD trong .env` | Chưa điền biến | Điền `POSTGRES_PASSWORD` trong `.env` |
| `port is already allocated` | Cổng 8012/3012 đã bị chiếm | Đổi `API_PORT`/`WEB_PORT` trong `.env` và `upstream` trong Nginx |
| `502 Bad Gateway` | Container `api`/`web` chưa chạy hoặc đang khởi động | `docker compose ps`, xem log; chờ 30 giây sau deploy |
| Certbot báo lỗi xác minh | DNS chưa trỏ về VPS, hoặc cổng 80 bị chặn | `nslookup` tên miền; `sudo ufw status` |
| Đăng nhập admin xong bị đá ra ngay | Truy cập qua HTTP trong khi `COOKIE_SECURE=true` | Truy cập bằng HTTPS (sau Phần 7.2) |
| Gửi form báo lỗi tên miền không hợp lệ | Tên miền chưa có trong `LEADSCAN_ALLOWED_HOSTS` | Thêm vào, `docker compose up -d` |
| Không nhận được email | Resend chưa xác minh tên miền / sai API key | `diagnose`; kiểm tra Phần 9; xem log `worker` |
| `git pull` báo `Permission denied (publickey)` | Deploy key chưa thêm hoặc sai | Làm lại Phần 4.2, thử `ssh -T git@github.com` |

## Phần 15 — Ảnh sự kiện & tìm ảnh bằng khuôn mặt

Tính năng: admin tải ảnh sự kiện lên (Sự kiện → mở sự kiện → nút **Ảnh**, có trên leadscan.net và cả 2 cổng c89 / epc),
khách xem thư viện ở `/su-kien/<slug>/anh` **trên đúng trang của sự kiện** (sự kiện EPC ở epcvn.net…).
Công khai, không cần đăng nhập, miễn phí: xem ảnh, chụp selfie để lọc ảnh có mặt mình, tải ảnh gốc.

Thành phần (docker-compose):

| Container | Việc |
|---|---|
| `face-worker` | Luôn chạy. Celery chỉ nghe queue `faces`: kiểm tra SHA-256, tạo ảnh nhỏ + bản xem trước có watermark (ảnh lên thư viện ngay), rồi — nếu bật — gửi ảnh cho face-svc, lưu vector vào PostgreSQL (pgvector). |
| `face-svc` | Nhận diện khuôn mặt (`face_svc/`, SCRFD + ArcFace, model buffalo_l tải lúc build ~280 MB). Chỉ trong mạng Docker. RAM ~1–2 GB. **Mặc định tắt** (profile `faces`). |

Cần: Cloudflare R2 đã cấu hình (ảnh lưu ở `SUKIEN/anh/`), CORS của bucket cho phép `PUT` từ tên miền admin (cả
c89.leadscan.net / epcvn.net nếu admin cổng tải ảnh).

**Bật nhận diện** (sau khi đã có license, xem dưới) — thêm vào `.env` rồi deploy:

```bash
COMPOSE_PROFILES=faces
LEADSCAN_FACE_SVC_URL=http://face-svc:8100
LEADSCAN_FACE_SVC_TOKEN=<chuỗi ngẫu nhiên>
docker compose up -d --build        # lần đầu build face-svc mất vài phút (tải model)
docker compose logs -f face-svc face-worker
```

Tắt lại: bỏ `COMPOSE_PROFILES=faces`, để trống `LEADSCAN_FACE_SVC_URL`, `docker compose stop face-svc`. Ảnh vẫn ở
thư viện, khách chỉ không tìm được bằng selfie. Ảnh tải lên khi đang tắt: bấm **Nhận diện lại** sau khi bật.

**Nginx:** selfie gửi dạng base64 (~0,5–3 MB) vượt giới hạn 64k của `/api/` → cần khối `location` riêng cho
`/api/events/<slug>/photos/search` trên cả 3 tên miền. Cập nhật file Nginx đang chạy:

```bash
sudo bash deploy/nginx-su-kien.sh                                                        # leadscan.net
sudo bash deploy/nginx-su-kien.sh /etc/nginx/sites-available/leadscan-cong-su-kien.conf  # c89 + epc
```

Quy tắc dữ liệu:
- Đăng ảnh và nhận diện tách riêng: face-svc lỗi → ảnh vẫn lên thư viện, chỉ báo "Lỗi nhận diện" (bấm Nhận diện lại).
- Tệp trên R2 phải khớp SHA-256 trình duyệt khai báo (cơ sở chống trùng), sai → ảnh lỗi, không đăng.
- Vector khuôn mặt chỉ tạo khi thư viện **đang bật** và còn hạn tìm. Tắt thư viện → xoá vector ngay.
  Hạn tìm để trống = ngày kết thúc sự kiện + 30 ngày (`LEADSCAN_FACE_DEFAULT_DAYS`); quá hạn 7 ngày → worker xoá vector.
- Ảnh selfie và vector selfie không lưu (chỉ ghi nhật ký lượt tìm). Giới hạn mỗi IP: 30 lượt tìm/giờ, 300 lượt tải/giờ.

⚠ **License:** model buffalo_l của InsightFace chỉ được dùng cho nghiên cứu phi thương mại (InsightFace Model Zoo).
Trước khi bật cho khách, mua license thương mại của InsightFace (hoặc thay model khác cùng giao diện trong `face_svc/face.py`).

Ngưỡng khớp (`LEADSCAN_FACE_MATCH` 0.45 = chắc chắn, `LEADSCAN_FACE_MAYBE` 0.30 = có thể) nên hiệu chỉnh lại trên ảnh
thật của một sự kiện đầu tiên.

**Sự kiện đăng ở nhiều trang dùng chung ảnh:** sự kiện ở leadscan.net, c89 và epc có **cùng tên** (không phân biệt
hoa thường, khoảng trắng thừa) và **cùng ngày bắt đầu** được gộp thành 1 nhóm, dùng chung 1 bộ ảnh trong 1 thư mục R2
`SUKIEN/anh/<id sự kiện giữ ảnh>/`. Tải ảnh, lấy từ Drive, cài đặt thư viện ở trang nào cũng áp dụng cho cả nhóm.
Khách xem, tìm, tải ảnh trên trang của mình như thường.
- Tự gộp khi tạo / sửa sự kiện, khi mở trang Ảnh, và mỗi 30 phút (kể cả sự kiện tạo từ trước). Hai bên đều đã có ảnh:
  bên nhiều ảnh hơn giữ ảnh, ảnh trùng (cùng tệp) chỉ giữ 1 bản, tệp trên R2 được worker chuyển dần về 1 thư mục.
- Không tự tách khi đổi tên / ngày sau đó. Muốn thư viện riêng: trang Ảnh → **Tách riêng** (thư viện riêng trống,
  ảnh ở lại với các trang kia); bấm **Dùng chung lại** để gộp lại.
- Xoá sự kiện giữ ảnh khi nhóm còn trang khác → ảnh chuyển sang trang còn lại, không bị xoá.

### 15.1. Tải cả thư mục & lấy ảnh từ Google Drive

**Tải thư mục từ máy:** ở thẻ "Tải ảnh lên", bấm **Chọn thư mục** hoặc kéo thả cả thư mục. Lấy mọi ảnh JPG / PNG / WebP,
kể cả thư mục con (bỏ qua tệp ẩn, `.DS_Store`, `Thumbs.db`, tệp không phải ảnh). Thư mục có thư mục con → chọn
**Mỗi thư mục con là một mục ảnh**: thư mục con cấp 1 thành mục (tab) trên thư viện, mục chưa có thì tự tạo (tối đa 50 mục).
Không cần cấu hình gì thêm.

**Dán link Google Drive:** thẻ "Lấy ảnh từ Google Drive" → dán link thư mục → **Kiểm tra** (xem số ảnh, ảnh mới / đã có,
thư mục con — chưa tải gì) → **Lấy ảnh**. Worker `face-worker` tải ảnh về R2 rồi xử lý như ảnh tải từ máy; mỗi lượt
~2 phút rồi tự xếp hàng lượt tiếp (không chiếm worker lâu; worker khởi động lại thì chạy tiếp từ chỗ dở).
**Đồng bộ lại** chỉ lấy ảnh mới (theo mã tệp Drive + SHA-256, ảnh đã tải từ máy cũng không lấy trùng). Ảnh xoá trên Drive
vẫn giữ trên thư viện; không có đồng bộ tự động.

Thư mục phải chia sẻ **"Bất kỳ ai có đường liên kết" → Người xem**, hoặc (khi dùng service account) chia sẻ cho email
của service account với quyền **Người xem** — cách này đọc được cả thư mục riêng tư.

Hai cách đăng nhập Google Drive — **nên dùng service account**:

| | Service account (`LEADSCAN_GDRIVE_SERVICE_ACCOUNT`) | API key (`LEADSCAN_GDRIVE_API_KEY`) |
|---|---|---|
| Tải ảnh | Có đăng nhập, quota riêng — tải hàng nghìn ảnh ổn định | Ẩn danh — Google hay chặn IP VPS sau vài chục ảnh (lỗi "trang chặn truy cập tự động"); hệ thống tự chờ rồi lấy tiếp nhưng rất chậm |
| Thư mục | Công khai, hoặc riêng tư đã chia sẻ cho email service account | Chỉ thư mục công khai |

**Service account** (miễn phí):

1. https://console.cloud.google.com → tạo project (vd `leadscan-anh`), hoặc dùng project đã tạo API key.
2. **APIs & Services → Library** → **Google Drive API** → **Enable**.
3. **IAM & Admin → Service Accounts → Create service account**: đặt tên (vd `anh-su-kien`) → **Create and continue** →
   bỏ qua phần quyền (không cần role nào) → **Done**.
4. Bấm vào service account vừa tạo → tab **Keys → Add key → Create new key → JSON** → trình duyệt tải về 1 tệp `.json`.
   Giữ tệp này như mật khẩu (không gửi qua chat, không đưa lên git).
5. Chép tệp lên VPS (vd `scp anh-su-kien.json root@<VPS>:/root/`), rồi trong thư mục dự án trên VPS ghi vào `.env`
   dưới dạng 1 dòng và xoá tệp gốc:

```bash
echo "LEADSCAN_GDRIVE_SERVICE_ACCOUNT='$(python3 -c 'import json,sys;print(json.dumps(json.load(open(sys.argv[1]))))' /root/anh-su-kien.json)'" >> .env
rm /root/anh-su-kien.json
docker compose up -d api worker face-worker
```

Sau khi bật, thẻ Drive trên trang Ảnh hiện email service account (dạng `...@<project>.iam.gserviceaccount.com`) — thư mục
riêng tư thì chia sẻ cho email này (Người xem). Có service account thì API key không còn được dùng (có thể xoá).

**API key** (cách cũ — chỉ thư mục công khai, dễ bị Google chặn khi tải nhiều):

1. https://console.cloud.google.com → tạo project (vd `leadscan-anh`).
2. **APIs & Services → Library** → tìm **Google Drive API** → **Enable**.
3. **APIs & Services → Credentials → Create credentials → API key**.
4. Mở key vừa tạo → **API restrictions: Restrict key → chỉ chọn Google Drive API**; **Application restrictions:
   IP addresses** → IP công khai của VPS. Lưu.
5. Thêm vào `.env` trên VPS rồi deploy (không cần build lại face-svc):

```bash
LEADSCAN_GDRIVE_API_KEY=<key>
docker compose up -d api worker face-worker
```

Chưa cấu hình cách nào thì thẻ Drive hiện cảnh báo, các phần khác vẫn chạy. Lỗi hay gặp:
- "chưa chia sẻ" / "không có quyền xem" → đổi quyền chia sẻ thư mục (hoặc chia sẻ cho email service account);
- "Google tạm chặn truy cập tự động" → IP VPS bị chặn vì tải ẩn danh bằng API key: hệ thống tự chờ (5 phút → 1 giờ) rồi
  lấy tiếp, ảnh đã lấy vẫn giữ. Chuyển sang service account để hết hẳn;
- "Chủ thư mục đã tắt quyền tải xuống" → trên Drive: Chia sẻ → ⚙ → cho người xem tải xuống, rồi Đồng bộ lại;
- "API key không hợp lệ / chưa bật Google Drive API" (kiểm tra bước 2 và 4);
- ảnh > `LEADSCAN_PHOTO_MAX_MB` (40 MB) bị bỏ qua và liệt kê trong "ảnh lỗi".

## Phần 16 — Trang ghi danh lớp AI cho TLC (tlc.leadscan.net)

Trang `tlc.leadscan.net` chạy chung container `web` + `api` của leadscan.net (không cần container mới):
`/` = lớp đầu tiên, `/van-hanh` = Lớp 1 – AI cho vận hành, `/kinh-doanh` = Lớp 2 – AI cho kinh doanh.
Danh sách ghi danh, số ghế, mở/đóng ghi danh và **toàn bộ chữ trên trang** (ngày học, địa điểm, hạn ghi danh, đầu mối,
lịch học, phòng ban…) sửa ở **leadscan.net/admin → Đào tạo → tab "Lớp AI TLC"** (quyền `training.*`).

1. DNS: thêm bản ghi A `tlc` → IP VPS.
2. Cập nhật code + chạy migration như Phần 12 (tạo bảng `tlc_classes`, `tlc_enrollments`; 2 lớp mặc định tự tạo lần đầu mở trang).
3. Nginx + HTTPS:
   ```bash
   sudo cp deploy/nginx-tlc.conf /etc/nginx/sites-available/leadscan-tlc.conf
   sudo ln -s /etc/nginx/sites-available/leadscan-tlc.conf /etc/nginx/sites-enabled/leadscan-tlc.conf
   sudo nginx -t && sudo systemctl reload nginx
   sudo certbot --nginx -d tlc.leadscan.net
   ```
4. (Tuỳ chọn) thêm `tlc.leadscan.net` vào `LEADSCAN_ALLOWED_HOSTS` trong `.env` cho đồng bộ với `.env.example`. Form ghi danh
   gửi cùng tên miền nên không bắt buộc.
