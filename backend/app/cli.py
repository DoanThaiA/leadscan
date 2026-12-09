"""Lệnh quản trị LeadScan.

    python -m app.cli create-admin --email a@b.vn --name "Nguyễn Văn A"   # tạo/đặt lại tài khoản quản trị
    python -m app.cli diagnose                                          # kiểm tra DB, Redis, SMTP
    python -m app.cli send-test-mail [--to a@b.vn]                      # gửi thử 1 email (mặc định tới NOTIFY_EMAIL)
    python -m app.cli import-legacy DIR                                 # nhập hồ sơ JSON từ bản PHP cũ
    python -m app.cli crawl-profit500 --chart 12 --year 2026 --purposes ban_hang_b2b   # quét PROFIT500 vào phân hệ làm giàu MST
    python -m app.cli import-opportunities FILE.json [--publish]        # nhập cơ hội từ file JSON (mặc định: nháp)
    python -m app.cli import-job data/jobs/truong-phong-kinh-doanh.json # đăng / cập nhật bài tuyển dụng từ file JSON
    python -m app.cli move-event-registrations --email a@b.vn [--apply]  # chuyển đăng ký sự kiện sang cổng c89 (chạy thử nếu thiếu --apply)
    python -m app.cli event-members [--event SLUG] [--approve-by ADMIN_EMAIL] [--apply] [--no-email]  # chạy bù tặng thành viên cho vé đã thanh toán
    python -m app.cli import-resources data/tai-nguyen [--demand-report] [--status published]  # nhập tài liệu thư viện (mặc định nháp)

Mật khẩu lấy từ biến môi trường LEADSCAN_ADMIN_PASSWORD nếu có, nếu không sẽ hỏi khi chạy.
"""

import argparse
import getpass
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text

from app.config import get_settings
from app.db import get_engine, new_session, utcnow
from app.models import Activity, AdminUser, Company, Contact, Profile
from app.registration_form import tax_key
from app.security import hash_password


def cmd_create_admin(args) -> int:
    email = args.email.strip().lower()
    password = os.environ.get("LEADSCAN_ADMIN_PASSWORD") or getpass.getpass("Mật khẩu (tối thiểu 10 ký tự): ")
    if len(password) < 10:
        print("Mật khẩu phải có ít nhất 10 ký tự.")
        return 1
    from app import sites

    site = (args.site or "").strip().lower() or None
    if site and site not in sites.PORTALS:
        print(f"--site chỉ nhận: {', '.join(sites.PORTALS)}")
        return 1
    with new_session() as db:
        user = db.scalar(select(AdminUser).where(AdminUser.email == email))
        if user:
            user.password_hash, user.role, user.is_active = hash_password(password), "admin", True
            if args.name:
                user.full_name = args.name
            if args.site is not None:
                user.site = site
            action = "Đã đặt lại mật khẩu và quyền quản trị cho"
        else:
            db.add(AdminUser(email=email, full_name=args.name or email, role="admin", site=site, password_hash=hash_password(password)))
            action = "Đã tạo tài khoản quản trị"
        db.commit()
    where = f" (cổng sự kiện {sites.NAMES[site]}, đăng nhập tại {sites.admin_url(site)})" if site else ""
    print(f"{action} {email}{where}")
    return 0


def _line(ok: bool, label: str, detail: str = "") -> None:
    print(("[ OK ] " if ok else "[LỖI] ") + label + (f" — {detail}" if detail else ""))


def cmd_diagnose(_args) -> int:
    cfg = get_settings()
    _line(sys.version_info >= (3, 12), f"Python {sys.version.split()[0]}", "cần 3.12 trở lên")

    db_url = cfg.database_url.split("@")[-1]
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        _line(True, "Kết nối cơ sở dữ liệu", db_url)
    except Exception as e:  # noqa: BLE001
        _line(False, "Kết nối cơ sở dữ liệu", f"{db_url}: {e}")
        return 1

    try:
        import redis

        redis.Redis.from_url(cfg.redis_url, socket_connect_timeout=2).ping()
        _line(True, "Kết nối Redis", cfg.redis_url.split("@")[-1])
    except Exception as e:  # noqa: BLE001
        _line(False, "Kết nối Redis", str(e))

    from app.services.notify import mail_provider

    prov = mail_provider(cfg)
    _line(bool(prov), "Gửi email", f"qua {prov}, từ {cfg.mail_from_name} <{cfg.notify_from}>" if prov else "chưa cấu hình Resend/SMTP — không gửi được email")
    _line(bool(cfg.invoice_email), "Email nhận yêu cầu xuất hoá đơn", cfg.invoice_email)
    _line(True, "Email báo đăng ký mới", cfg.notify_email or "(để trống — không gửi)")
    _line(cfg.cookie_secure, "Cookie đăng nhập chỉ qua HTTPS", "" if cfg.cookie_secure else "đang tắt (chỉ nên tắt khi chạy local)")

    with new_session() as db:
        admins = db.scalar(select(func.count()).select_from(AdminUser).where(AdminUser.role == "admin", AdminUser.is_active))
        _line(bool(admins), f"Tài khoản quản trị đang hoạt động: {admins}", "" if admins else "chạy create-admin để tạo")
        counts = dict(db.execute(select(Company.status, func.count()).group_by(Company.status)).all())
    from app.services import usage

    used = usage.calls_this_month("cohere")
    if cfg.cohere_api_key:
        limit = f"/{cfg.cohere_monthly_limit}" if cfg.cohere_monthly_limit else " (không giới hạn)"
        _line(not cfg.cohere_monthly_limit or used < cfg.cohere_monthly_limit, "Embedding Cohere", f"{cfg.cohere_doc_model} / {cfg.cohere_query_model} — đã gọi {used}{limit} lần tháng này")
    else:
        _line(False, "Embedding Cohere", "chưa đặt COHERE_API_KEY — đang dùng vector hash (chỉ nên dùng khi chạy thử)")
    from app import ai

    chat = f" — chat Cohere đã gọi {usage.calls_this_month('cohere-chat')}/{cfg.cohere_chat_monthly_limit} lần tháng này" if cfg.cohere_api_key else ""
    _line(bool(cfg.deepseek_api_key), "AI sinh văn bản", ai.describe() + chat + ("" if cfg.deepseek_api_key else " — chưa có DEEPSEEK_API_KEY để dự phòng"))
    with new_session() as db:
        print("Khách hàng theo trạng thái: " + (", ".join(f"{k}={v}" for k, v in counts.items()) or "(chưa có)"))
    return 0


