"""Cấu hình đọc từ biến môi trường (tiền tố LEADSCAN_) hoặc file backend/.env."""

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LEADSCAN_",
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Cơ sở dữ liệu. Dev mặc định SQLite; production dùng PostgreSQL:
    #   postgresql+psycopg://user:pass@host:5432/leadscan
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'leadscan.db').as_posix()}"

    # Chống gửi chéo trang: các tên miền được phép gửi form/thao tác admin (ngoài chính host hiện tại)
    allowed_hosts: list[str] = Field(
        default_factory=lambda: [
            "leadscan.mcv.network",
            "leadscan.net",
            "www.leadscan.net",
            "leadscanb2b.com",
            "www.leadscanb2b.com",
            "c89.leadscan.net",
            "epcvn.net",
            "epc.leadscan.net",  # địa chỉ cũ, vẫn chấp nhận trong thời gian chuyển hướng
            "tlc.leadscan.net",  # trang ghi danh lớp AI cho Tập đoàn TLC (routes/tlc.py)
        ]
    )

    # 2 cổng chỉ đăng sự kiện (app/sites.py) — dùng cho link trong email và trang quản trị của từng cổng
    c89_url: str = "https://c89.leadscan.net"
    epc_url: str = "https://epcvn.net"
    # Trang ghi danh lớp AI cho Tập đoàn TLC (chạy chung container web của leadscan.net, web/proxy.ts)
    tlc_url: str = "https://tlc.leadscan.net"

    # Header chứa IP thật khi chạy sau proxy (Nginx ghi đè X-Real-IP). Để trống = IP kết nối trực tiếp.
    # CHỈ đặt khi proxy phía trước luôn ghi đè header này.
    client_ip_header: str = ""

    # Đăng ký
    rate_limit_per_hour: int = 5
    min_fill_ms: int = 3000

    # Đăng nhập quản trị
    session_days: int = 7
    cookie_secure: bool = True  # chỉ gửi cookie qua HTTPS; đặt false khi chạy http://localhost
    login_attempts_per_15min: int = 10

    # Cổng thành viên
    member_url: str = "https://leadscan.net/thanh-vien"  # dùng cho link đặt lại mật khẩu trong email

    # Đăng nhập bằng Google (OAuth 2.0 / OpenID Connect) — Google Cloud Console → APIs & Services → Credentials →
    # OAuth client ID loại "Web application". Để trống client id/secret = ẩn nút "Tiếp tục với Google".
    # Redirect URI khai báo trên Google phải khớp google_redirect_uri; để trống = <scheme>://<host>/api/member/auth/google/callback
    # theo request (chạy thử localhost). Production đặt rõ https://leadscan.net/api/member/auth/google/callback.
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""

    # Cổng đối tác (/doi-tac) — tài khoản, phiên, dữ liệu tách hẳn cổng thành viên
    partner_url: str = "https://leadscan.net/doi-tac"  # link trong email gửi đối tác
    partner_terms_version: str = "2026-11"  # phiên bản Điều khoản đối tác — lưu lại khi đối tác bấm đồng ý
    # Mã OTP kích hoạt tài khoản đối tác — gửi qua email (Resend/SMTP như các email khác). Chưa cấu hình gửi mail
    # thì mã chỉ ghi vào log máy chủ; admin có thể kích hoạt tay trong trang quản trị Đối tác.
    otp_ttl_minutes: int = 15
    otp_resend_seconds: int = 60  # chờ tối thiểu giữa 2 lần gửi mã
    otp_max_per_hour: int = 5  # số mã tối đa mỗi tài khoản / giờ
    otp_max_attempts: int = 5  # số lần nhập sai tối đa mỗi mã
    # Xác minh cơ hội đối tác gửi
    partner_min_score: int = 40  # điểm chất lượng tối thiểu để "Đạt xác minh"
    partner_dup_days: int = 90  # kiểm tra trùng (MST / tên + nhóm nhu cầu) trong N ngày gần nhất
    partner_sla_workdays: int = 2  # hạn xác minh, tính theo ngày làm việc (T2–T6)
    partner_submit_per_day: int = 20  # số cơ hội tối đa mỗi đối tác gửi trong 24 giờ
    # Lọc trùng theo ngữ nghĩa mô tả (Cohere, văn bản ↔ văn bản): cosine ≤ low → 0, ≥ high → 100. Chỉnh theo dữ liệu thật.
    partner_dup_cos_low: float = 0.45
    partner_dup_cos_high: float = 0.85
    partner_attach_max: int = 6  # số ảnh tối đa mỗi cơ hội đối tác gửi
    # Khoá Fernet mã hoá số định danh + số tài khoản ngân hàng trong hồ sơ thanh toán đối tác.
    # Tạo: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # MẤT KHOÁ = không đọc lại được số tài khoản đã lưu. Để trống = chưa mở rút tiền.
    partner_secret_key: str = ""

    # Gói thành viên & nạp điểm (1 điểm = 1đ)
    membership_fee: int = 89_000  # phí thành viên/năm
    membership_points: int = 89_000  # số điểm nạp vào ví khi đóng phí (bằng phí)
    membership_days: int = 365
    topup_packs: list[int] = Field(default_factory=lambda: [5_000_000, 10_000_000, 20_000_000, 50_000_000])
    topup_min: int = 1_000_000
    topup_max: int = 500_000_000

    # Thanh toán: "mcv" (cổng MCV — mặc định), "infocms" (gọi thẳng InfoCMS, cần khoá RSA) hoặc
    # "mock" (giả lập tại chỗ để chạy thử — KHÔNG dùng trên production)
    payment_provider: str = "mcv"
    order_expire_hours: int = 24

    # Cổng thanh toán MCV (https://api.mcv.network). Khoá do admin MCV cấp; Secret chỉ nằm trên server.
    mcv_api_key: str = Field("", validation_alias=AliasChoices("MCV_API_KEY", "LEADSCAN_MCV_API_KEY"))  # mcvpk_test_… / mcvpk_live_…
    mcv_secret: str = Field("", validation_alias=AliasChoices("MCV_SECRET", "LEADSCAN_MCV_SECRET"))  # mcvsk_…
    mcv_base_url: str = Field("https://api.mcv.network", validation_alias=AliasChoices("MCV_BASE_URL", "LEADSCAN_MCV_BASE_URL"))
    # Nhận thanh toán test_mode (khoá test, giả lập) — CHỈ bật khi chạy thử. Production để false: webhook test bị bỏ qua.
    mcv_allow_test_mode: bool = False
    # Trang MCV đưa khách quay về sau khi trả (phải https + thuộc tên miền đã đăng ký với MCV). Không phải https → không gửi.
    mcv_return_url: str = "https://leadscan.net/thanh-vien/nap-tien/ket-qua"
    mcv_expires_minutes: int = 15  # hạn mã QR (5–60 phút); hết hạn khách bấm "Tạo mã QR mới"
    mcv_timeout_seconds: float = 15.0
    # Tài khoản thu (InfoCMS Smart Collect cấp) để sinh mã VietQR
    payment_bank_bin: str = ""  # mã BIN ngân hàng theo NAPAS, vd 970436 = Vietcombank
    payment_bank_name: str = ""
    payment_account_no: str = ""
    payment_account_name: str = ""
    # Webhook InfoCMS báo đã nhận tiền: ký HMAC-SHA256 trên body bằng secret này
    infocms_webhook_secret: str = ""
    infocms_signature_header: str = "X-Signature"

    # Webhook nhận đăng ký thành viên từ hệ thống ngoài (n8n, Zapier, CRM, landing page khác):
    # POST /api/registrations/webhook với header "Authorization: Bearer <khoá này>". Trống = tắt webhook.
    registration_webhook_secret: str = ""
    registration_setup_days: int = 7  # hạn link đặt mật khẩu gửi cho tài khoản tạo qua webhook (không kèm mật khẩu)

    # Thu thập cơ hội từ Gmail (deploy/gmail-appscript): Apps Script trong Gmail POST thư mới tới /api/webhooks/gmail,
    # ký HMAC-SHA256 bằng khoá này. Trống = tắt webhook (404).
    gmail_webhook_secret: str = ""

    # Thu thập tin nhắn Zalo (app/models_zalo.py): máy thu thập POST /api/webhooks/zalo với "Authorization: Bearer <khoá>"
    # (hoặc header X-API-Key). Trống = tắt (404). Tạo khoá: python -c "import secrets; print('lsz_'+secrets.token_urlsafe(32))"
    zalo_ingest_key: str = ""
    zalo_max_batch: int = 200  # số tin tối đa mỗi lần đẩy
    zalo_claim_lease_min: int = 30  # lượt chạy giữ tin quá số phút này mà chưa báo kết quả → tin quay lại hàng đợi
    # Kích thước tối đa 1 thư gửi lên: thân thư ≤ 60.000 ký tự + tệp đính kèm (Apps Script gửi tối đa 15 MB tệp, base64 ≈ 20 MB).
    # Đổi thì đổi cả client_max_body_size của /api/webhooks/gmail trong deploy/nginx.conf.
    gmail_webhook_max_kb: int = 24_576
    # AI đọc thư → JSON cơ hội. TẮT mặc định: bật khi pháp chế đồng ý gửi nội dung thư khách ra API AI nước ngoài.
    # Tắt thì thư qua lọc sơ bộ vào "Cần xem lại" để admin tự tạo phiếu. Model: xem mục "AI sinh văn bản" bên dưới.
    gmail_ai_enabled: bool = False
    gmail_ai_budget_usd: float = 10.0  # trần chi phí AI đọc thư / tháng; hết thì thư chờ tới tháng sau (hoặc nâng trần)
    # Lĩnh vực nhận cơ hội (tên ngành trong registration_form.INDUSTRIES). Thư là cơ hội nhưng ngoài lĩnh vực → loại.
    gmail_industries: list[str] = Field(default_factory=lambda: ["Bao bì & in ấn"])
    gmail_min_confidence: float = 0.6  # AI chắc chắn dưới mức này → "Cần xem lại", không tự tạo nháp
    gmail_min_body_chars: int = 80  # thư ngắn hơn (sau khi bỏ trích dẫn) → bỏ qua, không gọi AI
    gmail_body_keep_days: int = 7  # thư bị loại / bỏ qua: xoá nội dung sau số ngày này

    # Yêu cầu xuất hoá đơn được gửi tới email này (kế toán xuất thủ công)
    invoice_email: str = "vylyy9999@gmail.com"

    # Hoá đơn điện tử IAM Invoice (iamsoftware.com.vn): tự xuất HĐĐT sau khi thanh toán.
    # Tắt (mặc định) → xuất thủ công: thanh toán xong email đủ thông tin hoá đơn (người mua, hàng hoá, thuế) tới invoice_email.
    iam_enabled: bool = False
    iam_base_url: str = "https://invoice.iamsoftware.com.vn"  # demo: https://demo-invoice.iamsoftware.com.vn
    iam_username: str = ""  # tài khoản thật: MST, vd 0111272400 (demo: 0312303803-999)
    iam_password: str = ""
    iam_invoice_form: str = "1"  # ký hiệu mẫu số (1 = HĐ GTGT)
    iam_invoice_serial: str = ""  # ký hiệu hoá đơn đã đăng ký, vd C26TYY
    # Ký số luôn khi tạo (phát hành ngay). False = chỉ tạo hoá đơn nháp trên IAM, kế toán vào IAM ký.
    iam_sign: bool = True
    iam_cert_sn: str = ""  # serial chứng thư số; trống = lấy chứng thư IntrustCA đầu tiên của tài khoản
    iam_pin_code: str = ""  # mã PIN ký số từ xa
    iam_vat_rate: str = "10"  # thuế suất GTGT: 0, 5, 8, 10, KCT, KKKNT. Số tiền đơn hàng đã GỒM thuế.
    iam_payment_method: str = "PiCashOrWireTransfer"  # TM/CK
    iam_unit: str = "Gói"  # đơn vị tính trên hoá đơn
    # Thanh toán xong → tự lấy thông tin doanh nghiệp đã đăng ký (tên, MST, địa chỉ) để xuất luôn (IAM) hoặc email kế toán
    # (tắt IAM), khách không phải điền. Thiếu địa chỉ → chờ khách gửi form.
    # False = chờ khách gửi form "Thông tin xuất hoá đơn" rồi mới xuất / email.
    iam_issue_on_payment: bool = True
    iam_timeout_seconds: float = 60.0

    # Tuyển dụng: hồ sơ ứng viên gửi về email này (từng bài có thể đặt email riêng). Trống = dùng notify_email.
    recruit_email: str = ""
    apply_rate_limit_per_hour: int = 5  # số hồ sơ tối đa mỗi IP / giờ
    apply_cv_max_mb: int = 5
    site_url: str = "https://leadscan.net"  # link bài tuyển dụng trong email

    # Đào tạo AI doanh nghiệp (/dao-tao-ai-doanh-nghiep): đăng ký nhu cầu gửi về email này. Trống = dùng notify_email.
    training_email: str = ""
    training_rate_limit_per_hour: int = 5  # số lượt đăng ký tối đa mỗi IP / giờ
    tlc_rate_limit_per_hour: int = 120  # ghi danh lớp TLC: cả nhà máy thường dùng chung 1 IP nên để cao

    # Sự kiện (/su-kien): đăng ký tham dự, đính kèm profile PDF, nộp ảnh chuyển khoản
    event_email: str = ""  # email ban tổ chức nhận báo đăng ký mới (trống = email riêng của sự kiện → notify_email)
    event_rate_limit_per_hour: int = 10  # số lượt đăng ký tối đa mỗi IP / giờ
    # Đổi 2 mức dưới thì đổi cả client_max_body_size trong deploy/nginx.conf (tệp gửi dạng base64 → to hơn ~1/3)
    event_profile_max_mb: int = 20  # profile PDF đính kèm
    event_proof_max_mb: int = 20  # ảnh chụp màn hình chuyển khoản
    event_email_attach_max_mb: int = 15  # profile lớn hơn mức này không đính kèm email (admin tải trong trang quản trị)

    # OCR ảnh chuyển khoản qua OCR.space (https://ocr.space/ocrapi). Trống = không đối soát tự động,
    # mọi ảnh khách gửi vào trạng thái "Chờ đối soát" để ban tổ chức tự xác nhận.
    ocr_space_api_key: str = Field("", validation_alias=AliasChoices("OCR_SPACE_API_KEY", "LEADSCAN_OCR_SPACE_API_KEY"))
    ocr_space_url: str = "https://api.ocr.space/parse/image"
    ocr_space_engine: int = 2  # 2 = máy nhận dạng mới (tốt với ảnh chụp màn hình app ngân hàng)
    ocr_space_language: str = "eng"  # engine 2 tự nhận; engine 1 cần mã ngôn ngữ
    ocr_space_timeout: float = 60.0
    ocr_space_max_kb: int = 1024  # gói miễn phí của OCR.space nhận tệp ≤ 1 MB → ảnh lớn hơn được thu nhỏ trước khi gửi
    # Đối soát: phải đọc được MÃ ĐĂNG KÝ trong ảnh; số tiền khớp thì tự xác nhận "Đã thanh toán".
    # Sai lệch cho phép khi so số tiền (đồng) — phòng phí chuyển khoản / làm tròn.
    ocr_amount_tolerance: int = 0
    ocr_require_amount: bool = True  # False = chỉ cần đúng mã đăng ký là tự xác nhận

    # So khớp cơ hội ↔ yêu cầu (hybrid: tiêu chí + từ khoá + embedding ngữ nghĩa, vector lưu bằng pgvector)
    # Embedding Cohere: chỉ cần đặt COHERE_API_KEY. Không có khoá → dùng vector "hash" chạy tại chỗ (dev/test).
    cohere_api_key: str = Field("", validation_alias=AliasChoices("COHERE_API_KEY", "LEADSCAN_COHERE_API_KEY"))
    cohere_embed_url: str = "https://api.cohere.com/v2/embed"
    # Embed 5: lập chỉ mục bằng Pro, truy vấn bằng Fast (cùng không gian vector — khuyến nghị của Cohere)
    cohere_doc_model: str = "embed-v5.0-pro"
    cohere_query_model: str = "embed-v5.0-fast"
    # Khoá Trial (miễn phí) của Cohere: dùng được mọi model nhưng tối đa 1.000 lần gọi API/tháng, 2.000 văn bản/phút.
    # Hết hạn mức tháng → không gọi Cohere nữa, so khớp chỉ dùng tiêu chí + từ khoá tới tháng sau. 0 = không giới hạn.
    cohere_monthly_limit: int = 1000
    gold_topup_threshold: int = 10_000_000  # tổng nạp từ mức này → hạng Vàng
    exclusive_price_multiplier: float = 2.0  # mua độc quyền = hệ số × giá phiếu đang hiển thị cho thành viên
    match_min_fit: int = 45  # điểm phù hợp (ngữ nghĩa + từ khoá) tối thiểu (0–100) để cơ hội được xem là phù hợp
    match_min_criteria: int = 80  # vòng loại: điểm tiêu chí (ngành / khu vực / loại nguồn khách chọn) phải đạt mức này mới được chấm
    match_candidates: int = 500  # số ứng viên gần nhất (pgvector) đưa vào chấm điểm hybrid mỗi lần so khớp
    # Cosine Cohere quy ra điểm ngữ nghĩa: ≤ low → 0, ≥ high → 100. Nên chỉnh lại theo dữ liệu thật.
    cohere_cos_low: float = 0.20
    cohere_cos_high: float = 0.60

    # Ảnh & tài liệu của phiếu cơ hội: Cloudflare R2 (S3-compatible). Bucket để riêng tư — trình duyệt upload
    # thẳng bằng link ký sẵn, xem/tải bằng link ký ngắn hạn. Để trống = tắt tính năng gắn tệp.
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""
    r2_endpoint: str = ""  # mặc định https://<account_id>.r2.cloudflarestorage.com
    # Làm giàu dữ liệu MST: bản gốc đã tải (HTML/PDF/file nhập) lưu nén gzip. Có R2 → lưu trên R2 (prefix enrich-raw/);
    # không có → thư mục này trên máy chủ (trống = backend/data/enrich-raw). Giữ 12 tháng (N07).
    enrich_raw_dir: str = ""
    enrich_user_agent: str = "LeadScanBot/1.0 (+https://leadscan.net)"
    # Tầng 3 bóc tách (B01): mô hình ngôn ngữ cho tài liệu mà bảng + luật không đọc được. TẮT mặc định —
    # bật chỉ khi pháp chế đồng ý gửi văn bản (đã cắt phần người nội bộ) ra API nước ngoài.
    enrich_llm_enabled: bool = False
    # CRM Lite hạng Vàng — nút AI "Tóm tắt công ty" / "Soạn tin mời". TẮT mặc định như tầng 3 ở trên: chỉ gửi dữ liệu
    # doanh nghiệp (không gửi tên/SĐT/email đầu mối) ra API AI.
    crm_ai_enabled: bool = False
    crm_ai_budget_usd: float = 22.0  # trần chi phí AI mỗi doanh nghiệp / tháng (giá API thực)
    # Nút "AI viết lại" mô tả yêu cầu tìm cơ hội (cổng thành viên): số lượt tối đa mỗi doanh nghiệp / giờ
    search_ai_rewrite_per_hour: int = 20
    # Trợ lý LeadScan (chatbot hỏi đáp về hệ thống — app/assistant): khách xem web, thành viên, đối tác.
    # Chỉ gửi câu hỏi + kiến thức hệ thống + số liệu của chính người hỏi (không gửi email/SĐT/đầu mối) ra API AI.
    assistant_enabled: bool = True
    assistant_guest_enabled: bool = True  # khách chưa đăng nhập (trang chủ, /doi-tac, /co-hoi…)
    assistant_providers: str = "deepseek,cohere"  # thứ tự thử; DeepSeek trước để không tiêu lượt Cohere Trial của tính năng khác
    assistant_monthly_limit: int = 6000  # số câu hỏi tối đa / tháng của thành viên + đối tác (0 = không giới hạn)
    assistant_guest_monthly_limit: int = 3000  # số câu hỏi tối đa / tháng của khách chưa đăng nhập
    assistant_per_hour: int = 40  # mỗi tài khoản / giờ
    assistant_guest_per_hour: int = 15  # mỗi IP / giờ

    # AI sinh văn bản (app/ai.py) cho mọi tính năng ở trên: Cohere trước, lỗi / hết lượt / quá tần suất → DeepSeek.
    # Cohere dùng chung COHERE_API_KEY với embedding (khoá Trial: 1.000 lượt/tháng cho mọi endpoint, chat 20 lượt/phút).
    cohere_chat_url: str = "https://api.cohere.com/v2/chat"
    cohere_chat_model: str = "command-a-plus-05-2026"  # Command A+: model mạnh nhất của Cohere, đa ngôn ngữ, JSON theo schema
    cohere_chat_monthly_limit: int = 400  # trần lượt chat / tháng — chừa phần còn lại của 1.000 lượt Trial cho embedding
    cohere_price_in: float = 0.0  # USD / 1 triệu token — khoá Trial miễn phí; đổi khi lên khoá Production
    cohere_price_out: float = 0.0
    # DeepSeek (API định dạng OpenAI) — dự phòng khi Cohere không dùng được
    deepseek_api_key: str = Field("", validation_alias=AliasChoices("DEEPSEEK_API_KEY", "LEADSCAN_DEEPSEEK_API_KEY"))
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"  # rẻ nhất mà tốt nhất của DeepSeek; chạy ở chế độ tắt suy nghĩ
    deepseek_price_in: float = 0.30  # USD / 1 triệu token (giá giờ cao điểm; ngoài giờ cao điểm bằng một nửa)
    deepseek_price_out: float = 1.20
    crm_reminders_enabled: bool = True  # email nhắc việc 8:00 hằng ngày + báo cáo tuần thứ Hai
    # Chạy thử CRM với vài khách: mã khách hàng (LS-...) cách nhau dấu phẩy. Trống = mọi khách hạng Vàng đều dùng được.
    crm_pilot_codes: str = ""
    # N05: khoá mã hoá kho B (MST cá nhân, bản gốc) — base64 64 byte: python -m app.cli gen-data-key. Mất khoá = mất dữ liệu đã mã hoá.
    enrich_data_key: str = ""
    enrich_raw_retention_days: int = 365  # N07: giữ bản gốc 12 tháng (có thể đặt ngắn hơn để xoá sớm)
    enrich_retention_months: int = 24  # T07: dữ liệu cá nhân không dùng quá thời hạn này → danh sách rà soát xoá
    enrich_export_valid_days: int = 90  # T11: hạn sử dụng ghi trên file xuất
    attach_max_files: int = 20  # số tệp tối đa mỗi phiếu
    attach_image_max_mb: int = 10
    attach_file_max_mb: int = 25
    article_video_max_mb: int = 200  # video MP4 / WebM chèn vào thân bài viết (tải thẳng lên R2)
    attach_url_ttl: int = 900  # giây — hạn của link xem/tải

    # Thư viện tài nguyên /tai-nguyen (app/resources/): tệp tải về cần đăng nhập, tài liệu trả điểm cần mở khoá
    resource_file_max_mb: int = 100
    resource_url_ttl: int = 300  # giây — hạn của link tải tệp
    resource_downloads_per_day: int = 30  # lượt tải tối đa mỗi tài khoản / 24 giờ
    resource_default_price: int = 49_000  # giá gợi ý khi chọn "Trả điểm" trong trang soạn
    resource_ai_max_chars: int = 60_000  # chữ nguồn tối đa gửi AI mỗi lần soạn (≈ 1 giờ phụ đề)
    # tìm theo nghĩa khi tìm theo từ ra 0 kết quả: số lần nhúng câu tìm qua Cohere / tháng (đếm riêng, không ăn hạn mức so khớp cơ hội)
    resource_semantic_monthly: int = 300
    # Hỏi AI trên trang tài liệu: số câu / 24 giờ (khách theo IP, đã đăng nhập theo tài khoản)
    resource_ask_per_ip_day: int = 3
    resource_ask_per_user_day: int = 20
    # công cụ AI viết email / tin Zalo chào hàng (/cong-cu): số lượt / 24 giờ
    tool_ai_per_ip_day: int = 3
    tool_ai_per_user_day: int = 10

    # Ảnh sự kiện + tìm ảnh bằng khuôn mặt (services/event_photos.py, dịch vụ face_svc/)
    face_svc_url: str = ""  # vd http://face-svc:8100 — trống = chưa bật nhận diện (ảnh vẫn lên thư viện, không tìm được bằng selfie)
    face_svc_token: str = ""  # = FACE_SVC_TOKEN của face-svc
    face_svc_timeout: float = 60.0
    photo_max_mb: int = 40  # dung lượng tối đa 1 ảnh gốc
    photo_url_ttl: int = 3600  # giây — hạn link ảnh nhỏ / xem trước trên thư viện
    photo_watermark: str = "leadscan.net"
    face_min_size: int = 20  # px trên ảnh gốc — nhỏ hơn thì bỏ (ảnh thật: mặt 22–39px vẫn khớp đúng 0.48–0.66)
    face_min_score: float = 0.6  # điểm phát hiện tối thiểu
    face_min_blur: float = 15.0  # độ nét tối thiểu (phương sai Laplacian trên mặt 112px)
    face_match: float = 0.45  # cosine ≥ ngưỡng này = "chắc chắn là bạn" (ArcFace buffalo_l — hiệu chỉnh trên ảnh thật)
    face_maybe: float = 0.30  # cosine ≥ ngưỡng này = "có thể là bạn" (ảnh thật: người khác ≤ 0.24, mặt nhỏ đúng người ~0.32)
    face_search_per_hour: int = 30  # lượt tìm bằng selfie mỗi IP mỗi giờ (khách cùng wifi sự kiện dùng chung IP)
    photo_downloads_per_hour: int = 300  # lượt tải ảnh gốc mỗi IP mỗi giờ (chống tải hàng loạt)
    face_query_hours: int = 24  # (dữ liệu cũ) xoá vector selfie còn sót sau số giờ này — bản mới không lưu vector selfie
    face_keep_days: int = 7  # xoá vector khuôn mặt của sự kiện sau hạn tìm + số ngày này
    # Lấy ảnh sự kiện từ thư mục Google Drive chia sẻ công khai (services/gdrive.py) — API key của Google Cloud,
    # chỉ bật Google Drive API, giới hạn key theo IP máy chủ. Trống = tắt chức năng dán link Drive.
    gdrive_api_key: str = ""
    # (khuyên dùng thay API key) tệp khoá JSON của service account Google: nội dung JSON 1 dòng hoặc đường dẫn tệp.
    # Tải có đăng nhập → không bị chặn kiểu "automated queries"; đọc được thư mục riêng tư chia sẻ cho email service account.
    gdrive_service_account: str = ""
    gdrive_max_files: int = 5000  # tối đa số ảnh trong 1 thư mục Drive (kể cả thư mục con)
    face_default_days: int = 30  # sự kiện để trống hạn tìm: hạn = ngày kết thúc sự kiện + số ngày này

    # Hàng đợi việc nền (Celery + Redis)
    redis_url: str = "redis://localhost:6379/0"
    celery_eager: bool = False  # True = chạy task ngay trong tiến trình (dùng cho test)

    # Gửi email: "auto" (Resend nếu có API key, ngược lại SMTP) | "resend" | "smtp"
    mail_mailer: str = "auto"
    resend_api_key: str = ""
    mail_from_name: str = "LeadScan B2B"
    # Email báo quản trị khi có đăng ký mới (để trống = không gửi)
    notify_email: str = ""
    notify_from: str = "no-reply@leadscan.net"  # địa chỉ gửi đi — tên miền phải được xác minh trên Resend
    admin_url: str = "https://leadscan.net/admin"  # link trong email thông báo
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_ssl: bool = False  # True = SMTPS (cổng 465); False = STARTTLS


@lru_cache
def get_settings() -> Settings:
    return Settings()
