# Thư viện tài nguyên tri thức LeadScan (`/tai-nguyen`) — kế hoạch xây dựng

> Bản 2 — 09/12/2026. Thay bản 1: **bỏ dịch vụ chuyển giọng nói thành chữ**; phần thành viên **chỉ còn 2 việc:
> đăng nhập để tải tệp, và mở khoá tài liệu bằng điểm**. Bỏ lưu / ghi chú / tiến độ / đánh giá / điểm thưởng.
>
> Tham chiếu: founderpath.com/resources (431 tài liệu) và founderpath.com/free-tools (43 công cụ).
> Bám theo trang Mô hình (`/gioi-thieu/mo-hinh`): tuyến 5 *Học viện*, tuyến 6 *Phòng thí nghiệm AI*, tuyến 7 *Cẩm nang B2B*,
> tuyến 8 *Chỉ số nhu cầu mua B2B*, và quy tắc "mỗi nội dung một CTA".

---

## 0. Tóm tắt một trang

- **Là gì**: thư viện công khai gồm video phỏng vấn, slide webinar/sự kiện, mẫu tài liệu, báo cáo, cẩm nang, khoá học. Mỗi tài liệu có
  trang chi tiết kiểu Founderpath: tóm tắt, ý chính gắn mốc giây / số slide, các bài học, con số đáng nhớ, "khi nào không áp dụng".
  Kèm 8 công cụ miễn phí ở `/cong-cu`.
- **Ai dùng được gì**:
  - Ai cũng **xem** được (tốt cho SEO và phễu).
  - **Tải tệp** (slide, mẫu, báo cáo, xuất kết quả công cụ) → cần **đăng nhập** (tài khoản LeadScan bất kỳ, miễn phí).
  - Tài liệu **trả điểm** → xem trước một phần; **mở khoá bằng điểm** trong ví doanh nghiệp để xem toàn bộ và tải.
- **Xây gì**: 21 service, ~17 bảng mới, 1 cột mới ở sổ cái ví, trang công khai + trang quản trị + 1 thẻ trong cổng thành viên.
- **Bao lâu**: 6 mốc, khoảng **8 tuần**.
- **Không xây**: chuyển giọng nói thành chữ, lưu / ghi chú / tiến độ / đánh giá, điểm thưởng, bài đăng của thành viên.

---

## 1. Phạm vi

### Trong phạm vi
1. Thư viện `/tai-nguyen`: danh sách, tìm, lọc, chủ đề, diễn giả, mục lục.
2. Trang chi tiết tài liệu + trình xem video / slide.
3. AI soạn nội dung trang chi tiết từ **phụ đề tải lên**, chữ trong slide, hoặc bài viết — luôn qua người duyệt.
4. Đăng nhập để tải tệp.
5. Mở khoá tài liệu bằng điểm.
6. Hỏi AI trên tài liệu.
7. 8 công cụ miễn phí.
8. Đo lường: tài liệu nào dẫn tới đăng ký, tải, mở khoá, mua phiếu.
9. Quản trị + công cụ MCP quản trị.
10. Bản tin tuần "Chợ cơ hội thứ Hai" (mốc cuối, có thể dời).

### Ngoài phạm vi (để sau, không làm trong 8 tuần)
| Việc | Lý do |
|---|---|
| Chuyển giọng nói thành chữ (whisper / dịch vụ ngoài) | Dùng phụ đề YouTube Studio tải về; xem lại khi số video tăng hẳn |
| Lưu, ghi chú, tiến độ xem, đánh giá, trang "Thư viện của tôi" | Không cần cho bản đầu |
| Điểm thưởng khi học / đánh giá | Chờ Cổng 1 (ý kiến luật sư) và tách điểm thưởng khỏi điểm nạp trong ví |
| Lưu kết quả công cụ | Chỉ giữ "tải kết quả" (cần đăng nhập) |
| Thành viên tự đăng case study / công cụ | Cần giấy phép mạng xã hội (Cổng 2) |
| Chia doanh thu mở khoá cho diễn giả / tác giả | Thiết kế sau khi có số liệu bán |

---

## 2. Founderpath → LeadScan

| Thành phần | Founderpath | LeadScan |
|---|---|---|
| Trang thư viện | "All resources" + số đếm, Thẻ / Danh sách, "Founder lessons by topic", trang sitemap | `/tai-nguyen`, thêm ô tìm và bộ lọc hiện rõ (Founderpath không có) |
| Định dạng | Presentation, Conversation, Video | Video show, Slide, Mẫu, Báo cáo, Cẩm nang, Khoá học |
| Thẻ tài liệu | Ảnh, định dạng, logo công ty, hạng doanh thu, tag kỹ năng, tiêu đề có con số, mô tả 1 dòng, diễn giả | Giữ nguyên; hạng doanh thu theo VNĐ lấy từ phân hệ làm giàu theo MST; thêm nhãn **"49.000 điểm"** nếu trả điểm |
| Trang chi tiết | Tóm tắt, takeaways gắn mốc, mind map, playbook N bài học, By the numbers, Where this may not work, liên quan, tệp, diễn giả, 1 CTA | Giữ nguyên bố cục; phần trả điểm bị che sau bài học thứ N |
| Chặn | Xem tự do; tải slide cần tài khoản | Xem tự do; tải cần đăng nhập; thêm mức **trả điểm** |
| Ask AI | Mở sẵn câu hỏi trên ChatGPT / Claude… | Hỏi AI ngay trên trang (trả lời từ nội dung tài liệu, có trích mốc) + link mở sẵn sang ChatGPT / Claude / Gemini |
| Free tools | 43 công cụ, không cần đăng ký | 8 công cụ, không cần đăng ký; tải kết quả cần đăng nhập |
| Banner | Webinar sắp tới, đếm ngược | Sự kiện sắp tới từ `/su-kien` |

