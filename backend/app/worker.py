"""Celery: hàng đợi việc nền (Redis làm broker): email, so khớp cơ hội (embedding Cohere + pgvector), dọn dẹp.

Chạy worker + lịch định kỳ (beat):
    celery -A app.worker worker -l info            (Windows dev: thêm --pool=solo)
    celery -A app.worker beat -l info
"""

import logging
from datetime import timedelta

from celery import Celery
from celery.schedules import crontab
from sqlalchemy import delete

from app.config import get_settings

log = logging.getLogger("leadscan.worker")

_cfg = get_settings()
celery_app = Celery("leadscan", broker=_cfg.redis_url)
celery_app.conf.update(
    task_ignore_result=True,
    task_acks_late=True,  # worker chết giữa chừng thì việc được giao lại
    worker_prefetch_multiplier=1,
    task_always_eager=_cfg.celery_eager,
    broker_connection_retry_on_startup=True,
    broker_connection_timeout=2,
    timezone="Asia/Ho_Chi_Minh",
    beat_schedule={
        "cleanup-hourly": {"task": "leadscan.cleanup", "schedule": 3600.0},
        # quét thông báo cơ hội mới chưa gửi email (vd. nhập cơ hội hàng loạt bằng lệnh CLI)
        "match-digest": {"task": "leadscan.send_match_digest", "schedule": 900.0},
        # hoa hồng đối tác hết thời gian giữ → Khả dụng
        "partner-release": {"task": "leadscan.partner_release_due", "schedule": 3600.0},
        # làm giàu dữ liệu MST: giao việc thu thập cho worker (tôn trọng dừng khẩn cấp / khung giờ / giới hạn tốc độ)
        "enrich-dispatch": {"task": "leadscan.enrich_dispatch", "schedule": 60.0},
        # giai đoạn 5: chạy một tuần không cần can thiệp
        "enrich-recrawl": {"task": "leadscan.enrich_recrawl", "schedule": 86400.0},  # A12 lịch tái thu thập
        "enrich-alerts": {"task": "leadscan.enrich_alerts", "schedule": 600.0},  # C06 cảnh báo thay đổi
        "enrich-digest": {"task": "leadscan.enrich_digest", "schedule": 3600.0},  # email tổng hợp cảnh báo
        "enrich-raw-purge": {"task": "leadscan.enrich_raw_purge", "schedule": 86400.0},  # N07 dọn bản gốc quá hạn
        # CRM Lite hạng Vàng (giờ Việt Nam theo timezone ở trên): nhắc việc 8:00 hằng ngày, báo cáo tuần 8:00 thứ Hai
        "crm-daily": {"task": "leadscan.crm_daily_reminders", "schedule": crontab(hour=8, minute=0)},
        "crm-weekly": {"task": "leadscan.crm_weekly_report", "schedule": crontab(hour=8, minute=5, day_of_week="mon")},
        # thu thập cơ hội từ Gmail: xử lý thư bị lỡ (Redis lỗi lúc nhận, AI lỗi tạm) + xoá nội dung thư bị loại quá hạn
        "gmail-sweep": {"task": "leadscan.gmail_sweep", "schedule": 600.0},
        # ảnh sự kiện: giao lại việc kẹt, xoá upload bỏ dở, xoá vector selfie / khuôn mặt hết hạn
        "event-photos-cleanup": {"task": "leadscan.event_photos_cleanup", "schedule": 1800.0},
        # thư viện tài nguyên: dựng chỉ mục tìm kiếm cho tài liệu còn cũ (lưu lúc Redis lỗi, Cohere lỗi tạm, sau khi nâng cấp)
        "resource-index": {"task": "leadscan.resource_index_stale", "schedule": 600.0},
        "newsletter-draft": {"task": "leadscan.newsletter_draft", "schedule": crontab(hour=7, minute=0, day_of_week="mon")},  # bản nháp bản tin tuần
    },
    # nhận diện khuôn mặt nặng CPU → hàng đợi riêng, container face-worker (docker-compose) chỉ nghe queue này
    # lấy ảnh từ Google Drive cũng vào queue này (tải ảnh lớn, không chiếm worker gửi email)
    task_routes={"leadscan.index_event_photo": {"queue": "faces"}, "leadscan.import_photo_source": {"queue": "faces"}},
)


@celery_app.task(name="leadscan.notify_new_registration")
def notify_new_registration_task(company_id: int) -> None:
    from app.db import new_session
    from app.models import Company
    from app.services.notify import notify_new_registration

    with new_session() as db:
        c = db.get(Company, company_id)
        if c:
            notify_new_registration(get_settings(), c)


@celery_app.task(name="leadscan.purge_files", bind=True, max_retries=5)
def purge_files_task(self, keys: list[str]) -> None:
    """Xoá tệp trên Cloudflare R2 (tệp bị bỏ khỏi phiếu, phiếu bị xoá, tệp upload bỏ dở)."""
    from app.services import storage

    keys = [k for k in keys if k]
    if not keys or not storage.configured():
        return
    try:
        storage.backend().delete(keys)
    except Exception as e:  # noqa: BLE001 — R2 lỗi tạm: thử lại sau
        if self.request.retries < self.max_retries:
            raise self.retry(exc=e, countdown=60 * 2**self.request.retries) from e
        log.exception("Không xoá được %s tệp trên R2", len(keys))


def _cleanup_orphan_attachments(db) -> list[str]:
    """Tệp admin tải lên nhưng không lưu vào phiếu nào sau 24 giờ → xoá trên R2 và trong DB."""
    from sqlalchemy import select

    from app.db import utcnow
    from app.models import OpportunityAttachment
    from app.services.attachments import ORPHAN_HOURS

    old = db.scalars(
        select(OpportunityAttachment).where(
            OpportunityAttachment.opportunity_id.is_(None), OpportunityAttachment.created_at < utcnow() - timedelta(hours=ORPHAN_HOURS)
        )
    ).all()
    from app.models import PartnerAttachment

    old_p = db.scalars(
        select(PartnerAttachment).where(PartnerAttachment.submission_id.is_(None), PartnerAttachment.created_at < utcnow() - timedelta(hours=ORPHAN_HOURS))
    ).all()  # ảnh đối tác tải lên nhưng không gửi cơ hội
    keys = [k for a in [*old, *old_p] for k in (a.key, a.thumb_key) if k]
    for a in [*old, *old_p]:
        db.delete(a)
    return keys  # xoá trên R2 sau khi DB đã commit