def _parse_dt(v: str | None) -> datetime | None:
    if not v:
        return None
    dt = datetime.fromisoformat(v)  # PHP date('c') luôn có múi giờ, phòng hờ thì coi là giờ VN
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    return dt.astimezone(UTC).replace(tzinfo=None)


def cmd_import_legacy(args) -> int:
    files = sorted(Path(args.dir).glob("LS-*.json"))
    if not files:
        print(f"Không thấy file LS-*.json trong {args.dir}")
        return 1
    added = skipped = 0
    with new_session() as db:
        for f in files:
            rec = json.loads(f.read_text(encoding="utf-8"))
            d = rec.get("data") or {}
            tkey = tax_key(d.get("tax_code", ""))
            if db.scalar(select(Company.id).where((Company.code == rec["code"]) | (Company.tax_key == tkey))):
                skipped += 1
                continue
            c = Company(
                code=rec["code"],
                name=d.get("company_name", ""),
                tax_code=d.get("tax_code", ""),
                tax_key=tkey,
                industry=d.get("industry", ""),
                company_size=d.get("company_size", ""),
                province=d.get("province", ""),
                address=d.get("address", ""),
                website=d.get("website", ""),
                source="landing-php",
                ip=rec.get("ip", ""),
                created_at=_parse_dt(rec.get("created_at")) or utcnow(),
            )
            c.contacts.append(
                Contact(
                    full_name=d.get("contact_name", ""), position=d.get("position", ""),
                    email=d.get("email", ""), phone=d.get("phone", ""), is_primary=True,
                )
            )
            c.profile = Profile(
                offering=d.get("offering", ""), target_customers=d.get("target_customers", ""),
                target_regions=d.get("target_regions", []), opp_types=d.get("opp_types", []),
                expected_tickets=d.get("expected_tickets", ""), notes=d.get("notes", ""),
            )
            c.activities.append(Activity(kind="created", content="Nhập từ hệ thống đăng ký cũ (PHP)", created_at=c.created_at))
            db.add(c)
            added += 1
        db.commit()
    print(f"Đã nhập {added} hồ sơ, bỏ qua {skipped} hồ sơ đã có.")
    return 0


def cmd_send_test_mail(args) -> int:
    from app.services.notify import mail_provider, send_mail

    cfg = get_settings()
    to = (args.to or cfg.notify_email).strip()
    prov = mail_provider(cfg)
    if not prov:
        print("Chưa cấu hình gửi email: đặt LEADSCAN_RESEND_API_KEY (hoặc LEADSCAN_SMTP_*) trong .env")
        return 1
    if not to:
        print("Chưa có người nhận: thêm --to email@... hoặc đặt LEADSCAN_NOTIFY_EMAIL trong .env")
        return 1
    print(f"Gửi thử qua {prov}, từ {cfg.mail_from_name} <{cfg.notify_from}> tới {to} ...")
    ok = send_mail(cfg, "[LeadScan] Email thử", "Đây là email thử từ hệ thống LeadScan. Nhận được email này nghĩa là cấu hình gửi mail đã đúng.", to=to)
    print("Đã gửi — kiểm tra hộp thư (cả mục Spam/Quảng cáo)." if ok else "Gửi KHÔNG thành công — xem lý do ở dòng log phía trên.")
    return 0 if ok else 1


def cmd_import_opportunities(args) -> int:
    """Nhập cơ hội từ file JSON (danh sách object theo đúng trường của form admin).

    Kiểm tra bằng cùng schema với form admin (OppIn). Chạy lại không nhân đôi:
    bỏ qua cơ hội đã có cùng tiêu đề + bên có nhu cầu. Mặc định lưu dạng nháp để admin
    duyệt giá/điểm rồi mới mở bán; --publish để mở bán ngay.
    """
    from pydantic import ValidationError

    from app.models import Opportunity
    from app.routes.admin_commerce import _apply_opp, _next_opp_code
    from app.schemas_commerce import OppIn

    path = Path(args.file)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"Không đọc được {path}: {e}")
        return 1
    items = raw.get("opportunities") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        print('File phải là danh sách cơ hội hoặc {"opportunities": [...]}')
        return 1

    bodies: list[OppIn] = []
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            print(f"#{i}: không phải object")
            return 1
        it = {k: v for k, v in it.items() if not k.startswith("_")}  # trường "_..." chỉ là ghi chú trong file
        if args.publish:
            it["status"] = "published"
        try:
            bodies.append(OppIn.model_validate(it))
        except ValidationError as e:
            print(f"#{i} {it.get('title', '')!r} không hợp lệ:")
            for err in e.errors():
                print(f"   - {'.'.join(str(x) for x in err['loc'])}: {err['msg']}")
            return 1

    added = skipped = 0
    new_opps = []
    with new_session() as db:
        admin_id = db.scalar(select(AdminUser.id).where(AdminUser.email == args.by)) if args.by else None
        for b in bodies:
            dup = db.scalar(select(Opportunity.code).where(Opportunity.title == b.title, Opportunity.buyer_name == b.buyer_name))
            if dup:
                print(f"  bỏ qua (đã có {dup}): {b.title}")
                skipped += 1
                continue
            o = Opportunity(code=_next_opp_code(db), title=b.title, created_by_id=admin_id)
            _apply_opp(o, b)
            db.add(o)
            db.flush()
            new_opps.append(o)
            print(f"  + {o.code} [{o.status}] {o.title}")
            added += 1
        if args.dry_run:
            db.rollback()
            print(f"Chạy thử: hợp lệ {len(bodies)} cơ hội, sẽ thêm {added}, bỏ qua {skipped}. Chưa lưu gì.")
        else:
            from app.services import matching

            from app.services.embedding import EmbeddingError

            published = [o for o in new_opps if o.status == "published"]
            try:
                matching.sync_opp_embeddings(db, get_settings(), published)  # nhúng theo lô: 96 phiếu / 1 lần gọi Cohere
                semantic = True
            except EmbeddingError as e:
                print(f"Không lấy được embedding ({e}) → so khớp bằng tiêu chí + từ khoá.")
                semantic = False
            for o in published:
                matching.match_opportunity(db, o, semantic=semantic)  # cơ hội mới mở bán → so với các phiếu tìm đã có
            db.commit()
            print(f"Đã thêm {added}, bỏ qua {skipped}.")
    return 0