Không học theo: đổi tên chương trình nhiều lần, số liệu lệch giữa các trang, bài không ghi tác giả.

---

## 3. Quy tắc truy cập

Mỗi tài liệu có **1 trong 2 chế độ**, chọn trong trang quản trị:

| | **Miễn phí** | **Trả điểm** (giá do admin đặt) |
|---|---|---|
| Thẻ, tiêu đề, tóm tắt, ý chính | Ai cũng xem | Ai cũng xem |
| Bài học trong playbook | Ai cũng xem hết | Xem trước N bài đầu (mặc định 1), còn lại che |
| Con số đáng nhớ, "khi nào không áp dụng" | Ai cũng xem | Sau khi mở khoá |
| Video | Ai cũng xem | Ai cũng xem (video nằm trên YouTube, không che được) — phần che là playbook và tệp |
| Slide trên trang | Ai cũng xem hết | Xem trước N slide đầu (mặc định 5) |
| Phụ đề / bản ghi lời | Ai cũng xem | Sau khi mở khoá |
| **Tải tệp** | **Cần đăng nhập** | **Cần mở khoá** (đã mở thì đương nhiên đã đăng nhập) |
| Hỏi AI | Trả lời từ toàn bộ nội dung | Chưa mở: chỉ trả lời từ phần công khai. Đã mở: toàn bộ |

Phần bị che **không gửi xuống trình duyệt** (máy chủ cắt trước khi trả API), không phải che bằng CSS.

### Ai mở khoá được
- Cần **hồ sơ thành viên doanh nghiệp** (`MemberUser`) và **phí thành viên còn hạn** — cùng điều kiện như mua phiếu (`catalog.membership_active`).
  Điểm chỉ có được qua phí thành viên / nạp điểm nên giữ một luật cho mọi việc tiêu điểm.
- Mở khoá theo **doanh nghiệp**: mọi tài khoản cùng doanh nghiệp đều dùng được.
- Đăng nhập bằng tài khoản không có hồ sơ thành viên (vd chỉ là đối tác, hoặc tài khoản cổng sự kiện) → được **tải tài liệu miễn phí**,
  bấm mở khoá thì dẫn sang đăng ký thành viên.

---

## 4. Luồng người dùng

### 4.1 Tải tệp (tài liệu miễn phí)
1. Bấm **Tải slide (PDF, 4,2 MB)**.
2. Chưa đăng nhập → hộp *Đăng nhập / Tạo tài khoản* (dùng lại hộp ở trang cơ hội công khai), có Google.
3. Xong → quay về đúng trang với `?tai=<mã tệp>` → tự tải (giống `?mua=1` ở `/co-hoi`).
4. Máy chủ: kiểm phiên → kiểm giới hạn lượt tải / ngày → ghi `resource_downloads` → trả link R2 ký sẵn sống 5 phút.
5. Tuỳ chọn: PDF được đóng dấu email người tải + ngày ở chân trang.

### 4.2 Mở khoá bằng điểm
1. Trang chi tiết hiện khung: *"Mở khoá toàn bộ 7 bài học, 108 slide và tệp tải về — 49.000 điểm"*.
2. Chưa đăng nhập → đăng nhập / tạo tài khoản → quay lại `?mo=1`.
3. Không có hồ sơ thành viên hoặc hết hạn → nút *Trở thành thành viên* (89.000đ → 89.000 điểm).
4. Đủ điều kiện → hộp xác nhận: giá, số dư hiện tại, số dư sau khi mở.
5. Máy chủ (1 transaction): khoá dòng doanh nghiệp → kiểm đã mở chưa → kiểm số dư → tạo `resource_unlocks` → `wallet.post(-giá, "resource")`
   → ghi `Activity` → commit. Hai lần bấm cùng lúc: ràng buộc duy nhất (tài liệu, doanh nghiệp) chặn trừ 2 lần.
6. Trang tải lại, hiện toàn bộ. Lịch sử ví hiện *"Mở khoá tài liệu: <tiêu đề>"*.
7. Thẻ **Tài liệu đã mở khoá** trong `/thanh-vien` liệt kê để quay lại.

Quy tắc thêm:
- Giá lưu lại lúc mở; admin đổi giá sau đó không ảnh hưởng.
- Tài liệu bị ẩn sau khi đã mở: doanh nghiệp đã mở vẫn xem được qua thẻ "Tài liệu đã mở khoá".
- Hoàn điểm: chỉ admin có quyền `resources.refund`, nhập lý do; sổ cái ghi `refund`, quyền xem bị thu lại.
- Không xuất hoá đơn khi tiêu điểm (hoá đơn đã xuất lúc nạp) — xác nhận lại với kế toán (mục "Lưu ý kế toán" trên trang Mô hình).

### 4.3 Hỏi AI
Ô hỏi trên trang chi tiết → máy chủ lấy các đoạn liên quan **trong phần người hỏi được xem** → trả lời kèm nguồn (*"phút 03:12"*, *"slide 14"*),
bấm vào nhảy tới đúng chỗ. Khách chưa đăng nhập: 3 câu / ngày / IP; đã đăng nhập: 20 câu / ngày. Hết lượt → link mở sẵn câu hỏi sang ChatGPT / Claude.