@celery_app.task(name="leadscan.cleanup")
def cleanup_task() -> None:
    """Xoá phiên đăng nhập hết hạn, lượt đếm rate limit cũ, tệp đính kèm upload bỏ dở."""
    from app.db import new_session, utcnow
    from app.models import AdminSession, MemberSession, PartnerOtp, PartnerSession, PaymentOrder, RateHit
    from app.models_auth import UserCode, UserSession
    from app.resources import analytics

    with new_session() as db:
        s = db.execute(delete(AdminSession).where(AdminSession.expires_at < utcnow())).rowcount
        s += db.execute(delete(UserSession).where(UserSession.expires_at < utcnow())).rowcount
        s += db.execute(delete(MemberSession).where(MemberSession.expires_at < utcnow())).rowcount  # bảng cũ — chỉ dọn
        s += db.execute(delete(PartnerSession).where(PartnerSession.expires_at < utcnow())).rowcount  # bảng cũ — chỉ dọn
        db.execute(delete(PartnerOtp).where(PartnerOtp.created_at < utcnow() - timedelta(days=1)))
        db.execute(delete(UserCode).where(UserCode.expires_at < utcnow() - timedelta(days=1)))
        db.query(PaymentOrder).filter(PaymentOrder.status == "pending", PaymentOrder.expires_at < utcnow()).update(
            {"status": "expired"}, synchronize_session=False
        )
        r = db.execute(delete(RateHit).where(RateHit.created_at < utcnow() - timedelta(days=1))).rowcount
        analytics.purge(db)  # sự kiện đo phễu thư viện > 180 ngày
        orphan_keys = _cleanup_orphan_attachments(db)
        db.commit()
    if orphan_keys:
        purge_files_task.apply(args=[orphan_keys])
    log.info("Dọn dẹp: %s phiên hết hạn, %s lượt rate limit cũ, %s tệp đính kèm bỏ dở", s, r, len(orphan_keys))


@celery_app.task(name="leadscan.send_invoice_request")
def send_invoice_request_task(invoice_id: int) -> None:
    from app.db import new_session, utcnow
    from app.models import InvoiceRequest
    from app.services.notify import send_invoice_request

    with new_session() as db:
        inv = db.get(InvoiceRequest, invoice_id)
        if inv and send_invoice_request(get_settings(), inv):
            inv.email_sent_at = utcnow()
            db.commit()


EINVOICE_RETRIES = 3


def run_einvoice(invoice_id: int) -> tuple[str, str]:
    """Xuất HĐĐT qua IAM cho 1 yêu cầu hoá đơn. Trả (kết quả, thông báo lỗi):
    'issued' | 'draft' | 'skip' | 'retry' (lỗi mạng/IAM tạm thời) | 'error'. Lỗi đã được ghi vào einvoice_error.
    """
    from app.db import new_session
    from app.models import InvoiceRequest
    from app.services import einvoice

    cfg = get_settings()
    with new_session() as db:
        inv = db.get(InvoiceRequest, invoice_id)
        if not inv or inv.status == "issued":
            return "skip", ""
        try:
            return einvoice.issue(db, cfg, inv), ""
        except einvoice.IamError as e:
            db.rollback()
            inv = db.get(InvoiceRequest, invoice_id)
            einvoice.record_error(db, inv, e)
            log.warning("HĐĐT yêu cầu #%s (đơn %s) lỗi: %s", invoice_id, inv.order.code, e.message)
            return ("retry" if e.retryable else "error"), e.message


@celery_app.task(name="leadscan.issue_einvoice", bind=True, max_retries=EINVOICE_RETRIES)
def issue_einvoice_task(self, invoice_id: int) -> None:
    """Xuất hoá đơn điện tử IAM. Lỗi mạng → thử lại sau 1, 2, 4 phút; vẫn lỗi → email kế toán xuất thủ công."""
    result, _ = run_einvoice(invoice_id)
    if result == "retry" and self.request.retries < self.max_retries and not get_settings().celery_eager:
        raise self.retry(countdown=60 * 2**self.request.retries)
    if result in ("retry", "error"):
        from app.db import new_session
        from app.models import InvoiceRequest

        with new_session() as db:
            inv = db.get(InvoiceRequest, invoice_id)
            emailed = bool(inv and inv.email_sent_at)
        if not emailed:
            send_invoice_request_task.apply(args=[invoice_id])  # dự phòng: kế toán nhận email kèm lý do lỗi


@celery_app.task(name="leadscan.einvoice_for_order")
def einvoice_for_order_task(order_id: int) -> None:
    """Đơn vừa thanh toán → lấy thông tin doanh nghiệp đã đăng ký, tạo yêu cầu hoá đơn rồi:
    bật IAM → xuất HĐĐT luôn; tắt IAM → email thông tin hoá đơn tới kế toán (LEADSCAN_INVOICE_EMAIL) xuất thủ công."""
    from sqlalchemy.exc import IntegrityError

    from app.db import new_session
    from app.models import PaymentOrder
    from app.services import einvoice

    with new_session() as db:
        o = db.get(PaymentOrder, order_id)
        if not o or o.status != "paid" or o.invoice:
            return
        try:
            inv = einvoice.auto_request(db, o)
        except IntegrityError:  # khách vừa gửi form cùng lúc → dùng yêu cầu của khách
            db.rollback()
            return
        if not inv:
            log.info("Đơn %s: thiếu tên/MST/địa chỉ doanh nghiệp → chờ khách gửi thông tin xuất hoá đơn", o.code)
            return
        invoice_id = inv.id
    task = issue_einvoice_task if get_settings().iam_enabled else send_invoice_request_task
    if not enqueue(task, invoice_id):
        task.apply(args=[invoice_id])


@celery_app.task(name="leadscan.send_password_reset")
def send_password_reset_task(email: str, name: str, token: str) -> None:
    from app.services.notify import send_password_reset

    send_password_reset(get_settings(), email, name, token)


@celery_app.task(name="leadscan.send_account_setup")
def send_account_setup_task(company_id: int, token: str) -> None:
    """Email chào mừng + link đặt mật khẩu cho tài khoản tạo qua webhook đăng ký."""
    from sqlalchemy import select

    from app.db import new_session
    from app.models import Company, MemberUser
    from app.services.notify import send_account_setup

    with new_session() as db:
        c = db.get(Company, company_id)
        u = db.scalar(select(MemberUser).where(MemberUser.company_id == company_id).order_by(MemberUser.id))
        if c and u:
            send_account_setup(get_settings(), c, u.email, u.full_name, token)


@celery_app.task(name="leadscan.send_partner_password_reset")
def send_partner_password_reset_task(email: str, name: str, token: str) -> None:
    from app.services.notify import send_partner_password_reset

    send_partner_password_reset(get_settings(), email, name, token)


@celery_app.task(name="leadscan.send_verify_code")
def send_verify_code_task(email: str, name: str, code: str) -> None:
    from app.services.notify import send_verify_code

    send_verify_code(get_settings(), email, name, code)


@celery_app.task(name="leadscan.send_partner_otp")
def send_partner_otp_task(email: str, name: str, code: str) -> None:
    from app.services.notify import send_partner_otp

    send_partner_otp(get_settings(), email, name, code)


@celery_app.task(name="leadscan.send_partner_welcome")
def send_partner_welcome_task(email: str, name: str, code: str) -> None:
    from app.services.notify import send_partner_welcome

    send_partner_welcome(get_settings(), email, name, code)


