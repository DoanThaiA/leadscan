"""Migration c4d8e2f6a1b3: gộp hồ sơ thành viên / đối tác / Google thành bảng users mà không đăng xuất ai.

Chạy chuỗi migration thật trên 1 file SQLite riêng: lên tới b7e3c9a1d5f2 (trước khi gộp), chèn dữ liệu kiểu cũ,
lên head rồi kiểm tra.
"""

from datetime import datetime, timedelta

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app import db as dbmod
from app.config import BACKEND_DIR, get_settings
from app.security import hash_password, sha256


@pytest.fixture
def mig_db(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'mig.db').as_posix()}"
    monkeypatch.setenv("LEADSCAN_DATABASE_URL", url)
    get_settings.cache_clear()
    dbmod.get_engine.cache_clear()
    dbmod._session_factory.cache_clear()
    # Config không kèm file alembic.ini → env.py bỏ qua logging.fileConfig (nó tắt logger của app, làm hỏng test khác chạy sau)
    cfg = Config()
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    yield cfg, sa.create_engine(url)
    dbmod.get_engine().dispose()
    get_settings.cache_clear()
    dbmod.get_engine.cache_clear()
    dbmod._session_factory.cache_clear()


def test_merge_accounts(mig_db):
    cfg, eng = mig_db
    command.upgrade(cfg, "b7e3c9a1d5f2")
    now, later = datetime.utcnow(), datetime.utcnow() + timedelta(days=3)
    pw_a, pw_b = hash_password("mat-khau-a"), hash_password("mat-khau-b")
    with eng.begin() as c:
        x = c.execute
        x(sa.text("INSERT INTO companies (id, code, status, name, tax_code, tax_key, industry, company_size, province, address, website, "
                  "source, ip, user_agent, points_balance, created_at, updated_at) VALUES "
                  "(1, 'LS-1', 'new', 'Cty A', '0101', '0101', '', '', '', '', '', 'landing', '', '', 0, :n, :n), "
                  "(2, 'LS-2', 'new', 'Cty B', '0102', '0102', '', '', '', '', '', 'landing', '', '', 0, :n, :n)"), {"n": now})
        # 1) chỉ thành viên  2) thành viên + đối tác cùng mật khẩu  3) chỉ đối tác  4) thành viên + đối tác KHÁC mật khẩu
        x(sa.text("INSERT INTO member_users (id, company_id, email, full_name, password_hash, is_active, created_at) VALUES "
                  "(1, 1, 'chi-tv@x.vn', 'TV', :a, 1, :n), (2, 2, 'ca-hai@x.vn', 'Hai', :a, 1, :n), (3, 1, 'lech@x.vn', 'Lech', :a, 1, :n), "
                  "(4, 2, 'gg@x.vn', 'GG', 'google$abc', 1, :n)"), {"a": pw_a, "n": now})
        cols = "(id, code, email, password_hash, full_name, phone, email_verified_at, kind, org_name, org_tax_code, industries, regions, " \
               "tier, status, terms_version, note, signup_ip, signup_ua, created_at)"
        x(sa.text(f"INSERT INTO partner_users {cols} VALUES "
                  "(1, 'DT-1', 'ca-hai@x.vn', :a, 'Hai', '0901', :n, 'personal', '', '', '[]', '[]', 'new', 'active', '', '', '', '', :n), "
                  "(2, 'DT-2', 'chi-dt@x.vn', :a, 'DT', '0902', NULL, 'personal', '', '', '[]', '[]', 'new', 'active', '', '', '', '', :n), "
                  "(3, 'DT-3', 'lech@x.vn', :b, 'Lech', '0903', NULL, 'personal', '', '', '[]', '[]', 'new', 'active', '', '', '', '', :n)"),
          {"a": pw_a, "b": pw_b, "n": now})
        # Google: gg@x.vn đã liên kết thành viên 4; cho@gmail.com đang chờ hoàn tất hồ sơ (có phiên)
        x(sa.text("INSERT INTO google_accounts (id, sub, email, full_name, picture, member_user_id, partner_user_id, created_at) VALUES "
                  "(1, 'sub-gg', 'gg@x.vn', 'GG', 'https://p/1', 4, NULL, :n), (2, 'sub-cho', 'cho@gmail.com', 'Cho', '', NULL, NULL, :n)"), {"n": now})
        x(sa.text("INSERT INTO google_pending_sessions (token_hash, google_account_id, created_at, expires_at, ip) VALUES (:h, 2, :n, :l, '')"),
          {"h": sha256("tok-pending"), "n": now, "l": later})
        x(sa.text("INSERT INTO member_sessions (token_hash, user_id, created_at, expires_at, ip) VALUES "
                  "(:h1, 2, :n, :l, ''), (:h2, 1, :n, :old, '')"), {"h1": sha256("tok-member"), "h2": sha256("tok-expired"), "n": now, "l": later, "old": now - timedelta(days=1)})
        x(sa.text("INSERT INTO partner_sessions (token_hash, partner_id, created_at, expires_at, ip, user_agent) VALUES (:h, 2, :n, :l, '', 'UA')"),
          {"h": sha256("tok-partner"), "n": now, "l": later})
        x(sa.text("INSERT INTO password_resets (token_hash, user_id, expires_at) VALUES (:h, 1, :l)"), {"h": sha256("reset-tv"), "l": later})
        x(sa.text("INSERT INTO partner_password_resets (token_hash, partner_id, expires_at, used_at) VALUES (:h, 2, :l, :n)"),
          {"h": sha256("reset-used"), "l": later, "n": now})

    command.upgrade(cfg, "head")

    with eng.connect() as c:
        q = lambda s, **k: c.execute(sa.text(s), k).mappings().all()  # noqa: E731
        users = {r["email"]: r for r in q("SELECT * FROM users")}
        assert set(users) == {"chi-tv@x.vn", "ca-hai@x.vn", "lech@x.vn", "gg@x.vn", "chi-dt@x.vn", "cho@gmail.com"}
        assert users["chi-tv@x.vn"]["password_hash"] == pw_a and users["chi-tv@x.vn"]["email_verified_at"] is None
        assert users["ca-hai@x.vn"]["password_hash"] == pw_a and users["ca-hai@x.vn"]["legacy_password_hash"] is None
        assert users["ca-hai@x.vn"]["email_verified_at"] is not None  # đối tác đã xác thực
        assert users["lech@x.vn"]["password_hash"] == pw_a and users["lech@x.vn"]["legacy_password_hash"] == pw_b
        assert users["gg@x.vn"]["password_hash"] is None and users["gg@x.vn"]["email_verified_at"] is not None
        assert users["gg@x.vn"]["picture"] == "https://p/1"
        assert users["cho@gmail.com"]["password_hash"] is None and users["cho@gmail.com"]["email_verified_at"] is not None

        uid = {e: r["id"] for e, r in users.items()}
        m = {r["id"]: r["user_id"] for r in q("SELECT id, user_id FROM member_users")}
        p = {r["id"]: r["user_id"] for r in q("SELECT id, user_id FROM partner_users")}
        assert m == {1: uid["chi-tv@x.vn"], 2: uid["ca-hai@x.vn"], 3: uid["lech@x.vn"], 4: uid["gg@x.vn"]}
        assert p == {1: uid["ca-hai@x.vn"], 2: uid["chi-dt@x.vn"], 3: uid["lech@x.vn"]}

        idents = {r["subject"]: r["user_id"] for r in q("SELECT subject, user_id FROM user_identities WHERE provider = 'google'")}
        assert idents == {"sub-gg": uid["gg@x.vn"], "sub-cho": uid["cho@gmail.com"]}

        sess = {r["token_hash"]: r["user_id"] for r in q("SELECT token_hash, user_id FROM user_sessions")}
        assert sess == {sha256("tok-member"): uid["ca-hai@x.vn"], sha256("tok-partner"): uid["chi-dt@x.vn"],
                        sha256("tok-pending"): uid["cho@gmail.com"]}  # phiên hết hạn bỏ qua

        codes = q("SELECT user_id, purpose, code_hash FROM user_codes")
        assert [(r["user_id"], r["purpose"], r["code_hash"]) for r in codes] == [(uid["chi-tv@x.vn"], "reset_password", sha256("reset-tv"))]

        tables = sa.inspect(c).get_table_names()
        assert "google_accounts" not in tables and "google_pending_sessions" not in tables

    # quay lại bản trước được (dữ liệu cũ còn nguyên)
    command.downgrade(cfg, "b7e3c9a1d5f2")
    with eng.connect() as c:
        assert c.execute(sa.text("SELECT password_hash FROM member_users WHERE id = 1")).scalar() == pw_a
        assert "users" not in sa.inspect(c).get_table_names()