### 4.4 Công cụ miễn phí
Dùng ngay, không đăng nhập; tính ở trình duyệt. **Tải kết quả** (PDF / Excel) → cần đăng nhập. Cuối mỗi công cụ 1 CTA dẫn sang tầng kế tiếp
(vd công cụ ROI → xem cơ hội cùng ngành ở `/co-hoi`).

### 4.5 Admin đăng 1 tài liệu
1. *Thêm tài liệu* → chọn định dạng → dán link YouTube và/hoặc tải PDF slide, tệp mẫu.
2. Video: tải phụ đề `.srt` / `.vtt` (tải từ YouTube Studio) hoặc dán chữ. Slide: máy chủ tự bóc chữ.
3. Gắn diễn giả, công ty (MST), thẻ kỹ năng, ngành, chế độ truy cập, giá.
4. Bấm **AI soạn** → 1–3 phút sau có bản nháp playbook → vào **hàng chờ duyệt**, cờ đỏ ở trích dẫn không khớp bản gốc.
5. Người duyệt sửa / duyệt → **Đăng** hoặc hẹn giờ.

---

## 5. Kiến trúc

```
Next.js (web/app/tai-nguyen, /cong-cu, /admin/tai-nguyen, thẻ trong /thanh-vien)
   │  render phía máy chủ cho SEO; gọi /api/...
   ▼
FastAPI
   routes/resources.py         công khai: danh sách, chi tiết, tải, mở khoá, hỏi AI, ghi sự kiện
   routes/admin_resources.py   quản trị
   routes/tools.py             công cụ
   routes/newsletter.py        bản tin
   routes/admin_mcp.py         + công cụ *_resource
   │
   ├─ app/resources/  (phân hệ mới, như app/enrich/)
   │     catalog · taxonomy · people · revisions · sources · files · slides · captions · redact · chunks
   │     ai_playbook · search · recommend · ask · access · unlock · downloads · analytics · digest
   ├─ dùng lại: accounts (phiên), member_auth, services/wallet, services/catalog.membership_active,
   │           services/storage (R2), app/ai.py, services/embedding.py, assistant/engine.py, app/enrich (MST)
   ▼
PostgreSQL + pgvector · Redis · Celery worker/beat · Cloudflare R2
```

---

## 6. Danh sách service (21)

Mỗi service là 1 file trong `backend/app/resources/`. Cột "Dùng lại" là phần đã có trong hệ thống.

### A. Nội dung lõi
| # | Service | Trách nhiệm | Dùng lại |
|---|---|---|---|
| 1 | `catalog.py` | Thêm / sửa / ẩn tài liệu; slug cố định; trạng thái *nháp → chờ duyệt → đã đăng → ẩn*; hẹn giờ đăng; nổi bật; thứ tự; xoá vĩnh viễn chỉ khi chưa ai mở khoá | Mẫu `articles.py` |
| 2 | `taxonomy.py` | Thẻ theo loại: kỹ năng, ngành, khu vực, định dạng, chuỗi chương trình, hạng doanh thu; đếm tài liệu mỗi thẻ; nhóm "Bài học theo chủ đề" | `lib/industries.ts`, `lib/areas.ts` |
| 3 | `people.py` | Diễn giả (ảnh, chức danh, tiểu sử, LinkedIn); gắn công ty theo MST → tự lấy tên, logo, ngành, hạng doanh thu | `app/enrich` |
| 4 | `revisions.py` | Lưu bản trước mỗi lần sửa, xem / khôi phục, giữ 30 bản | Mẫu `SitePageRevision` |
| 5 | `sources.py` | Đưa bài Cẩm nang, Đào tạo, sự kiện đã diễn ra vào thư viện bằng liên kết (`article_id` / `event_id`), không chuyển dữ liệu, không đổi link cũ | `Article`, `models_events` |

### B. Tệp & xử lý nội dung
| # | Service | Trách nhiệm | Dùng lại |
|---|---|---|---|
| 6 | `files.py` | Tải PDF / PPTX / DOCX / XLSX / ảnh lên R2 `RESOURCES/<năm-tháng>/<uuid>/<tên>`; kiểm đuôi + chữ ký đầu tệp + dung lượng; video = nhúng YouTube | `services/storage.py` |
| 7 | `slides.py` | PDF → ảnh từng slide (ảnh xem + ảnh nhỏ) + chữ từng slide; PPTX → nhờ admin xuất PDF (không cài LibreOffice) | PyMuPDF (thêm mới) |
| 8 | `captions.py` | Nhận `.srt` / `.vtt` / chữ dán tay → các đoạn có mốc giây; kiểm định dạng, gộp dòng ngắn | — |
| 9 | `redact.py` | Che SĐT, email, MST cá nhân, số tài khoản trong phụ đề và chữ slide trước khi đăng và trước khi gửi AI | Biểu thức đang dùng ở `partner_submissions` |
| 10 | `chunks.py` | Cắt phụ đề / slide / bài viết thành đoạn ~400 chữ, giữ mốc (giây / slide / mục), tính embedding, đánh dấu đoạn nào thuộc phần công khai | `services/embedding.py` |
| 11 | `ai_playbook.py` | Từ các đoạn → JSON: tóm tắt, ý chính (gắn mốc), N bài học (bước, trích dẫn, cách áp dụng), con số đáng nhớ, khi nào không áp dụng, gợi ý thẻ, gợi ý tiêu đề có con số, mind map. **Kiểm trích dẫn**: mỗi trích dẫn phải tìm thấy trong đoạn gốc, con số phải xuất hiện trong bản gốc — không khớp thì gắn cờ. Luôn vào hàng chờ duyệt | `app/ai.py` (JSON theo schema) |