@celery_app.task(name="leadscan.send_partner_submission_update")
def send_partner_submission_update_task(sub_id: int) -> None:
    """Email báo đối tác kết quả xác minh cơ hội đã gửi."""
    from app.db import new_session
    from app.models import PartnerSubmission
    from app.services.notify import send_partner_submission_update

    with new_session() as db:
        s = db.get(PartnerSubmission, sub_id)
        if s:
            send_partner_submission_update(get_settings(), s)


@celery_app.task(name="leadscan.send_partner_withdrawal_update")
def send_partner_withdrawal_update_task(wid: int) -> None:
    from app.db import new_session
    from app.models import PartnerWithdrawal
    from app.services.notify import send_partner_withdrawal_update

    with new_session() as db:
        w = db.get(PartnerWithdrawal, wid)
        if w:
            send_partner_withdrawal_update(get_settings(), w)


@celery_app.task(name="leadscan.partner_release_due")
def partner_release_due_task() -> None:
    from app.db import new_session
    from app.services.partner_wallet import release_due

    with new_session() as db:
        n = release_due(db)
    if n:
        log.info("Ví đối tác: %s khoản hoa hồng chuyển sang Khả dụng", n)


@celery_app.task(name="leadscan.send_welcome")
def send_welcome_task(company_id: int) -> None:
    """Email chào mừng tới tài khoản thành viên vừa tạo khi đăng ký."""
    from sqlalchemy import select

    from app.db import new_session
    from app.models import Company, MemberUser
    from app.services.notify import send_welcome

    with new_session() as db:
        c = db.get(Company, company_id)
        u = db.scalar(select(MemberUser).where(MemberUser.company_id == company_id).order_by(MemberUser.id))
        if c and u:
            send_welcome(get_settings(), c, u.email, u.full_name)


@celery_app.task(name="leadscan.notify_payment")
def notify_payment_task(order_id: int) -> None:
    """Đơn vừa được ghi nhận đã thanh toán → email cho người liên hệ của khách hàng + báo quản trị."""
    from app.db import new_session
    from app.models import PaymentOrder
    from app.services.notify import company_contact, notify_payment_admin, send_payment_success

    cfg = get_settings()
    with new_session() as db:
        o = db.get(PaymentOrder, order_id)
        if not o or o.status != "paid":
            return
        to = company_contact(db, o.company_id)  # người liên hệ, không phải email đăng nhập
        if to:
            send_payment_success(cfg, o, *to)
        notify_payment_admin(cfg, o)


@celery_app.task(name="leadscan.send_search_request")
def send_search_request_task(req_id: int) -> None:
    """Thành viên gửi yêu cầu Enrich tìm kiếm cơ hội → email báo quản trị (kèm số cơ hội hệ thống đã tự tìm được)."""
    from sqlalchemy import func, select

    from app.db import new_session, utcnow
    from app.models import SearchRequest, SearchRequestMatch
    from app.services.notify import notify_search_request

    with new_session() as db:
        r = db.get(SearchRequest, req_id)
        if not r:
            return
        n = db.scalar(select(func.count()).select_from(SearchRequestMatch).where(SearchRequestMatch.request_id == r.id)) if r.match_status == "done" else None
        if notify_search_request(get_settings(), r, n):
            r.email_sent_at = utcnow()
            db.commit()


MATCH_DIGEST_DELAY = 120  # chờ 2 phút để gộp nhiều cơ hội mới (vd. admin mở bán liên tiếp) vào 1 email


@celery_app.task(name="leadscan.crm_daily_reminders")
def crm_daily_reminders_task() -> None:
    from app.db import new_session
    from app.services import crm_reminders

    cfg = get_settings()
    if not cfg.crm_reminders_enabled:
        return
    with new_session() as db:
        log.info("CRM: gửi %s email nhắc việc", crm_reminders.send_daily(db, cfg))


@celery_app.task(name="leadscan.crm_weekly_report")
def crm_weekly_report_task() -> None:
    from app.db import new_session
    from app.services import crm_reminders

    cfg = get_settings()
    if not cfg.crm_reminders_enabled:
        return
    with new_session() as db:
        log.info("CRM: gửi %s email báo cáo tuần", crm_reminders.send_weekly(db, cfg))


@celery_app.task(name="leadscan.gmail_process")
def gmail_process_task(email_id: int) -> str:
    """Thư Gmail vừa nhận → lọc sơ bộ → AI trích JSON → phiếu cơ hội nháp (app/services/gmail_ingest.py)."""
    from app.db import new_session
    from app.services import gmail_ingest

    with new_session() as db:
        return gmail_ingest.process(db, email_id)


@celery_app.task(name="leadscan.gmail_sweep")
def gmail_sweep_task() -> int:
    from app.db import new_session
    from app.services import gmail_ingest

    with new_session() as db:
        ids = gmail_ingest.sweep(db)
        for email_id in ids:  # tuần tự, ít thư mỗi lượt: không dồn nhiều lượt gọi AI cùng lúc
            gmail_ingest.process(db, email_id)
        purged = gmail_ingest.purge_old(db)
    if ids or purged:
        log.info("Gmail: xử lý lại %s thư, xoá nội dung %s thư bị loại quá hạn", len(ids), purged)
    return len(ids)


@celery_app.task(name="leadscan.send_opportunity_email", bind=True, max_retries=2)
def send_opportunity_email_task(self, email_id: int) -> str:
    """Admin gửi phiếu cơ hội cho khách qua email (app/services/opp_mail.py). Lỗi gửi → thử lại sau 2, 4 phút."""
    from app.db import new_session
    from app.models_opp_mail import OpportunityEmail
    from app.services import opp_mail
    from app.services.notify import mail_provider

    with new_session() as db:
        status = opp_mail.send_one(db, email_id)
        if status == "failed" and mail_provider(get_settings()) and not get_settings().celery_eager and self.request.retries < self.max_retries:
            e = db.get(OpportunityEmail, email_id)
            if e and e.error.startswith("Máy chủ email"):  # lỗi tạm của Resend/SMTP
                e.status = "queued"
                db.commit()
                raise self.retry(countdown=120 * 2**self.request.retries)
    return status