def cmd_import_job(args) -> int:
    """Đăng hoặc cập nhật bài tuyển dụng từ file JSON (1 bài hoặc danh sách; trường như form admin, JobIn).

    Khớp theo slug: chưa có → tạo mới, đã có → ghi đè nội dung (chạy lại sau khi sửa file là đồng bộ).
    Trạng thái lấy theo file; --status để ép (draft / published / closed).
    """
    from pydantic import ValidationError

    from app.models import JobPost
    from app.routes.admin_jobs import _apply
    from app.schemas_jobs import JobIn, slugify

    path = Path(args.file)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"Không đọc được {path}: {e}")
        return 1
    items = raw if isinstance(raw, list) else [raw]

    bodies: list[JobIn] = []
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            print(f"#{i}: không phải object")
            return 1
        it = {k: v for k, v in it.items() if not k.startswith("_")}  # trường "_..." chỉ là ghi chú trong file
        if args.status:
            it["status"] = args.status
        try:
            b = JobIn.model_validate(it)
        except ValidationError as e:
            print(f"#{i} {it.get('title', '')!r} không hợp lệ:")
            for err in e.errors():
                print(f"   - {'.'.join(str(x) for x in err['loc'])}: {err['msg']}")
            return 1
        b.slug = b.slug or slugify(b.title)
        bodies.append(b)

    with new_session() as db:
        admin_id = db.scalar(select(AdminUser.id).where(AdminUser.email == args.by)) if args.by else None
        for b in bodies:
            j = db.scalar(select(JobPost).where(JobPost.slug == b.slug))
            action = "cập nhật" if j else "thêm"
            if not j:
                j = JobPost(created_by_id=admin_id)
            _apply(db, j, b)  # điền nội dung trước rồi mới add (tránh autoflush bản ghi trống)
            db.add(j)
            db.flush()
            print(f"  {action} [{j.status}] /tuyen-dung/{j.slug} — {j.title}")
        if args.dry_run:
            db.rollback()
            print("Chạy thử: dữ liệu hợp lệ, chưa lưu gì.")
        else:
            db.commit()
    return 0


def _section_id(db, slug: str) -> int:
    """Danh mục theo slug; "dao-tao" (Đào tạo) tự tạo nếu DB chưa có. Danh mục khác phải tạo trước trong trang quản trị."""
    from app.models import ArticleSection
    from app.models_training import TRAINING_SECTION_DESC, TRAINING_SECTION_NAME, TRAINING_SECTION_SLUG

    sec = db.scalar(select(ArticleSection).where(ArticleSection.slug == slug))
    if not sec and slug == TRAINING_SECTION_SLUG:
        sec = ArticleSection(slug=slug, name=TRAINING_SECTION_NAME, description=TRAINING_SECTION_DESC, sort_order=4)
        db.add(sec)
        db.flush()
    if not sec:
        raise SystemExit(f"Chưa có danh mục '{slug}' — tạo trong /admin/bai-viet trước.")
    return sec.id


def cmd_import_articles(args) -> int:
    """Đăng / cập nhật bài cẩm nang từ file JSON (1 bài hoặc danh sách; trường như form admin) hoặc thư mục *.json.

    Khớp theo slug: chưa có → tạo mới, đã có → ghi đè nội dung. Trạng thái theo file (mặc định nháp); --status để ép.
    """
    from pydantic import ValidationError

    from app.models import Article
    from app.routes.articles import ArticleIn, apply
    from app.schemas_jobs import slugify

    path = Path(args.path)
    files = sorted(path.glob("*.json")) if path.is_dir() else [path]
    items: list[dict] = []
    for f in files:
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"Không đọc được {f}: {e}")
            return 1
        items += raw if isinstance(raw, list) else [raw]

    bodies: list[ArticleIn] = []
    section_of: dict[int, str] = {}  # vị trí bài → slug danh mục ghi trong file ("section": "dao-tao")
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            print(f"#{i}: không phải object")
            return 1
        it = {k: v for k, v in it.items() if not k.startswith("_")}
        if isinstance(it.get("section"), str):
            section_of[len(bodies)] = it.pop("section").strip()
        if isinstance(it.get("body"), list):  # cho phép viết body thành mảng dòng cho dễ đọc
            it["body"] = "\n".join(it["body"])
        if args.status:
            it["status"] = args.status
        try:
            b = ArticleIn.model_validate(it)
        except ValidationError as e:
            print(f"#{i} {it.get('title', '')!r} không hợp lệ:")
            for err in e.errors():
                print(f"   - {'.'.join(str(x) for x in err['loc'])}: {err['msg']}")
            return 1
        b.slug = b.slug or slugify(b.title)
        bodies.append(b)

    with new_session() as db:
        admin_id = db.scalar(select(AdminUser.id).where(AdminUser.email == args.by)) if args.by else None
        for idx, b in enumerate(bodies):
            if idx in section_of:
                b.section_id = _section_id(db, section_of[idx])
            a = db.scalar(select(Article).where(Article.slug == b.slug))
            action = "cập nhật" if a else "thêm"
            if not a:
                a = Article(created_by_id=admin_id)
            apply(db, a, b)
            db.add(a)
            db.flush()
            where = "/cam-nang" if not a.section or a.section.slug == "cam-nang" else f"/bai-viet/{a.section.slug}"
            print(f"  {action} [{a.status}] {where}/{a.slug} — {a.title}")
        if args.dry_run:
            db.rollback()
            print("Chạy thử: dữ liệu hợp lệ, chưa lưu gì.")
        else:
            db.commit()
    return 0