### C. Tìm kiếm & gợi ý
| # | Service | Trách nhiệm | Dùng lại |
|---|---|---|---|
| 12 | `search.py` | Tìm theo từ khoá (Postgres `tsvector`, bỏ dấu) + theo nghĩa (pgvector), trộn điểm; lọc theo thẻ; trả số đếm từng bộ lọc; sắp xếp mới nhất / xem nhiều | `matching.py` (cách gọi pgvector) |
| 13 | `recommend.py` | "Học tiếp kỹ năng này" (cùng thẻ, khác diễn giả), "Thêm từ diễn giả", "**Cơ hội cùng ngành**" (lấy từ cơ hội công khai `/co-hoi` — không cần đăng nhập) | `public_opportunities.py` |
| 14 | `ask.py` | Hỏi AI: lấy đoạn liên quan trong phần người hỏi được xem → trả lời có nguồn; giới hạn lượt theo IP / tài khoản; ghi log câu hỏi | `assistant/engine.py`, `RateHit` |

### D. Truy cập (phần thành viên)
| # | Service | Trách nhiệm | Dùng lại |
|---|---|---|---|
| 15 | `access.py` | Một chỗ quyết định ai thấy gì (bảng mục 3): cắt playbook / slide / phụ đề theo chế độ và trạng thái mở khoá trước khi trả API | `accounts.session_user`, `member_auth` |
| 16 | `downloads.py` | Kiểm đăng nhập (và mở khoá nếu trả điểm) → kiểm lượt tải / ngày → ghi log → link R2 ký 5 phút; tuỳ chọn đóng dấu email vào PDF | `storage.py`, PyMuPDF |
| 17 | `unlock.py` | Mở khoá bằng điểm (luồng 4.2); hoàn điểm bởi admin; danh sách tài liệu đã mở của doanh nghiệp | `wallet.lock_company`, `wallet.post`, `catalog.membership_active` |

### E. Công cụ, đo lường, phân phối
| # | Service | Trách nhiệm | Dùng lại |
|---|---|---|---|
| 18 | `tools` (`routes/tools.py` + `web/app/cong-cu`) | Danh mục công cụ; tính ở trình duyệt; xuất PDF / Excel cần đăng nhập; công cụ AI viết email gọi máy chủ (giới hạn lượt) | `lib/business-lookup.ts`, `app/ai.py` |
| 19 | `analytics.py` | Ghi sự kiện: xem, phát video, tải, bấm mở khoá, mở khoá xong, hỏi AI, bấm CTA, đăng ký sau khi xem (gắn UTM + tài liệu dẫn tới); gộp theo ngày; bảng xếp hạng tài liệu theo đăng ký / mở khoá / mua phiếu | `components/Analytics.tsx` |
| 20 | `digest.py` | Bản tin tuần: tự ghép 5 cơ hội + 1 tài liệu + sự kiện tuần + công cụ tuần thành bản nháp; người duyệt bấm gửi; đăng ký / huỷ bằng email | `services/notify.py` (Resend), `mail_layout.py` |
| 21 | SEO (`web/lib/seo.ts`) | JSON-LD `VideoObject` (có mốc chương), `Article`, `LearningResource`, `BreadcrumbList`; sitemap; ảnh xem trước riêng; canonical; phần trả điểm đánh dấu `isAccessibleForFree=false` | `seo.ts`, ảnh xem trước (commit `117b2c1`) |

Thêm: **Quản trị + MCP** (mục 10) — không tính là service riêng vì chỉ gọi các service trên.

---

## 7. Bố cục trang

### `/tai-nguyen`
1. Banner sự kiện sắp tới (đếm ngược) — ẩn nếu không có.
2. Tiêu đề "Thư viện tài nguyên" + **Tất cả tài liệu (N)** + chuyển Thẻ / Danh sách.
3. Ô tìm + bộ lọc: Kỹ năng · Ngành · Định dạng · Quy mô doanh nghiệp · Miễn phí / Trả điểm. Lọc lưu trên URL (`?ky-nang=ban-cho-fdi`) để chia sẻ được.
4. Lưới thẻ (24 / trang, "Xem thêm").
5. **Bài học theo chủ đề**: 4–6 nhóm, mỗi nhóm 5–8 tiêu đề hành động.
6. 1 CTA cuối trang (tầng 2 → 3: tạo tài khoản để tải tài liệu).

**Thẻ**: ảnh · định dạng (+ thời lượng / số slide) · logo + tên công ty + hạng doanh thu · thẻ kỹ năng · tiêu đề · mô tả 1 dòng · ảnh + tên diễn giả · nhãn giá nếu trả điểm.

### `/tai-nguyen/[slug]`
1. "← Thư viện" · nút **Hỏi AI** · **Chia sẻ**.
2. Định dạng, tiêu đề, mô tả, diễn giả, công ty.
3. Video nhúng hoặc slide xem trước.
4. **Tóm tắt** + **Ý chính** (bấm mốc → video / slide nhảy tới). Ghi chú: *"Tóm tắt của LeadScan, đối chiếu với bản ghi"*.
5. **Sơ đồ ý** (mind map).
6. **Playbook: N bài học** — mỗi bài: tiêu đề, đoạn giải thích, các bước, trích dẫn có nguồn, *Cách áp dụng · gợi ý của LeadScan*.
   Trả điểm: sau bài thứ N là **khung mở khoá**.