@celery_app.task(name="leadscan.send_match_digest")
def send_match_digest_task() -> None:
    """Email gộp "có cơ hội mới phù hợp" cho từng doanh nghiệp có thông báo chưa gửi email.

    Chỉ báo cơ hội còn khớp phiếu tìm đang tìm kiếm liên tục. Nhận việc bằng UPDATE ... WHERE emailed_at IS NULL
    nên 2 lượt chạy song song không gửi trùng.
    """
    from sqlalchemy import select, update

    from app.db import new_session, utcnow
    from app.models import MemberNotification, Opportunity, SearchRequest, SearchRequestMatch
    from app.services.notify import company_contact, send_match_digest

    cfg = get_settings()
    with new_session() as db:
        company_ids = db.scalars(select(MemberNotification.company_id).where(MemberNotification.emailed_at.is_(None)).distinct()).all()
        for cid in company_ids:
            now = utcnow()
            ids = db.scalars(select(MemberNotification.id).where(MemberNotification.company_id == cid, MemberNotification.emailed_at.is_(None))).all()
            claimed = db.execute(
                update(MemberNotification).where(MemberNotification.id.in_(ids), MemberNotification.emailed_at.is_(None)).values(emailed_at=now)
            ).rowcount
            db.commit()
            if not claimed:
                continue
            rows = db.execute(
                select(MemberNotification, SearchRequest)
                .join(SearchRequest, SearchRequest.id == MemberNotification.request_id)
                .join(Opportunity, Opportunity.id == MemberNotification.opportunity_id)
                .join(
                    SearchRequestMatch,
                    (SearchRequestMatch.request_id == MemberNotification.request_id)
                    & (SearchRequestMatch.opportunity_id == MemberNotification.opportunity_id),
                )
                .where(
                    MemberNotification.id.in_(ids),
                    MemberNotification.emailed_at == now,  # kể cả cơ hội khách đã xem trong cổng: luôn báo qua email
                    SearchRequest.status == "open",
                    Opportunity.status == "published",
                )
                .order_by(SearchRequest.id, MemberNotification.score.desc())
            ).unique().all()
            groups: dict[int, tuple] = {}
            for n, req in rows:
                groups.setdefault(req.id, (req, []))[1].append((n.opportunity, n.score))
            if not groups:
                continue
            to = company_contact(db, cid)  # 1 email / doanh nghiệp, gửi người liên hệ — không gửi email đăng nhập
            if to:
                send_match_digest(cfg, to[0], to[1], list(groups.values()))
            log.info("Báo %s cơ hội mới phù hợp cho doanh nghiệp #%s (%s)", len(rows), cid, to[0] if to else "chưa có người liên hệ có email")


# ------------------------------------------------------------------ so khớp cơ hội (chạy nền)

MATCH_RETRIES = 3  # ít lần thử lại: mỗi lần gọi Cohere đều tính vào hạn mức 1.000 lần/tháng của khoá Trial


def _retry_delay(retries: int) -> int:
    return min(600, 30 * 2**retries)  # 30s, 60s, 120s


def _run_match(task, fn, label: str):
    """Chạy so khớp có embedding; lỗi tạm thì thử lại, lỗi không thử lại được / hết lượt thử → chạy dự phòng không embedding.

    fn(semantic: bool) -> int, tự commit. Trả về (số cặp phù hợp, ghi chú nếu đã chạy dự phòng).
    """
    from sqlalchemy.exc import IntegrityError, OperationalError

    from app.services.embedding import EmbeddingError

    try:
        return fn(True), ""
    except (IntegrityError, OperationalError) as e:  # 2 việc nền ghi cùng lúc → thử lại
        if task.request.retries < task.max_retries:
            raise task.retry(exc=e, countdown=5) from e
        raise
    except EmbeddingError as e:
        if e.retryable and task.request.retries < task.max_retries:
            raise task.retry(exc=e, countdown=_retry_delay(task.request.retries)) from e
        log.warning("%s: không lấy được embedding (%s) → so khớp bằng tiêu chí + từ khoá", label, e)
        return fn(False), f"So khớp không dùng ngữ nghĩa: {e}"


def _finish_request(r, note: str = "") -> None:
    """So khớp xong. Phiếu vẫn ở trạng thái "Tìm kiếm liên tục" — cơ hội mới mở bán sẽ tiếp tục được so với phiếu."""
    from app.db import utcnow

    r.match_status, r.match_error, r.matched_at = "done", note[:300], utcnow()


def match_request_now(req_id: int) -> None:
    """So khớp ngay khi khách gửi phiếu tìm cơ hội → kết quả có liền trong lúc gửi, không chờ việc nền hay quản trị.

    Cohere lỗi: so khớp dự phòng (tiêu chí + từ khoá) để khách vẫn có kết quả ngay; lỗi tạm thời thì xếp việc nền
    chạy lại bằng ngữ nghĩa khi Cohere ổn (không làm phiếu quay về "đang tìm"). Lỗi khác → giao cho việc nền như cũ.
    """
    from app.db import new_session
    from app.models import SearchRequest
    from app.services import matching
    from app.services.embedding import EmbeddingError

    with new_session() as db:
        r = db.get(SearchRequest, req_id)
        if not r:
            return
        r.match_status = "running"
        db.commit()
        refine = False
        try:
            try:
                n = matching.match_request(db, r, semantic=True, notify=True)
                note = ""
            except EmbeddingError as e:
                db.rollback()
                log.warning("Phiếu tìm #%s: không lấy được embedding (%s) → so khớp bằng tiêu chí + từ khoá", req_id, e)
                refine = e.retryable
                n = matching.match_request(db, r, semantic=False, notify=True)
                note = f"So khớp không dùng ngữ nghĩa: {e}"
            _finish_request(r, note)
            db.commit()
        except Exception:  # noqa: BLE001 — vd. 2 việc ghi cùng lúc: để việc nền thử lại
            db.rollback()
            log.exception("Phiếu tìm #%s so khớp tại chỗ lỗi → chuyển sang việc nền", req_id)
            r.match_status = "pending"
            db.commit()
            if not enqueue(match_request_task, req_id):
                match_request_task.apply(args=[req_id])
            return
        log.info("Phiếu tìm #%s: %s cơ hội phù hợp%s", req_id, n, " (dự phòng)" if note else "")
    if n:
        schedule_match_digest()  # email cho khách danh sách cơ hội phù hợp vừa tìm được
    if refine:
        enqueue(match_request_task, req_id, True)


@celery_app.task(name="leadscan.match_request", bind=True, max_retries=MATCH_RETRIES)
def match_request_task(self, req_id: int, refine: bool = False) -> None:
    """Phiếu tìm cơ hội đổi trạng thái / cần so khớp lại → nhúng Cohere, ứng viên pgvector, chấm điểm, thêm vào Tất cả cơ hội.

    refine=True: phiếu đã có kết quả dự phòng, chỉ chấm lại bằng ngữ nghĩa — không đưa phiếu về "đang tìm",
    lỗi thì giữ nguyên kết quả đang có.
    """
    from celery.exceptions import Retry

    from app.db import new_session
    from app.models import SearchRequest
    from app.services import matching

    with new_session() as db:
        r = db.get(SearchRequest, req_id)
        if not r:
            return
        if not refine:
            r.match_status = "running"
            db.commit()

        def run(semantic: bool) -> int:
            try:
                n = matching.match_request(db, r, semantic=semantic, notify=True)
                db.commit()
                return n
            except Exception:
                db.rollback()
                raise

        try:
            n, note = _run_match(self, run, f"Phiếu tìm #{req_id}")
        except Retry:
            if not refine:
                r.match_status, r.match_error = "pending", "Đang thử lại"
                db.commit()
            raise
        except Exception as e:
            if not refine:
                r.match_status, r.match_error = "error", str(e)[:300]
                db.commit()
            log.exception("Phiếu tìm #%s so khớp lỗi", req_id)
            return
        _finish_request(r, note)
        db.commit()
        log.info("Phiếu tìm #%s: %s cơ hội phù hợp%s", req_id, n, " (dự phòng)" if note else "")
    if n:
        schedule_match_digest()