def _lines(v):
    """Cho phép viết chữ dài thành mảng dòng trong JSON cho dễ đọc."""
    return "\n".join(v) if isinstance(v, list) else v


def _resource_tags(db, wanted: list[dict]) -> list[int]:
    """[{"kind": "skill", "name": "Chốt đơn B2B", "is_topic": true}] → id thẻ (chưa có thì tạo, khớp theo loại + slug của tên)."""
    from app.models_resources import TAG_KINDS, ResourceTag
    from app.schemas_jobs import slugify

    ids = []
    for t in wanted:
        kind, name = t.get("kind", "skill"), str(t.get("name", "")).strip()
        if kind not in TAG_KINDS or not name:
            raise SystemExit(f"Thẻ không hợp lệ: {t}")
        slug = slugify(name, max_len=80)
        tag = db.scalar(select(ResourceTag).where(ResourceTag.kind == kind, ResourceTag.slug == slug))
        if not tag:
            tag = ResourceTag(kind=kind, slug=slug, name=name, description=str(t.get("description", ""))[:400],
                              is_topic=bool(t.get("is_topic")) and kind == "skill")
            db.add(tag)
            db.flush()
        ids.append(tag.id)
    return ids


def _resource_people(db, wanted: list[dict]) -> list[dict]:
    """[{"name": "Đội ngũ LeadScan", "role": "author", "bio": "..."}] → [{"person_id", "role"}] (chưa có thì tạo, khớp theo tên)."""
    from app.models_resources import PERSON_ROLES, ResourcePerson
    from app.routes.resources import _unique_person_slug

    out = []
    for p in wanted:
        name, role = str(p.get("name", "")).strip(), p.get("role", "author")
        if not name or role not in PERSON_ROLES:
            raise SystemExit(f"Diễn giả / tác giả không hợp lệ: {p}")
        person = db.scalar(select(ResourcePerson).where(ResourcePerson.name == name))
        if not person:
            person = ResourcePerson(name=name, slug=_unique_person_slug(db, "", name), title=str(p.get("title", ""))[:160],
                                    bio=str(p.get("bio", ""))[:2000])
            db.add(person)
            db.flush()
        out.append({"person_id": person.id, "role": role})
    return out


def cmd_import_resources(args) -> int:
    """Tạo / cập nhật tài liệu thư viện tài nguyên từ file JSON (1 tài liệu hoặc danh sách; trường như form quản trị) hoặc thư mục *.json.

    Khớp theo slug: chưa có → tạo mới, đã có → ghi đè (lưu bản cũ vào lịch sử). Thêm so với form: "tags" và "people" ghi bằng TÊN
    (chưa có thì tạo); "summary" / "body" viết được thành mảng dòng; khoá bắt đầu bằng "_" là ghi chú, bỏ qua.
    Trạng thái: --status > file > tài liệu đã có giữ nguyên > nháp. Video chưa có link YouTube luôn giữ nháp.
    --demand-report: thêm Báo cáo nhu cầu B2B tính từ cơ hội đã đăng (app/resources/demand_report.py).
    Vector tìm theo nghĩa do việc nền định kỳ dựng sau (không gọi Cohere ở đây).
    """
    from pydantic import ValidationError

    from app.models_resources import Resource
    from app.resources import catalog, chunks, demand_report
    from app.resources.content import ResourceIn

    path = Path(args.path) if args.path else None
    files = (sorted(path.glob("*.json")) if path.is_dir() else [path]) if path else []
    items: list[dict] = []
    for f in files:
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"Không đọc được {f}: {e}")
            return 1
        items += raw if isinstance(raw, list) else [raw]

    with new_session() as db:
        if args.demand_report:
            doc, n = demand_report.build(db, args.days)
            if n == 0:
                print(f"Bỏ qua báo cáo nhu cầu: chưa có cơ hội nào đăng trong {args.days} ngày.")
            else:
                if n < 10:
                    print(f"Lưu ý: báo cáo nhu cầu chỉ dựa trên {n} cơ hội — xem lại trước khi đăng.")
                items.append({**doc, "tags": [{"kind": "series", "name": "Báo cáo LeadScan"}], "people": [{"name": "Đội ngũ LeadScan", "role": "author"}]})
        if not items:
            print("Không có tài liệu nào để nhập.")
            return 1

        admin_id = db.scalar(select(AdminUser.id).where(AdminUser.email == args.by)) if args.by else None
        for i, it in enumerate(items, 1):
            if not isinstance(it, dict):
                print(f"#{i}: không phải object")
                return 1
            it = {k: v for k, v in it.items() if not k.startswith("_")}
            it["summary"] = _lines(it.get("summary", ""))
            for lesson in (it.get("content") or {}).get("lessons") or []:
                lesson["body"] = _lines(lesson.get("body", ""))
                lesson["apply"] = _lines(lesson.get("apply", ""))
            it["tag_ids"] = _resource_tags(db, it.pop("tags", []))
            it["people"] = _resource_people(db, it.pop("people", []))
            if args.status:
                it["status"] = args.status
            explicit = "status" in it  # không ghi trạng thái → tài liệu đã có giữ nguyên (chạy lại không gỡ bài đã đăng), tài liệu mới là nháp
            if it.get("kind") == "video" and not it.get("youtube") and it.get("status") == "published":
                print(f"  ! {it.get('title', '')!r}: video chưa có link YouTube → giữ nháp")
                it["status"] = "draft"
            try:
                body = ResourceIn.model_validate(it)
            except ValidationError as e:
                print(f"#{i} {it.get('title', '')!r} không hợp lệ:")
                for err in e.errors():
                    print(f"   - {'.'.join(str(x) for x in err['loc'])}: {err['msg']}")
                db.rollback()
                return 1
            r = db.scalar(select(Resource).where(Resource.slug == body.slug)) if body.slug else None
            action = "cập nhật" if r else "thêm"
            if r and not explicit:
                body.status = r.status
            if r:
                before = catalog.form_of(r)
                catalog.apply(db, r, body)
                catalog.save_revision(db, r, before, admin_id, "Nhập từ file")
            else:
                r = Resource(created_by_id=admin_id)
                catalog.apply(db, r, body)
                db.add(r)
            chunks.refresh(db, r)
            chunks.mark_stale(db, [r.id])  # vector dựng ở việc nền định kỳ
            print(f"  {action} [{r.kind}/{r.status}/{r.access}] /tai-nguyen/{r.slug} — {r.title}")
        if args.dry_run:
            db.rollback()
            print("Chạy thử: dữ liệu hợp lệ, chưa lưu gì.")
        else:
            db.commit()
            print("Đã lưu. Xem và đăng tại /admin/tai-nguyen.")
    return 0