7. **Con số đáng nhớ** (bảng: con số, nghĩa, mốc).
8. **Khi nào không áp dụng**.
9. **Tệp tải về** (nút tải; khoá nếu chưa đăng nhập / chưa mở).
10. **Học tiếp kỹ năng này** (4–6 tài liệu) · **Cơ hội cùng ngành** (3 phiếu công khai).
11. Diễn giả: tiểu sử, công ty, LinkedIn · "Thêm từ diễn giả".
12. 1 CTA.

### Trang khác
| Đường dẫn | Nội dung |
|---|---|
| `/tai-nguyen/[slug]/xem` | Trình xem lớn: video hoặc slide + phụ đề chạy theo (phần được xem) |
| `/tai-nguyen/chu-de/[slug]` | Trang chủ đề: mô tả, tài liệu, công cụ liên quan |
| `/tai-nguyen/dien-gia/[slug]` | Hồ sơ diễn giả |
| `/tai-nguyen/muc-luc` | Toàn bộ tài liệu theo chủ đề (SEO, giống `/resources/sitemap`) |
| `/cong-cu`, `/cong-cu/[slug]` | Công cụ miễn phí, nhóm theo chủ đề, thuật ngữ, câu hỏi thường gặp |
| `/thanh-vien` → thẻ **Tài liệu đã mở khoá** | Danh sách tài liệu doanh nghiệp đã mở, ngày mở, điểm đã trả |
| Header | Mục **Tài nguyên**: Thư viện · Công cụ miễn phí · Cẩm nang |

---

## 8. Mô hình dữ liệu (1 migration Alembic)

```
resources
  id, slug* (cố định), kind (video|slides|template|report|guide|course), status (draft|review|published|hidden),
  title, seo_title, subtitle, summary, cover_image,
  youtube_id, duration_sec, slide_count,
  article_id? → articles, event_id? → events, series_tag_id?,
  company_mst, company_name, revenue_band,
  access (free|points), price_points, preview_lessons (mặc định 1), preview_slides (mặc định 5),
  is_featured, sort_order, published_at, created_by_id, created_at, updated_at,
  search_tsv (Postgres, cập nhật khi lưu), embedding (1024, deferred)

resource_tags          id, kind (skill|industry|area|format|series|band), slug*, name, description, sort_order, is_active
resource_tag_links     resource_id, tag_id                                    (khoá chính kép)
resource_people        id, slug*, name, title, photo, bio, linkedin, company_mst, company_name
resource_person_links  resource_id, person_id, role (speaker|host|author), sort_order
resource_assets        id, resource_id, kind (slides_pdf|file|image), r2_key, filename, mime, size, pages,
                       downloadable (bool), sort_order, created_at
resource_slides        id, resource_id, page_no, image_key, thumb_key, text
resource_captions      id, resource_id, source (srt|vtt|text), segments (JSON: [{start, end, text}]), redacted_at
resource_chunks        id, resource_id, ord, anchor_kind (sec|slide|heading), anchor, text, is_public, embedding
resource_playbooks     id, resource_id, version, data (JSON), status (draft|approved|rejected),
                       flags (JSON: trích dẫn / con số không khớp), model, provider, tokens, reviewer_id, reviewed_at, created_at
resource_revisions     id, resource_id, content (JSON trước khi lưu), note, actor_id, created_at

resource_unlocks       id, resource_id, company_id, member_user_id, price, refunded_at, refund_note, refunded_by_id, created_at
                       UNIQUE (resource_id, company_id)
resource_downloads     id, asset_id, user_id, ip, created_at                     (đếm lượt / ngày, thống kê)

resource_events        id, resource_id?, tool_slug?, user_id?, anon_id, kind, meta (JSON), utm (JSON), created_at   (dọn sau 180 ngày)
resource_daily_stats   resource_id, day, views, plays, downloads, unlock_clicks, unlocks, asks, cta_clicks, signups, opp_purchases

tools                  id, slug*, name, category, description, faq (JSON), is_active, sort_order
newsletter_subscribers id, email*, user_id?, status (active|unsubscribed), source, token, created_at, updated_at
digest_issues          id, week, content (JSON), status (draft|sent), sent_at, recipients, opens, clicks

Sửa bảng cũ:
wallet_transactions    + resource_unlock_id? → resource_unlocks   (kind mới: "resource"; hoàn điểm dùng kind "refund" có sẵn)
```

Hoàn điểm: không xoá `resource_unlocks`, chỉ đặt `refunded_at` (sổ cái không sửa / xoá). Còn quyền xem khi `refunded_at` trống.

---

## 9. API

### Công khai (`routes/resources.py`)
| Method | Đường dẫn | Ghi chú |
|---|---|---|
| GET | `/api/resources` | `q, skill, industry, kind, band, access, sort, page` → danh sách + facets |
| GET | `/api/resources/topics` | Bài học theo chủ đề |
| GET | `/api/resources/tags` | Danh sách thẻ + số đếm |
| GET | `/api/resources/{slug}` | Chi tiết đã cắt theo quyền; có `locked`, `unlocked`, `price_points`, `can_unlock` + lý do |
| GET | `/api/resources/{slug}/captions` | Phụ đề (phần được xem) |
| GET | `/api/resources/people/{slug}` | Diễn giả + tài liệu |
| POST | `/api/resources/{slug}/download/{asset_id}` | Cần đăng nhập → `{url}` ký 5 phút |
| POST | `/api/resources/{slug}/unlock` | Cần thành viên còn hạn → trừ điểm |
| POST | `/api/resources/{slug}/ask` | Hỏi AI, giới hạn lượt |
| POST | `/api/resources/track` | Ghi sự kiện (beacon, không cần đăng nhập) |
| GET | `/api/tools`, `/api/tools/{slug}` | Công cụ |
| POST | `/api/tools/{slug}/export` | Cần đăng nhập → tệp PDF / Excel |
| POST | `/api/tools/email-writer` | AI viết email chào hàng, giới hạn lượt |
| POST | `/api/newsletter/subscribe` · GET `/api/newsletter/unsubscribe/{token}` | Chống spam như form tuyển dụng |