@celery_app.task(name="leadscan.match_opportunity", bind=True, max_retries=MATCH_RETRIES)
def match_opportunity_task(self, opp_id: int) -> None:
    """Phiếu cơ hội vừa thêm / sửa / đổi trạng thái → so với các phiếu tìm cơ hội đã có."""
    from celery.exceptions import Retry

    from app.db import new_session
    from app.models import Opportunity
    from app.services import matching

    with new_session() as db:
        o = db.get(Opportunity, opp_id)
        if not o:
            return

        def run(semantic: bool) -> int:
            try:
                n = matching.match_opportunity(db, o, semantic=semantic)
                db.commit()
                return n
            except Exception:
                db.rollback()
                raise

        try:
            n, note = _run_match(self, run, f"Cơ hội {o.code}")
        except Retry:
            raise
        except Exception:
            log.exception("Cơ hội #%s so khớp lỗi", opp_id)
            return
        log.info("Cơ hội %s: khớp %s phiếu tìm%s", o.code, n, " (dự phòng)" if note else "")
    if n:
        schedule_match_digest()


def schedule_match_digest() -> None:
    """Có cơ hội khớp phiếu tìm → email gộp sau MATCH_DIGEST_DELAY (gom nhiều cơ hội vào 1 email)."""
    try:
        send_match_digest_task.apply_async(countdown=MATCH_DIGEST_DELAY, retry=False)
    except Exception as e:  # noqa: BLE001 — Redis lỗi: lượt quét định kỳ 15 phút sẽ gửi sau
        log.warning("Không xếp được email báo cơ hội mới: %s", e)


def deliver_job_application(app_id: int) -> bool:
    """Gửi hồ sơ ứng viên về hộp thư tuyển dụng; gửi được thì ghi email_sent_at (admin thấy "Đã gửi")."""
    from app.db import new_session, utcnow
    from app.models import JobApplication
    from app.services import cv_files
    from app.services.notify import send_job_application
    from app.services.storage import StorageError

    with new_session() as db:
        a = db.get(JobApplication, app_id)
        if not a:
            return False
        if a.email_sent_at:
            return True
        cv_data = None
        if a.cv_key:  # lấy file CV từ R2 để đính kèm email
            try:
                cv_data = cv_files.fetch(a.cv_key)
            except StorageError:
                log.exception("Không lấy được CV của hồ sơ #%s trên R2", app_id)
                return False
        if not send_job_application(get_settings(), a, cv_data):
            return False
        a.email_sent_at = utcnow()
        db.commit()
        return True


def deliver_application_receipt(app_id: int) -> bool:
    from app.db import new_session
    from app.models import JobApplication
    from app.services.notify import send_application_receipt

    with new_session() as db:
        a = db.get(JobApplication, app_id)
        return bool(a) and send_application_receipt(get_settings(), a)


@celery_app.task(name="leadscan.send_job_application", bind=True, max_retries=3)
def send_job_application_task(self, app_id: int) -> None:
    from app.services.notify import mail_provider

    cfg = get_settings()
    if not deliver_job_application(app_id) and mail_provider(cfg) and not cfg.celery_eager:
        # Resend/SMTP/R2 lỗi tạm → thử lại sau 2, 4, 8 phút
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=120 * 2**self.request.retries)


@celery_app.task(name="leadscan.send_application_receipt")
def send_application_receipt_task(app_id: int) -> None:
    deliver_application_receipt(app_id)


def enqueue(task, *args) -> bool:
    """Đưa việc vào hàng đợi; Redis lỗi thì chỉ ghi log (dữ liệu chính đã nằm trong DB). Trả về False nếu lỗi."""
    try:
        task.apply_async(args, retry=False)
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("Không đưa được việc %s vào hàng đợi: %s", task.name, e)
        return False


def enqueue_new_registration(company_id: int) -> None:
    """Báo quản trị + chào mừng khách. Redis lỗi cũng không sao: hồ sơ đã lưu trong DB, chỉ mất email."""
    enqueue(notify_new_registration_task, company_id)
    enqueue(send_welcome_task, company_id)


def enqueue_job_application(app_id: int) -> None:
    """Hồ sơ đã lưu DB → gửi email về hộp thư tuyển dụng + xác nhận cho ứng viên (chạy nền).

    Không có Redis (vd. máy dev) thì gửi luôn trong request để hồ sơ vẫn tới hộp thư.
    """
    if enqueue(send_job_application_task, app_id):
        enqueue(send_application_receipt_task, app_id)
    else:
        deliver_job_application(app_id)
        deliver_application_receipt(app_id)


# ------------------------------------------------------------------ đào tạo AI doanh nghiệp


def deliver_training_request(req_id: int) -> bool:
    """Email đăng ký đào tạo về hộp thư đào tạo; gửi được thì ghi email_sent_at."""
    from app.db import new_session, utcnow
    from app.models_training import TrainingRequest
    from app.services.notify import send_training_request

    with new_session() as db:
        t = db.get(TrainingRequest, req_id)
        if not t:
            return False
        if t.email_sent_at:
            return True
        if not send_training_request(get_settings(), t):
            return False
        t.email_sent_at = utcnow()
        db.commit()
        return True


def deliver_training_receipt(req_id: int) -> bool:
    from app.db import new_session
    from app.models_training import TrainingRequest
    from app.services.notify import send_training_receipt

    with new_session() as db:
        t = db.get(TrainingRequest, req_id)
        return bool(t) and send_training_receipt(get_settings(), t)


@celery_app.task(name="leadscan.send_training_request", bind=True, max_retries=3)
def send_training_request_task(self, req_id: int) -> None:
    from app.services.notify import mail_provider

    cfg = get_settings()
    if not deliver_training_request(req_id) and mail_provider(cfg) and not cfg.celery_eager:
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=120 * 2**self.request.retries)


@celery_app.task(name="leadscan.send_training_receipt")
def send_training_receipt_task(req_id: int) -> None:
    deliver_training_receipt(req_id)


def enqueue_training_request(req_id: int) -> None:
    """Đăng ký đã lưu DB → email về hộp thư đào tạo + xác nhận cho khách. Không có Redis thì gửi luôn trong request."""
    if enqueue(send_training_request_task, req_id):
        enqueue(send_training_receipt_task, req_id)
    else:
        deliver_training_request(req_id)
        deliver_training_receipt(req_id)