def cmd_embed(args) -> int:
    """Nhúng (embedding Cohere) mọi phiếu cơ hội — kể cả nháp/đã đóng — và phiếu tìm cơ hội, không so khớp.

    Mặc định chỉ nhúng phiếu chưa có vector, khác model hoặc đã sửa nội dung; --force nhúng lại tất cả.
    Gộp 96 phiếu vào 1 lần gọi Cohere.
    """
    from app.models import Opportunity, SearchRequest
    from app.services import matching, usage
    from app.services.embedding import EmbeddingError, current_model

    cfg = get_settings()
    if not cfg.cohere_api_key:
        print("Chưa đặt COHERE_API_KEY → sẽ dùng vector hash (chỉ nên dùng khi chạy thử).")
    before = usage.calls_this_month("cohere")
    with new_session() as db:
        stmt = select(Opportunity).order_by(Opportunity.id)
        if args.status:
            stmt = stmt.where(Opportunity.status == args.status)
        opps = list(db.scalars(stmt).unique())
        reqs = list(db.scalars(select(SearchRequest).order_by(SearchRequest.id)).unique())
        try:
            n_opp = matching.sync_opp_embeddings(db, cfg, opps, force=args.force)
            n_req = matching.sync_request_embeddings(db, cfg, reqs, force=args.force)
        except EmbeddingError as e:
            db.rollback()
            print(f"Lỗi khi gọi Cohere: {e}")
            print("Chưa lưu gì. Kiểm tra COHERE_API_KEY / hạn mức tháng rồi chạy lại.")
            return 1
        db.commit()
    used = usage.calls_this_month("cohere") - before
    print(f"Model: {current_model(cfg)}")
    print(f"Đã nhúng {n_opp}/{len(opps)} phiếu cơ hội và {n_req}/{len(reqs)} phiếu tìm cơ hội (phiếu còn lại đã có vector, bỏ qua).")
    if cfg.cohere_api_key:
        print(f"Tốn {used} lần gọi Cohere; tháng này đã dùng {usage.calls_this_month('cohere')}"
              + (f"/{cfg.cohere_monthly_limit}." if cfg.cohere_monthly_limit else "."))
    print("Chạy tiếp `python -m app.cli rematch` để so khớp lại và cập nhật Tất cả cơ hội của khách.")
    return 0


def cmd_rematch(args) -> int:
    """Tính lại toàn bộ điểm phù hợp (sau khi đổi thuật toán hoặc mô hình embedding)."""
    from app.services import matching

    with new_session() as db:
        reqs, pairs, note = matching.rematch_all(db, reembed=args.reembed)
        db.commit()
    print(f"Đã so khớp lại {reqs} phiếu tìm cơ hội, tổng {pairs} cặp cơ hội phù hợp.")
    if note:
        print(f"Lưu ý: không lấy được embedding ({note}) → đã so khớp bằng tiêu chí + từ khoá. Chạy lại khi Cohere dùng được.")
    return 0


def _purposes_arg(raw: str) -> list[str] | None:
    from app.models_enrich import PURPOSES

    purposes = [p.strip() for p in (raw or "").split(",") if p.strip()]
    if not purposes or any(p not in PURPOSES for p in purposes):
        print("Khai --purposes (mục đích sử dụng được phép của lô, phân cách bằng dấu phẩy), chọn trong: " + ", ".join(f"{k} = {v}" for k, v in PURPOSES.items()))
        return None
    return purposes


def _user_arg(db, email: str):
    return db.scalar(select(AdminUser).where(AdminUser.email == email.strip().lower())) if email else None


def cmd_crawl_profit500(args) -> int:
    from app.services import profit500

    if args.chart not in profit500.CHARTS:
        print("Bảng xếp hạng không hợp lệ. Chọn: " + ", ".join(f"{k} = {v}" for k, v in profit500.CHARTS.items()))
        return 1
    purposes = _purposes_arg(args.purposes)
    if purposes is None:
        return 1
    with new_session() as db:
        stats = profit500.crawl(
            db, chart=args.chart, year=args.year, purposes=purposes, user=_user_arg(db, args.by),
            limit=args.limit, page_size=args.page_size, update=args.update, delay=args.delay,
        )
    print()
    print(
        f"Xong: {stats.created} MST mới, {stats.updated} MST đã có được ghi thêm, bỏ qua {stats.skipped}, "
        f"không có MST {stats.no_mst}, lỗi {len(stats.errors)}" + (f" — lô #{stats.batch_id}" if stats.batch_id else "")
    )
    for e in stats.errors[:20]:
        print("  - " + e)
    return 1 if stats.errors and not (stats.created or stats.updated or stats.skipped) else 0


def _read_emails(args) -> list[str]:
    """Email từ --email (lặp được, hoặc cách nhau dấu phẩy) và --emails-file (mỗi dòng 1 email, hoặc CSV: lấy ô có @)."""
    out: list[str] = []
    for v in args.email or []:
        out += [x for x in v.replace(";", ",").split(",")]
    if args.emails_file:
        for line in Path(args.emails_file).read_text(encoding="utf-8-sig").splitlines():
            out += [c for c in line.replace(";", ",").replace("\t", ",").split(",") if "@" in c]
    seen: dict[str, None] = {}
    for x in out:
        x = x.strip().strip('"').strip().lower()
        if x and "@" in x:
            seen.setdefault(x, None)
    return list(seen)