### Thành viên
| GET | `/api/member/resources/unlocked` | Tài liệu doanh nghiệp đã mở khoá |
|---|---|---|

### Quản trị (`routes/admin_resources.py`, mọi route gắn `require_perm`)
| Việc | Đường dẫn | Quyền |
|---|---|---|
| Danh sách / chi tiết / tạo / sửa / ẩn / xoá | `/api/admin/resources[/{id}]` | `resources.view / edit / delete` |
| Đăng / hẹn giờ / gỡ | `/api/admin/resources/{id}/publish` | `resources.publish` |
| Tải tệp, xoá tệp, sắp xếp | `/api/admin/resources/{id}/assets` | `resources.edit` |
| Tải phụ đề | `/api/admin/resources/{id}/captions` | `resources.edit` |
| Xử lý lại slide | `/api/admin/resources/{id}/reprocess` | `resources.edit` |
| AI soạn | `/api/admin/resources/{id}/generate` | `resources.edit` |
| Duyệt / từ chối playbook | `/api/admin/resources/{id}/playbooks/{v}` | `resources.publish` |
| Lịch sử bản, khôi phục | `/api/admin/resources/{id}/revisions` | `resources.edit` |
| Thẻ, diễn giả | `/api/admin/resource-tags`, `/api/admin/resource-people` | `resources.edit` |
| Mở khoá: danh sách, hoàn điểm | `/api/admin/resource-unlocks`, `…/{id}/refund` | `resources.view`, `resources.refund` |
| Thống kê | `/api/admin/resources/stats` | `resources.view` |
| Công cụ | `/api/admin/tools` | `tools.edit` |
| Bản tin | `/api/admin/digest` | `newsletter.send` |

---

## 10. Quản trị (`/admin/tai-nguyen`)

| Trang | Nội dung |
|---|---|
| Danh sách | Tìm, lọc trạng thái / định dạng / chế độ; cột lượt xem, lượt tải, số lần mở khoá, điểm thu được |
| Soạn tài liệu | Thông tin chung · Tệp & slide · Phụ đề · Diễn giả & công ty · Thẻ · Truy cập & giá · SEO · Lịch sử bản; xem trước như khách / như người đã mở khoá |
| Hàng chờ duyệt | Playbook AI soạn: bản gốc bên trái, bản AI bên phải, cờ đỏ ở chỗ không khớp; sửa trực tiếp; Duyệt / Từ chối / Soạn lại |
| Thẻ & chủ đề | Thêm / ẩn / sắp xếp; chọn thẻ hiện ở "Bài học theo chủ đề" |
| Diễn giả | Hồ sơ, gắn MST |
| Mở khoá | Danh sách theo ngày / tài liệu / doanh nghiệp; hoàn điểm có lý do |
| Thống kê | Phễu theo tài liệu: xem → tải → đăng ký → mở khoá → mua phiếu |
| Công cụ · Bản tin | Bật / tắt công cụ; soạn, xem trước, gửi bản tin |

**Nhập hàng loạt**: `uv run python -m app.cli import-resources <file|thư mục>` (JSON, khớp theo slug, mặc định nháp — như `import-articles`).

**MCP quản trị** (thêm vào `admin_mcp.py`): `list_resources`, `get_resource`, `create_resource`, `update_resource`, `delete_resource` (mặc định ẩn),
`generate_playbook`, `list_resource_tags`. Theo đúng quy ước hiện có: create mặc định nháp, xin xác nhận trước khi ghi, ghi log.

---

## 11. Phần sửa trên hệ thống đang có

| Chỗ | Sửa |
|---|---|
| `models.WalletTransaction` | Thêm cột `resource_unlock_id` |
| Lịch sử ví (cổng thành viên + admin) | Hiện dòng "Mở khoá tài liệu" có link |
| `/thanh-vien` | Thêm thẻ "Tài liệu đã mở khoá" |
| Hộp đăng nhập ở `/co-hoi` | Tách thành component dùng chung, hỗ trợ `?tai=` và `?mo=` |
| Header / footer | Mục Tài nguyên |
| `permissions.py` | `resources.view / edit / publish / delete / refund`, `tools.edit`, `newsletter.send`; migration cấp `resources.view` cho vai trò "Nhân viên" |
| `web/app/sitemap.ts`, `seo.ts` | Thêm trang tài liệu, chủ đề, diễn giả, công cụ |
| Trang sự kiện đã diễn ra (admin) | Nút "Tạo tài liệu từ sự kiện này" |
| `assistant/tools.py` | Công cụ `search_library` cho trợ lý chung |
| `pyproject.toml` | Thêm `pymupdf` |

---

## 12. Việc nền (Celery)