def deliver_epc_application(app_id: int) -> bool:
    """Ghi nhận từng thư EPC để lần thử lại chỉ gửi thư còn thiếu."""
    from sqlalchemy import select

    from app.db import new_session, utcnow
    from app.models_epc import EpcApplication
    from app.routes.epc import load_content
    from app.services.notify import send_epc_application, send_epc_receipt

    cfg = get_settings()
    with new_session() as db:
        a = db.scalar(select(EpcApplication).where(EpcApplication.id == app_id).with_for_update(of=EpcApplication))
        if not a or a.email_sent_at:
            return True
        to = load_content(db).notify_email or cfg.notify_email
        if not a.receipt_sent_at and send_epc_receipt(cfg, a):
            a.receipt_sent_at = utcnow()
        if to and not a.notice_sent_at and send_epc_application(cfg, a, to):
            a.notice_sent_at = utcnow()
        db.commit()
        return bool(a.receipt_sent_at and (not to or a.notice_sent_at))


@celery_app.task(name="leadscan.epc_application", bind=True, max_retries=3)
def epc_application_task(self, app_id: int) -> None:
    from app.services.notify import mail_provider

    cfg = get_settings()
    if not deliver_epc_application(app_id) and mail_provider(cfg) and not cfg.celery_eager:
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=120 * 2**self.request.retries)


def enqueue_epc_application(app_id: int) -> None:
    if not enqueue(epc_application_task, app_id):
        try:
            deliver_epc_application(app_id)
        except Exception:
            log.exception("Không gửi được email EPC cho đơn %s", app_id)


def deliver_epc_access_link(account_id: int, purpose: str) -> bool:
    from sqlalchemy import select

    from app import sites
    from app.db import new_session
    from app.epc_access import new_token
    from app.models_epc_members import EpcAccount
    from app.services.notify import mail_provider, send_mail

    cfg = get_settings()
    if not mail_provider(cfg):
        return False
    activate = purpose == "activate"
    if purpose not in ("activate", "reset"):
        return False
    with new_session() as db:
        a = db.scalar(select(EpcAccount).where(EpcAccount.id == account_id).with_for_update(of=EpcAccount))
        if not a or not a.is_active or bool(a.activated_at) == activate:
            return True
        lifetime = timedelta(days=3) if activate else timedelta(hours=1)
        token = new_token(db, a.id, purpose, lifetime)
        db.commit()
        route = "kich-hoat" if activate else "dat-lai-mat-khau"
        action = "Kích hoạt tài khoản" if activate else "Đặt lại mật khẩu"
        # Fragment giữ token ngoài log của web/proxy và Referer.
        url = f"{sites.url('epc', cfg)}/{route}#ma={token}"
        time = "3 ngày" if activate else "60 phút"
        return send_mail(cfg, f"[EPC] {action}", f"Chào {a.member.full_name},\n\n{action} hội viên EPC tại {url}\n\nLiên kết dùng một lần, có hiệu lực trong {time}.", to=a.email)


@celery_app.task(name="leadscan.epc_access_link", bind=True, max_retries=3)
def epc_access_link_task(self, account_id: int, purpose: str) -> None:
    from app.services.notify import mail_provider

    cfg = get_settings()
    if mail_provider(cfg) and not deliver_epc_access_link(account_id, purpose) and not cfg.celery_eager:
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=120 * 2**self.request.retries)


def enqueue_epc_access_link(account_id: int, purpose: str) -> None:
    if not enqueue(epc_access_link_task, account_id, purpose):
        try:
            deliver_epc_access_link(account_id, purpose)
        except Exception:
            log.exception("Không gửi được liên kết EPC cho tài khoản %s", account_id)


def deliver_training_survey(survey_id: int) -> bool:
    """Email khảo sát đào tạo về hộp thư đào tạo; gửi được thì ghi email_sent_at."""
    from app.db import new_session, utcnow
    from app.models_training import TrainingSurvey
    from app.services.notify import send_training_survey

    with new_session() as db:
        s = db.get(TrainingSurvey, survey_id)
        if not s:
            return False
        if s.email_sent_at:
            return True
        if not send_training_survey(get_settings(), s):
            return False
        s.email_sent_at = utcnow()
        db.commit()
        return True


def deliver_training_survey_receipt(survey_id: int) -> bool:
    """Bản sao khảo sát cho khách (1 lần); gửi được thì ghi receipt_sent_at."""
    from app.db import new_session, utcnow
    from app.models_training import TrainingSurvey
    from app.services.notify import send_training_survey_receipt

    with new_session() as db:
        s = db.get(TrainingSurvey, survey_id)
        if not s:
            return False
        if s.receipt_sent_at:
            return True
        if not send_training_survey_receipt(get_settings(), s):
            return False
        s.receipt_sent_at = utcnow()
        db.commit()
        return True


@celery_app.task(name="leadscan.send_training_survey", bind=True, max_retries=3)
def send_training_survey_task(self, survey_id: int) -> None:
    from app.services.notify import mail_provider

    cfg = get_settings()
    if not deliver_training_survey(survey_id) and mail_provider(cfg) and not cfg.celery_eager:
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=120 * 2**self.request.retries)


@celery_app.task(name="leadscan.send_training_survey_receipt")
def send_training_survey_receipt_task(survey_id: int) -> None:
    deliver_training_survey_receipt(survey_id)


def enqueue_training_survey(survey_id: int) -> None:
    """Khảo sát đã lưu DB → email về hộp thư đào tạo + bản sao cho khách. Không có Redis thì gửi luôn trong request."""
    if enqueue(send_training_survey_task, survey_id):
        enqueue(send_training_survey_receipt_task, survey_id)
    else:
        deliver_training_survey(survey_id)
        deliver_training_survey_receipt(survey_id)


# ------------------------------------------------------------------ làm giàu dữ liệu theo MST (app/enrich/runner.py)


@celery_app.task(name="leadscan.enrich_dispatch")
def enrich_dispatch_task() -> int:
    from app.db import new_session
    from app.enrich import runner

    from app.enrich import documents

    with new_session() as db:
        ids = runner.dispatch(db)
        doc_ids = documents.pending_ids(db)
    for job_id in ids:
        enqueue(enrich_run_job_task, job_id)
    for doc_id in doc_ids:
        enqueue(enrich_fetch_document_task, doc_id)
    return len(ids) + len(doc_ids)


@celery_app.task(name="leadscan.enrich_run_job", acks_late=True)
def enrich_run_job_task(job_id: int) -> str:
    from app.db import new_session
    from app.enrich import runner

    with new_session() as db:
        res = runner.run_job(db, job_id)
    if res.retry_in is not None:  # tên miền đang bận: xếp lại đúng lúc tới lượt
        try:
            enrich_run_job_task.apply_async((job_id,), countdown=res.retry_in, retry=False)
        except Exception as e:  # noqa: BLE001 — Redis lỗi: việc vẫn "queued", recover_stale sẽ trả về pending
            log.warning("Không xếp lại được việc thu thập %s: %s", job_id, e)
    return res.status


@celery_app.task(name="leadscan.enrich_fetch_document", acks_late=True)
def enrich_fetch_document_task(doc_id: int) -> str:
    """Tải + bóc tách một tài liệu công bố thông tin (giai đoạn 3)."""
    from app.db import new_session
    from app.enrich import documents

    with new_session() as db:
        return documents.fetch_document(db, doc_id)