def cmd_move_event_registrations(args) -> int:
    """Chuyển đăng ký sự kiện (theo email) từ sự kiện gốc trên LeadScan sang bản sự kiện của 1 cổng (c89 / epc).

    LeadScan và các cổng dùng CHUNG 1 DB: chuyển = đổi event_id + site của dòng đăng ký sang sự kiện đích.
    Mã đăng ký, trạng thái thanh toán, giờ check-in, profile PDF, ảnh chuyển khoản giữ nguyên; không gửi email nào.
    Mặc định chỉ chạy thử (in danh sách); thêm --apply mới ghi vào DB.
    """
    from app import sites
    from app.models_events import Event, EventRegistration

    site = args.to_site.strip().lower()
    if site not in sites.PORTALS:
        print(f"--to-site chỉ nhận: {', '.join(sites.PORTALS)}")
        return 1
    emails = _read_emails(args)
    if not emails and not args.all:
        print("Cần --email / --emails-file, hoặc --all để chuyển mọi đăng ký của sự kiện gốc.")
        return 1
    if emails and args.all:
        print("Dùng --all thì không truyền thêm email.")
        return 1

    with new_session() as db:
        src = db.scalar(select(Event).where(Event.slug == args.from_event))
        if not src:
            print(f"Không tìm thấy sự kiện gốc: {args.from_event}")
            return 1
        dst_slug = args.to_event or f"{args.from_event}-{site}"
        dst = db.scalar(select(Event).where(Event.slug == dst_slug))
        if not dst:
            print(f"Không tìm thấy sự kiện đích: {dst_slug}")
            return 1
        if dst.site != site:
            print(f"Sự kiện đích {dst_slug} thuộc trang '{dst.site}', không phải '{site}'.")
            return 1
        if dst.id == src.id:
            print("Sự kiện gốc và đích là một.")
            return 1

        stmt = select(EventRegistration).where(EventRegistration.event_id == src.id).order_by(EventRegistration.id)
        if emails:
            stmt = stmt.where(func.lower(EventRegistration.email).in_(emails))
        rows = list(db.scalars(stmt))
        already = {
            e.lower()
            for e in db.scalars(select(EventRegistration.email).where(EventRegistration.event_id == dst.id))
        }

        print(f"Từ : [{src.site}] {src.title} ({src.slug})")
        print(f"Sang: [{dst.site}] {dst.title} ({dst.slug})")
        moved = skipped = 0
        for r in rows:
            flag = ""
            if r.email.lower() in already and not args.allow_duplicate:
                skipped += 1
                print(f"  BỎ QUA  {r.code}  {r.email:<35} {r.full_name} — đã có đăng ký cùng email ở sự kiện đích")
                continue
            # Tính lại tiền đơn theo bảng giá (ticket_types) của sự kiện đích; hạng vé không có ở đích cũng coi là khác
            prices = {t.get("id"): t.get("price", 0) for t in (dst.ticket_types or [])}
            items = r.items or []
            if not items or any(x.get("id") not in prices for x in items) or r.amount != sum(
                prices[x["id"]] * int(x.get("qty") or 0) for x in items
            ):
                flag = "  (phí khác bảng giá sự kiện đích, giữ nguyên số đã đăng ký)"
            print(f"  CHUYỂN  {r.code}  {r.email:<35} {r.full_name} · {r.status}{flag}")
            moved += 1
            if args.apply:
                r.event_id, r.site, r.event_title = dst.id, dst.site, dst.title
        found = {r.email.lower() for r in rows}
        missing = [e for e in emails if e not in found]
        for e in missing:
            print(f"  KHÔNG THẤY  {e} — không có đăng ký ở sự kiện gốc")
        if args.apply:
            db.commit()
            print(f"Đã chuyển {moved} đăng ký, bỏ qua {skipped}, không thấy {len(missing)}.")
        else:
            print(f"CHẠY THỬ: sẽ chuyển {moved}, bỏ qua {skipped}, không thấy {len(missing)}. Thêm --apply để ghi vào DB.")
    return 0


def cmd_gen_data_key(_args) -> int:
    from app.enrich.crypto import generate_key

    print(generate_key())
    print("Đặt giá trị trên vào LEADSCAN_ENRICH_DATA_KEY trong .env và cất bản sao ở nơi an toàn (mất khoá = mất MST cá nhân + bản gốc đã mã hoá).", file=sys.stderr)
    return 0

def cmd_import_club_members(args) -> int:
    from app.models_club import CLUB_SITES
    from app.services import club_members as svc

    if args.site not in CLUB_SITES:
        print(f"--site chỉ nhận: {', '.join(CLUB_SITES)}")
        return 1
    try:
        data = Path(args.file).read_bytes()
    except OSError as e:
        print(f"Không đọc được file: {e}")
        return 1
    with new_session() as db:
        try:
            r = svc.import_xlsx(db, args.site, data, dry_run=args.dry_run)
        except svc.ImportError_ as e:
            print(e)
            return 1
    head = "XEM TRƯỚC (chưa lưu)" if args.dry_run else "Đã nhập"
    print(f"{head}: {r['total']} hội viên — thêm mới {r['created']}, cập nhật {r['updated']}, không đổi {r['unchanged']}")
    for w in r["warnings"]:
        print(f"  dòng {w['row']} ({w['name']}): {w['message']}")
    return 0