| Tác vụ | Khi nào |
|---|---|
| `leadscan.resource_process_slides` | Sau khi tải PDF slide |
| `leadscan.resource_process_captions` | Sau khi tải phụ đề (tách đoạn + che dữ liệu nhạy cảm) |
| `leadscan.resource_generate` | Admin bấm AI soạn |
| `leadscan.resource_embed` | Sau khi duyệt playbook / sửa nội dung |
| `leadscan.resource_publish_due` | Mỗi 5 phút (đăng theo giờ hẹn, làm mới cache trang) |
| `leadscan.resource_stats_rollup` | Mỗi giờ |
| `leadscan.resource_events_purge` | Mỗi ngày (xoá sự kiện > 180 ngày) |
| `leadscan.weekly_digest_draft` | 7h sáng thứ Hai |

Không cần hàng đợi hay container mới.

---

## 13. Cấu hình (`.env`)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `LEADSCAN_RESOURCE_MAX_UPLOAD_MB` | 100 | Dung lượng tệp tối đa |
| `LEADSCAN_RESOURCE_URL_TTL` | 300 | Link tải sống bao nhiêu giây |
| `LEADSCAN_RESOURCE_DOWNLOADS_PER_DAY` | 30 | Lượt tải / tài khoản / ngày |
| `LEADSCAN_RESOURCE_WATERMARK` | true | Đóng dấu email vào PDF tải về |
| `LEADSCAN_RESOURCE_ASK_PER_IP_DAY` | 3 | Hỏi AI khi chưa đăng nhập |
| `LEADSCAN_RESOURCE_ASK_PER_USER_DAY` | 20 | Hỏi AI khi đã đăng nhập |
| `LEADSCAN_RESOURCE_DEFAULT_PRICE` | 49000 | Giá gợi ý khi chọn "Trả điểm" |
| `LEADSCAN_EMBED_PROVIDER` / khoá | — | Xem rủi ro 1 |

---

## 14. Bảo mật & chống lạm dụng

- Phần trả điểm cắt ở máy chủ; API chi tiết không bao giờ trả nội dung bị khoá.
- Tệp trong bucket R2 riêng tư; chỉ phát link ký ngắn hạn sau khi kiểm quyền; không có link cố định.
- Giới hạn lượt tải / ngày; đóng dấu email vào PDF để truy được nguồn nếu bị phát tán.
- Mở khoá: khoá dòng doanh nghiệp + ràng buộc duy nhất → không trừ điểm 2 lần.
- Hỏi AI: giới hạn theo IP / tài khoản; nội dung tài liệu và câu hỏi là DỮ LIỆU trong prompt (chống chèn lệnh, như trợ lý hiện có).
- Tải lên: kiểm chữ ký đầu tệp, không nhận tệp chạy được; PDF xử lý trong worker.
- Che SĐT / email / MST cá nhân trước khi đăng và trước khi gửi AI. Gửi chữ sang Cohere / DeepSeek là chuyển dữ liệu ra nước ngoài → chỉ gửi bản đã che.
- Mỗi tài liệu có ô "Đã có đồng ý của diễn giả" + tệp giấy đồng ý; không đăng được nếu chưa tích.

---

## 15. SEO

- Trang chi tiết render phía máy chủ, có đủ tóm tắt + ý chính + bài học công khai.
- JSON-LD: `VideoObject` (có `hasPart` theo mốc), `Article` / `LearningResource`, `BreadcrumbList`, `Person` cho diễn giả.
  Tài liệu trả điểm: `isAccessibleForFree: false` + `hasPart.cssSelector` trỏ vùng bị khoá (đúng hướng dẫn nội dung trả phí của Google).
- Tiêu đề có con số theo mẫu trang Mô hình: *"[Nhà máy / ngành] cần [hàng hoá] [số lượng] / tháng — [điểm đặc biệt]"*.
- Trang chủ đề và mục lục để Google đi hết thư viện; sitemap tự cập nhật.
- Ảnh xem trước khi chia sẻ link: tự tạo từ ảnh bìa + tiêu đề + logo công ty.

---

## 16. Đo lường & KPI

| Chỉ số | Nguồn |
|---|---|
| Lượt xem thư viện / tháng; tài liệu xem nhiều | `resource_events` |
| % khách xem → **tạo tài khoản để tải** | sự kiện `signup` gắn tài liệu dẫn tới |
| Số lần mở khoá, điểm tiêu cho tài liệu / tháng | `resource_unlocks` |
| % xem khung mở khoá → mở khoá | `unlock_click` / `unlock` |
| Tài liệu → mua phiếu trong 7 ngày | nối `Purchase` theo doanh nghiệp |
| Câu hỏi AI / ngày, câu không trả lời được | log `ask` |
| Công cụ dùng nhiều nhất, % dùng công cụ → tải kết quả | `resource_events` |

---

## 17. Kiểm thử (pytest)

| File | Kiểm |
|---|---|
| `test_resources_catalog.py` | Thêm / sửa / ẩn, slug cố định, hẹn giờ đăng, gộp bài Cẩm nang |
| `test_resources_access.py` | Khách không thấy phần khoá trong JSON; tài liệu miễn phí thấy hết; đã mở thấy hết; hoàn điểm thì mất quyền |
| `test_resources_download.py` | Chưa đăng nhập → 401; tài liệu trả điểm chưa mở → 402; vượt lượt / ngày → 429; link có hạn |
| `test_resources_unlock.py` | Không đủ điểm → 402; hết hạn thành viên → 402; mở 2 lần → không trừ 2 lần; sổ cái khớp số dư; hoàn điểm đúng |
| `test_resources_ai.py` | Trích dẫn không có trong bản gốc → gắn cờ; con số lạ → gắn cờ (AI giả lập) |
| `test_resources_search.py` | Tìm có dấu / không dấu; lọc kết hợp; facets đúng |
| `test_resources_ask.py` | Chưa mở khoá thì không trả lời từ phần khoá; giới hạn lượt |
| `test_roles.py` (đã có) | Mọi route mới đều gắn quyền |
| `test_admin_mcp.py` (đã có) | Công cụ `*_resource` |