@celery_app.task(name="leadscan.enrich_recrawl")
def enrich_recrawl_task() -> int:
    from app.db import new_session
    from app.enrich import scheduler

    with new_session() as db:
        created = scheduler.schedule_recrawl(db)
    if created:
        enqueue(enrich_dispatch_task)
    return len(created)


@celery_app.task(name="leadscan.enrich_alerts")
def enrich_alerts_task() -> int:
    from app.db import new_session
    from app.enrich import scheduler

    with new_session() as db:
        return scheduler.scan_alerts(db)


@celery_app.task(name="leadscan.enrich_digest")
def enrich_digest_task() -> int:
    from app.db import new_session
    from app.enrich import scheduler

    with new_session() as db:
        return scheduler.send_digests(db)


@celery_app.task(name="leadscan.enrich_raw_purge")
def enrich_raw_purge_task() -> int:
    from app.db import new_session
    from app.enrich import scheduler

    with new_session() as db:
        return scheduler.purge_raw(db)


# ------------------------------------------------------------------ sự kiện (/su-kien)


def deliver_event_registration(reg_id: int) -> bool:
    """Gửi đăng ký sự kiện về hộp thư ban tổ chức (kèm profile PDF lấy từ R2) + email xác nhận cho khách.

    Mỗi phía ghi mốc đã gửi riêng (receipt_sent_at / email_sent_at) nên lần thử lại chỉ gửi phần còn thiếu:
    khách không nhận trùng email khi hộp thư ban tổ chức lỗi, và email của khách lỗi thì vẫn được thử lại.
    Trả về True khi cả hai phía đều đã gửi xong."""
    from app.db import new_session, utcnow
    from app.models_events import EventRegistration
    from app.services import event_files, event_membership, events as ev
    from app.services.notify import profile_attachable, send_event_receipt, send_event_registration
    from app.services.storage import StorageError

    cfg = get_settings()
    granted = event_membership.grant_by_id(reg_id)  # vé 0đ: tặng tài khoản trước để email xác nhận kèm thông tin
    with new_session() as db:
        r = db.get(EventRegistration, reg_id)
        if not r:
            return False
        if not r.receipt_sent_at:
            if granted == "error" and r.status == "paid":
                return False  # cấp tài khoản lỗi → chưa gửi, lần thử lại cấp tiếp rồi mới gửi
            payment = ev.payment_info(r.event, r, cfg) if r.event else None
            if send_event_receipt(cfg, r, payment):
                r.receipt_sent_at = utcnow()
                if r.status == "paid":  # miễn phí: email này đã báo "đăng ký đã được xác nhận"
                    r.confirm_sent_at = r.receipt_sent_at
                    if r.member_granted_at:
                        r.member_mail_sent_at = r.receipt_sent_at  # email đã kèm thông tin tài khoản tặng kèm
                db.commit()
        if r.email_sent_at:
            return bool(r.receipt_sent_at)
        profile = None
        if r.profile_key and profile_attachable(cfg, r):
            try:
                profile = event_files.fetch(r.profile_key)
            except StorageError:
                log.exception("Không lấy được profile của đăng ký #%s trên R2", reg_id)
                return False
        if not send_event_registration(cfg, r, profile):
            return False
        r.email_sent_at = utcnow()
        db.commit()
        return bool(r.receipt_sent_at)


@celery_app.task(name="leadscan.event_registration", bind=True, max_retries=3)
def event_registration_task(self, reg_id: int) -> None:
    cfg = get_settings()
    # Thử lại cả khi chưa cấu hình mail: vé 0đ có thể lỗi ở bước tặng tài khoản thành viên (máy chủ thật luôn có mail)
    if not deliver_event_registration(reg_id) and not cfg.celery_eager:
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=120 * 2**self.request.retries)


def deliver_event_paid(reg_id: int, notify_organizer: bool = True) -> bool:
    """Đăng ký vừa chuyển sang "Đã thanh toán" → email xác nhận cho khách (1 lần duy nhất, ghi confirm_sent_at).

    notify_organizer: OCR tự xác nhận thì báo thêm ban tổ chức; admin tự bấm xác nhận thì không cần.
    Trả về True khi khách đã nhận email xác nhận (hoặc không còn gì để gửi)."""
    from app.db import new_session, utcnow
    from app.models_events import EventRegistration
    from app.services import event_membership
    from app.services.notify import send_event_paid, send_event_receipt

    cfg = get_settings()
    # Tặng tài khoản + thành viên trước (thường đã làm ở enqueue_event_paid — gọi lại không cộng 2 lần). Lỗi → chưa gửi
    # email xác nhận (khách sẽ thiếu thông tin đăng nhập), trả False để task thử lại cả hai bước.
    if event_membership.grant_by_id(reg_id) == "error":
        return False
    with new_session() as db:
        r = db.get(EventRegistration, reg_id)
        if not r or r.status != "paid":
            return True
        if r.confirm_sent_at:
            return True
        if notify_organizer:
            send_event_paid(cfg, r)
        if not send_event_receipt(cfg, r):
            return False
        r.confirm_sent_at = utcnow()
        if r.member_granted_at:
            r.member_mail_sent_at = r.confirm_sent_at  # email xác nhận đã kèm thông tin tài khoản tặng kèm
        db.commit()
        return True


@celery_app.task(name="leadscan.event_paid", bind=True, max_retries=3)
def event_paid_task(self, reg_id: int, notify_organizer: bool = True) -> None:
    cfg = get_settings()
    # Thử lại cả khi chưa cấu hình mail: lỗi có thể nằm ở bước tặng tài khoản thành viên (máy chủ thật luôn có mail)
    if not deliver_event_paid(reg_id, notify_organizer) and not cfg.celery_eager:
        if self.request.retries < self.max_retries:
            # lần thử lại chỉ gửi khách, không báo trùng ban tổ chức
            raise self.retry(args=(reg_id, False), countdown=120 * 2**self.request.retries)


def enqueue_event_registration(reg_id: int) -> None:
    """Redis lỗi → gửi luôn tại chỗ (đăng ký đã nằm trong DB, admin vẫn thấy).
    Vé miễn phí (đã "paid" ngay khi đăng ký) → tặng tài khoản thành viên trước, để email xác nhận kèm thông tin đăng nhập."""
    from app.services import event_membership

    event_membership.grant_by_id(reg_id)  # chưa thanh toán / sự kiện tắt → không làm gì
    if not enqueue(event_registration_task, reg_id):
        try:
            deliver_event_registration(reg_id)
        except Exception:  # noqa: BLE001
            log.exception("Không gửi được email đăng ký sự kiện #%s", reg_id)


def enqueue_event_paid(reg_id: int, notify_organizer: bool = True) -> None:
    """Đăng ký vừa "Đã thanh toán" (OCR khớp, admin xác nhận, đọc lại OCR, MCP): tặng tài khoản thành viên + điểm ngay
    (đồng bộ — admin thấy kết quả liền, email xác nhận kèm thông tin đăng nhập), rồi gửi email nền."""
    from app.services import event_membership

    event_membership.grant_by_id(reg_id)
    if not enqueue(event_paid_task, reg_id, notify_organizer):
        try:
            deliver_event_paid(reg_id, notify_organizer)
        except Exception:  # noqa: BLE001
            log.exception("Không gửi được email xác nhận thanh toán sự kiện #%s", reg_id)