def cmd_event_members(args) -> int:
    """Chạy bù tặng tài khoản thành viên (services/event_membership.py) cho sự kiện đang bật "Tặng tài khoản thành viên":

    1. đăng ký ĐÃ THANH TOÁN chưa được tặng → tặng tài khoản + thành viên. Điểm chờ duyệt trên trang quản trị, trừ khi
       --approve-by là email quản trị có quyền "Xác nhận đã nhận tiền" (đã đối soát tiền thật) → cộng luôn;
    2. đăng ký đã tặng nhưng khách CHƯA nhận email báo tài khoản (member_mail_sent_at trống) → gửi email.
    Hai bước theo dõi riêng: email lỗi thì lần chạy sau gửi lại, mã thoát 1. Mặc định chỉ chạy thử.
    """
    from app import accounts
    from app.models_events import Event, EventRegistration
    from app.services import event_membership
    from app.services.notify import send_event_membership

    cfg = get_settings()
    with new_session() as db:
        approver_id = None
        if args.approve_by:
            a = db.scalar(select(AdminUser).where(func.lower(AdminUser.email) == args.approve_by.strip().lower()))
            if not a or not event_membership.can_approve(a):
                print(f"{args.approve_by}: không phải tài khoản quản trị có quyền \"Xác nhận đã nhận tiền\".")
                return 1
            approver_id = a.id
        stmt = select(Event).where(Event.grant_membership.is_(True))
        if args.event:
            e = db.scalar(select(Event).where(Event.slug == args.event))
            if not e:
                print(f"Không tìm thấy sự kiện: {args.event}")
                return 1
            if not e.grant_membership:
                print(f"Sự kiện {e.slug} đang tắt \"Tặng tài khoản thành viên\" — bật ở trang sửa sự kiện trước.")
                return 1
            stmt = stmt.where(Event.id == e.id)
        event_ids = [e.id for e in db.scalars(stmt)]
        base = select(EventRegistration).where(EventRegistration.event_id.in_(event_ids), EventRegistration.status == "paid")
        to_grant = list(db.scalars(base.where(EventRegistration.member_granted_at.is_(None)).order_by(EventRegistration.id)))
        to_mail = [r.id for r in db.scalars(base.where(EventRegistration.member_granted_at.is_not(None),
                                                      EventRegistration.member_mail_sent_at.is_(None)).order_by(EventRegistration.id))]
        if not to_grant and not to_mail:
            print("Không có đăng ký nào cần tặng hay gửi email.")
            return 0
        total = 0
        for r in to_grant:
            u = accounts.user_by_email(db, r.email)
            who = "tài khoản mới" if not u else ("đã là thành viên" if u.member else "đã có tài khoản")
            total += r.amount or 0
            print(f"TẶNG   {r.code}  {r.email:<35} {f'{r.amount or 0:,}'.replace(',', '.'):>12}đ  {who:<16} {r.event_title[:40]}")
        if to_grant:
            print(f"Tổng: {len(to_grant)} đăng ký, " + f"{total:,} điểm".replace(",", ".")
                  + (" — cộng luôn (đã duyệt)." if approver_id else " — chờ duyệt trên trang quản trị."))
        if to_mail and not args.no_email:
            print(f"Gửi email báo tài khoản còn thiếu: {len(to_mail)} đăng ký.")
        grant_ids = [r.id for r in to_grant]
    if not args.apply:
        print("Chạy thử — thêm --apply để làm thật.")
        return 0

    failed = granted = 0
    for rid in grant_ids:
        res = event_membership.grant_by_id(rid, approver_id=approver_id)
        if res == "granted":
            granted += 1
            to_mail.append(rid)
        elif res != "already":
            failed += 1
            print(f"  #{rid}: chưa tặng được ({res})")
    sent = 0
    if not args.no_email:
        for rid in to_mail:
            with new_session() as db:
                r = db.get(EventRegistration, rid)
                if not r.member_granted_at or r.member_mail_sent_at:
                    continue
                if send_event_membership(cfg, r):
                    r.member_mail_sent_at = utcnow()
                    db.commit()
                    sent += 1
                else:
                    failed += 1
                    print(f"  #{rid}: chưa gửi được email cho {r.email} — chạy lại lệnh để gửi lại")
    print(f"Đã tặng {granted}/{len(grant_ids)} đăng ký, gửi {sent} email, lỗi {failed}.")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.cli", description="Lệnh quản trị LeadScan")
    sub = p.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("gen-data-key", help="Tạo khoá mã hoá kho B (LEADSCAN_ENRICH_DATA_KEY) — cất giữ cẩn thận")
    k.set_defaults(fn=cmd_gen_data_key)
    a = sub.add_parser("create-admin", help="Tạo hoặc đặt lại tài khoản quản trị")
    a.add_argument("--email", required=True)
    a.add_argument("--name", default="")
    a.add_argument("--site", default=None, help="c89 / epc = quản trị viên cổng sự kiện (chỉ quản lý sự kiện của cổng đó)")
    a.set_defaults(fn=cmd_create_admin)
    sub.add_parser("diagnose", help="Kiểm tra cấu hình và kết nối").set_defaults(fn=cmd_diagnose)
    i = sub.add_parser("import-legacy", help="Nhập hồ sơ JSON từ bản PHP cũ")
    i.add_argument("dir")
    i.set_defaults(fn=cmd_import_legacy)
    t = sub.add_parser("send-test-mail", help="Gửi thử 1 email để kiểm tra cấu hình Resend/SMTP")
    t.add_argument("--to", default="", help="Người nhận (mặc định LEADSCAN_NOTIFY_EMAIL)")
    t.set_defaults(fn=cmd_send_test_mail)
    o = sub.add_parser("import-opportunities", help="Nhập cơ hội từ file JSON (mặc định lưu nháp)")
    o.add_argument("file")
    o.add_argument("--publish", action="store_true", help="Mở bán ngay thay vì lưu nháp")
    o.add_argument("--dry-run", action="store_true", help="Chỉ kiểm tra, không lưu")
    o.add_argument("--by", default="", help="Email quản trị ghi là người tạo (không bắt buộc)")
    o.set_defaults(fn=cmd_import_opportunities)
    jb = sub.add_parser("import-job", help="Đăng / cập nhật bài tuyển dụng từ file JSON (khớp theo slug)")
    jb.add_argument("file")
    jb.add_argument("--status", choices=["draft", "published", "closed"], default="", help="Ép trạng thái (mặc định theo file)")
    jb.add_argument("--dry-run", action="store_true", help="Chỉ kiểm tra, không lưu")
    jb.add_argument("--by", default="", help="Email quản trị ghi là người tạo (không bắt buộc)")
    jb.set_defaults(fn=cmd_import_job)
    ar = sub.add_parser("import-articles", help="Đăng / cập nhật bài viết từ file JSON hoặc thư mục *.json (khớp theo slug; \"section\": slug danh mục)")
    ar.add_argument("path")
    ar.add_argument("--status", choices=["draft", "published"], default="", help="Ép trạng thái (mặc định theo file, không ghi = nháp)")
    ar.add_argument("--dry-run", action="store_true", help="Chỉ kiểm tra, không lưu")
    ar.add_argument("--by", default="", help="Email quản trị ghi là người tạo (không bắt buộc)")
    ar.set_defaults(fn=cmd_import_articles)
    rs = sub.add_parser("import-resources", help="Tạo / cập nhật tài liệu thư viện tài nguyên từ file JSON hoặc thư mục *.json (khớp theo slug)")
    rs.add_argument("path", nargs="?", default="", help="File / thư mục JSON (bỏ trống nếu chỉ tạo báo cáo nhu cầu)")
    rs.add_argument("--demand-report", action="store_true", help="Thêm Báo cáo nhu cầu B2B tính từ cơ hội đã đăng")
    rs.add_argument("--days", type=int, default=90, help="Số ngày tính báo cáo nhu cầu (mặc định 90)")
    rs.add_argument("--status", choices=["draft", "published"], default="", help="Ép trạng thái (mặc định theo file, không ghi = nháp)")
    rs.add_argument("--dry-run", action="store_true", help="Chỉ kiểm tra, không lưu")
    rs.add_argument("--by", default="", help="Email quản trị ghi là người tạo (không bắt buộc)")
    rs.set_defaults(fn=cmd_import_resources)
    em = sub.add_parser("embed", help="Nhúng embedding Cohere cho mọi phiếu cơ hội (kể cả nháp) và phiếu tìm, không so khớp")
    em.add_argument("--force", action="store_true", help="Nhúng lại tất cả (mặc định chỉ phiếu chưa có vector / đã sửa)")
    em.add_argument("--status", choices=["draft", "published", "closed"], default="", help="Chỉ nhúng phiếu cơ hội ở trạng thái này")
    em.set_defaults(fn=cmd_embed)
    rm = sub.add_parser("rematch", help="Tính lại điểm phù hợp giữa phiếu tìm cơ hội và phiếu cơ hội")
    rm.add_argument("--reembed", action="store_true", help="Gọi lại Cohere nhúng toàn bộ (mặc định chỉ nhúng phiếu mới/đổi)")
    rm.set_defaults(fn=cmd_rematch)
    c = sub.add_parser("crawl-profit500", help="Quét doanh nghiệp từ bảng xếp hạng PROFIT500 vào phân hệ làm giàu MST")
    c.add_argument("--chart", type=int, default=12, help="12 = Top 500 lợi nhuận tốt nhất, 13 = Top 500 tư nhân, 17 = Top 50 xuất sắc")
    c.add_argument("--year", type=int, default=datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).year)
    c.add_argument("--limit", type=int, default=0, help="Số doanh nghiệp tối đa (0 = tất cả)")
    c.add_argument("--page-size", type=int, default=50)
    c.add_argument("--delay", type=float, default=1.0, help="Số giây nghỉ giữa các lần tải trang (lịch sự với trang nguồn)")
    c.add_argument("--update", action="store_true", help="Tải lại cả doanh nghiệp đã có bằng chứng PROFIT500 (mặc định bỏ qua)")
    c.add_argument("--purposes", required=True, help="Mục đích sử dụng được phép của lô, vd ban_hang_b2b,nghien_cuu_thi_truong")
    c.add_argument("--by", default="", help="Email quản trị ghi là người nhập (không bắt buộc)")
    c.set_defaults(fn=cmd_crawl_profit500)
    cm = sub.add_parser("import-club-members", help="Nhập / cập nhật hội viên CLB từ file Excel (khớp theo SĐT)")
    cm.add_argument("file")
    cm.add_argument("--site", default="c89", help="Cổng của CLB (mặc định c89 = CLB CEO 1989)")
    cm.add_argument("--dry-run", action="store_true", help="Chỉ xem trước, không lưu")
    cm.set_defaults(fn=cmd_import_club_members)
    mv = sub.add_parser("move-event-registrations", help="Chuyển đăng ký sự kiện (theo email) từ LeadScan sang cổng c89 / epc")
    mv.add_argument("--to-site", default="c89", help="Cổng đích: c89 (mặc định) / epc")
    mv.add_argument("--from-event", default="ceo1989-x-coolmate-tu-noi-luc-den-tang-truong", help="Đường dẫn (slug) sự kiện gốc")
    mv.add_argument("--to-event", default="", help="Đường dẫn sự kiện đích (mặc định <sự kiện gốc>-<cổng>)")
    mv.add_argument("--email", action="append", help="Email người đăng ký (lặp lại hoặc cách nhau dấu phẩy)")
    mv.add_argument("--emails-file", default="", help="File danh sách email: mỗi dòng 1 email, hoặc CSV")
    mv.add_argument("--all", action="store_true", help="Chuyển mọi đăng ký của sự kiện gốc")
    mv.add_argument("--allow-duplicate", action="store_true", help="Vẫn chuyển khi sự kiện đích đã có đăng ký cùng email")
    mv.add_argument("--apply", action="store_true", help="Ghi vào DB (mặc định chỉ chạy thử)")
    mv.set_defaults(fn=cmd_move_event_registrations)
    evm = sub.add_parser("event-members", help="Chạy bù: tặng tài khoản thành viên + điểm ví cho đăng ký sự kiện đã thanh toán")
    evm.add_argument("--event", default="", help="Đường dẫn (slug) sự kiện; trống = mọi sự kiện đang bật tặng thành viên")
    evm.add_argument("--apply", action="store_true", help="Tặng thật (mặc định chỉ chạy thử, in danh sách)")
    evm.add_argument("--no-email", action="store_true", help="Không gửi email báo tài khoản cho khách")
    evm.add_argument("--approve-by", default="", help="Email quản trị có quyền \"Xác nhận đã nhận tiền\": cộng điểm luôn thay vì chờ duyệt")
    evm.set_defaults(fn=cmd_event_members)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