Phía web: `npm run build` + kiểm tay bằng trình duyệt: lọc, khung mở khoá, tải sau đăng nhập, mobile.

---

## 18. Lộ trình (8 tuần)

| Mốc | Tuần | Service | Xong khi |
|---|---|---|---|
| **M1. Nền thư viện** | 1–2 | 1–6, 21 (phần cơ bản), quản trị phần soạn | `/tai-nguyen`, chi tiết, chủ đề, diễn giả, mục lục chạy thật; Cẩm nang + Đào tạo hiện trong thư viện; nhập 20–30 tài liệu đầu; SEO + sitemap |
| **M2. Tải & mở khoá** | 3 | 15, 16, 17, sửa ví, thẻ "Tài liệu đã mở khoá", hoàn điểm | Tải cần đăng nhập và tự tải sau khi đăng nhập; mở khoá trừ điểm đúng, không trừ 2 lần; admin hoàn được |
| **M3. AI soạn nội dung** | 4–5 | 7–11, hàng chờ duyệt | Tải PDF slide hoặc phụ đề → vài phút sau có playbook nháp đủ mục, trích dẫn đã kiểm; người duyệt sửa và đăng |
| **M4. Tìm kiếm & gợi ý** | 6 | 12, 13 | Tìm có dấu / không dấu đều đúng; mỗi trang có tài liệu liên quan + cơ hội cùng ngành |
| **M5. Hỏi AI & công cụ** | 7 | 14, 18 | Hỏi AI trả lời kèm mốc, không lộ phần khoá; 8 công cụ chạy, tải kết quả cần đăng nhập |
| **M6. Đo lường, MCP, bản tin** | 8 | 19, 20, MCP | Bảng phễu theo tài liệu; quản lý tài liệu từ Claude; bản tin thứ Hai đầu tiên gửi được |

M2 làm trước M3 để có thể bán tài liệu trả điểm sớm (playbook viết tay trong lúc chờ AI). Bản tin có thể dời nếu M1–M5 trễ.

---

## 19. Công cụ miễn phí đợt đầu (8)

| Công cụ | Dẫn tới | Dữ liệu |
|---|---|---|
| Tra cứu doanh nghiệp theo MST | Hồ sơ doanh nghiệp, cơ hội cùng ngành | `lib/business-lookup.ts` |
| Tính chi phí tìm một khách B2B (CAC) theo cách làm: tự làm sales / mua data / hội chợ / LeadScan | Bài "A vs B" trong Cẩm nang | Trình duyệt |
| Tính giá trị vòng đời khách (LTV) & thời gian hoàn vốn | Đi kèm CAC | Trình duyệt |
| Tính ROI mua phiếu cơ hội | `/co-hoi` | Bảng giá phiếu hiện hành |
| Mẫu báo giá B2B | Tải về (cần đăng nhập) | Trình duyệt |
| AI viết email / tin Zalo chào hàng | Đăng ký thành viên | `app/ai.py`, giới hạn lượt |
| Lịch hội chợ, sự kiện ngành | `/su-kien` | Sự kiện |
| Tính thuế GTGT và tổng tiền hoá đơn | Cẩm nang pháp lý hoá đơn | Trình duyệt |

---

## 20. Rủi ro và việc cần chốt

| # | Việc | Đề xuất | Chốt trước |
|---|---|---|---|
| 1 | **Ngân sách nhúng**: Cohere Trial 1.000 lượt / tháng dùng chung với so khớp cơ hội, không đủ cho thư viện | Khoá Cohere trả phí, hoặc mô hình nhúng chạy tại chỗ. Đổi sau = nhúng lại toàn bộ | M3 |
| 2 | **Phụ đề**: làm tay từ YouTube Studio; phụ đề tự động sai tên riêng / thuật ngữ | Người duyệt sửa phụ đề trước khi bấm AI soạn; quá tải thì xem lại chuyện chuyển giọng nói | M3 |
| 3 | **AI bịa nội dung** | Kiểm trích dẫn tự động + luôn có người duyệt; ghi rõ "Tóm tắt của LeadScan" | M3 |
| 4 | **Đồng ý của diễn giả** (đăng, cho AI tóm tắt, bán bằng điểm) | Mẫu giấy đồng ý chung; ô bắt buộc trong trang soạn | M1 |
| 5 | **Kế toán khi tiêu điểm cho tài liệu** | Hỏi kế toán: tiêu điểm có phải xuất hoá đơn riêng không | M2 |
| 6 | **Điều kiện mở khoá**: bắt buộc thành viên còn hạn | Giữ giống mua phiếu | M2 |
| 7 | **Giá mặc định** | 49.000 điểm; hạng Vàng có giảm không — để sau khi có số liệu | M2 |
| 8 | **Tên đường dẫn**: `/tai-nguyen` hay `/thu-vien` | Chốt trước khi đăng vì slug cố định | M1 |
| 9 | **Video trả điểm vẫn xem được trên YouTube** | Chấp nhận: thứ bán là playbook + tệp, không phải video. Muốn khoá video thì để YouTube "không công khai" (vẫn lộ nếu có link) | M1 |