# ------------------------------------------------------------------ ảnh sự kiện (services/event_photos.py)


@celery_app.task(name="leadscan.index_event_photo", bind=True, max_retries=2, acks_late=True)
def index_event_photo_task(self, photo_id: int) -> None:
    """Tạo ảnh nhỏ / xem trước + nhận diện khuôn mặt cho 1 ảnh. Lỗi tạm (R2, face-svc) → thử lại sau 30s, 60s."""
    from app.services import event_photos

    try:
        event_photos.process(photo_id)
    except event_photos.Retry as e:
        if self.request.retries < self.max_retries and not get_settings().celery_eager:
            event_photos.back_to_pending(photo_id, str(e))
            raise self.retry(countdown=30 * 2**self.request.retries) from e
        event_photos.mark_failed(photo_id, str(e))
    except Exception as e:  # noqa: BLE001 — lỗi không lường trước: ghi lại để admin bấm "Nhận diện lại"
        log.exception("Xử lý ảnh sự kiện #%s lỗi", photo_id)
        event_photos.mark_failed(photo_id, f"Lỗi xử lý: {e}")


DRIVE_THROTTLE_WAITS = [300, 600, 1200, 2400, 3600, 3600]  # Google tạm chặn tải mà chưa lấy thêm được ảnh nào: chờ ~3 giờ rồi bỏ


@celery_app.task(name="leadscan.import_photo_source", bind=True, max_retries=3, acks_late=True)
def import_photo_source_task(self, source_id: int) -> None:
    """Lấy ảnh từ 1 thư mục Google Drive — mỗi lượt ≤ 2 phút rồi tự xếp hàng lượt tiếp. Ảnh đã lấy được luôn giữ nguyên.
    - mạng lỗi / Drive báo giới hạn tốc độ → thử lại sau 1, 2, 4 phút;
    - Google tạm chặn tải sau nhiều ảnh (403 giữa chừng) → lượt đó có lấy được ảnh thì chờ 5 phút rồi chạy lượt mới;
      không lấy thêm được ảnh nào thì chờ 5, 10, 20, 40, 60, 60 phút rồi mới báo lỗi."""
    from app.services import event_photo_sources as src
    from app.services.gdrive import DriveThrottled

    eager = get_settings().celery_eager
    try:
        more = src.run(source_id)
    except DriveThrottled as e:
        if eager:
            src.fail(source_id, str(e))
        elif e.progressed:
            src.note_retry(source_id, f"{e} Tự lấy tiếp sau 5 phút.", 300)
            import_photo_source_task.apply_async((source_id,), countdown=300)
        elif self.request.retries < len(DRIVE_THROTTLE_WAITS):
            wait = DRIVE_THROTTLE_WAITS[self.request.retries]
            src.note_retry(source_id, f"{e} Tự lấy tiếp sau {wait // 60} phút.", wait)
            raise self.retry(countdown=wait, max_retries=len(DRIVE_THROTTLE_WAITS)) from e
        else:
            src.fail(source_id, f"{e} Đã chờ ~3 giờ vẫn bị chặn — bấm Đồng bộ lại sau (ảnh đã lấy vẫn giữ).")
        return
    except src.Retry as e:
        if self.request.retries < self.max_retries and not eager:
            wait = 60 * 2**self.request.retries
            src.note_retry(source_id, f"Đang thử lại: {e}", wait)
            raise self.retry(countdown=wait) from e
        src.fail(source_id, str(e))
        return
    except Exception as e:  # noqa: BLE001
        log.exception("Lấy ảnh từ Drive (nguồn #%s) lỗi", source_id)
        src.fail(source_id, f"Lỗi: {e}")
        return
    if more:
        enqueue(import_photo_source_task, source_id)


@celery_app.task(name="leadscan.relocate_event_photos", acks_late=True)
def relocate_event_photos_task(event_id: int) -> None:
    """Chuyển tệp R2 của ảnh vừa gộp nhóm về thư mục của sự kiện giữ ảnh, mỗi lượt 200 ảnh."""
    from app.services import event_photo_groups

    try:
        more = event_photo_groups.relocate(event_id)
    except Exception:  # noqa: BLE001 — R2 lỗi: lượt dọn 30 phút sau làm tiếp
        log.exception("Chuyển thư mục ảnh của sự kiện #%s lỗi", event_id)
        return
    if more:
        enqueue(relocate_event_photos_task, event_id)


@celery_app.task(name="leadscan.event_photos_cleanup")
def event_photos_cleanup_task() -> None:
    from app.services import event_photo_groups, event_photo_sources, event_photos

    out = event_photos.cleanup()
    out["drive_requeued"] = event_photo_sources.cleanup()
    out["groups_merged"] = event_photo_groups.link_all()  # sự kiện cùng tên + cùng ngày ở nhiều trang → chung 1 bộ ảnh
    relocate = event_photo_groups.needs_relocate()
    for eid in relocate:
        event_photo_groups.enqueue_relocate(eid)
    out["relocate"] = len(relocate)
    if any(out.values()):
        log.info("Dọn ảnh sự kiện: %s", out)


# ------------------------------------------------------------------ thư viện tài nguyên: AI soạn playbook


def run_resource_playbook(playbook_id: int) -> None:
    from app.db import new_session
    from app.resources import ai_playbook

    with new_session() as db:
        ai_playbook.run(db, playbook_id)


@celery_app.task(name="leadscan.resource_generate")
def resource_generate_task(playbook_id: int) -> None:
    run_resource_playbook(playbook_id)


def run_resource_index(resource_id: int) -> None:
    from app.db import new_session
    from app.resources import chunks

    with new_session() as db:
        chunks.reindex(db, resource_id)


@celery_app.task(name="leadscan.resource_index")
def resource_index_task(resource_id: int) -> None:
    run_resource_index(resource_id)


@celery_app.task(name="leadscan.resource_index_stale")
def resource_index_stale_task() -> None:
    from app.db import new_session
    from app.resources import chunks

    with new_session() as db:
        chunks.reindex_stale(db)


def run_newsletter_send(issue_id: int) -> None:
    from app.db import new_session
    from app.resources import digest

    with new_session() as db:
        digest.send_issue(db, issue_id)


@celery_app.task(name="leadscan.newsletter_send")
def newsletter_send_task(issue_id: int) -> None:
    run_newsletter_send(issue_id)


@celery_app.task(name="leadscan.newsletter_draft")
def newsletter_draft_task() -> None:
    """7h thứ Hai: ghép bản nháp bản tin tuần (người duyệt bấm gửi ở /admin/tai-nguyen/ban-tin)."""
    from app.db import new_session
    from app.resources import digest

    with new_session() as db:
        digest.build_draft(db)
