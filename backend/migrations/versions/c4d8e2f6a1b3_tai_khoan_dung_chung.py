"""Tài khoản đăng nhập dùng chung: users, user_identities, user_sessions, user_codes; member_users/partner_users.user_id

Chuyển dữ liệu (không đăng xuất ai, không mất link đặt mật khẩu đang chờ):
- Mỗi email trong member_users ∪ partner_users ∪ google_accounts → 1 dòng users.
  Mật khẩu: hash của hồ sơ thành viên (nếu là scrypt), không có thì của đối tác. 2 hồ sơ cùng email nhưng khác mật khẩu
  → giữ hash đối tác ở legacy_password_hash (đăng nhập bằng mật khẩu nào cũng được, lần đặt mật khẩu sau sẽ gộp).
  Hash "google$…" (tạo bằng Google, chưa đặt mật khẩu) → NULL.
  Email đã xác thực: theo đối tác (email_verified_at) hoặc tài khoản Google cùng email.
- google_accounts → user_identities (provider "google"); google_pending_sessions, member_sessions, partner_sessions còn
  hạn → user_sessions (giữ nguyên token_hash: cookie cũ vẫn dùng được, xem app/accounts.py LEGACY_COOKIES).
- password_resets / partner_password_resets chưa dùng & còn hạn → user_codes (purpose reset_password, cùng token_hash).
- Xoá google_accounts, google_pending_sessions (thay bằng user_identities / user_sessions).
Bảng phiên & mật khẩu cũ (member_sessions, partner_sessions, password_resets, partner_password_resets, partner_otps,
cột password_hash ở hồ sơ) giữ nguyên để có thể quay lại bản trước; xoá ở bản sau.

Revision ID: c4d8e2f6a1b3
Revises: b7e3c9a1d5f2
Create Date: 2026-12-02 18:00:00.000000

"""
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c4d8e2f6a1b3'
down_revision: Union[str, Sequence[str], None] = 'b7e3c9a1d5f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _usable(h: str | None) -> bool:
    return bool(h) and h.startswith("scrypt$")


def _norm(email: str | None) -> str:
    return (email or "").strip().lower()


def _move_data(conn) -> None:
    now = datetime.utcnow()
    insp = sa.inspect(conn)
    has_google = insp.has_table("google_accounts")

    members = conn.execute(sa.text("SELECT id, email, full_name, password_hash, created_at, last_login_at FROM member_users")).mappings().all()
    partners = conn.execute(sa.text(
        "SELECT id, email, full_name, password_hash, email_verified_at, created_at, last_login_at FROM partner_users")).mappings().all()
    googles = conn.execute(sa.text(
        "SELECT id, sub, email, full_name, picture, member_user_id, partner_user_id, created_at, last_login_at FROM google_accounts"
    )).mappings().all() if has_google else []

    acc: dict[str, dict] = {}

    def slot(email: str) -> dict:
        return acc.setdefault(email, {"name": "", "pw": None, "legacy": None, "verified": None, "picture": "", "created": None,
                                      "last": None, "member": None, "partner": None})

    def earliest(a, b):
        return min(x for x in (a, b) if x) if (a or b) else None

    def latest(a, b):
        return max(x for x in (a, b) if x) if (a or b) else None

    for m in members:
        a = slot(_norm(m["email"]))
        a["member"] = m["id"]
        a["name"] = a["name"] or m["full_name"] or ""
        if _usable(m["password_hash"]):
            a["pw"] = m["password_hash"]
        a["created"], a["last"] = earliest(a["created"], m["created_at"]), latest(a["last"], m["last_login_at"])
    for p in partners:
        a = slot(_norm(p["email"]))
        a["partner"] = p["id"]
        a["name"] = a["name"] or p["full_name"] or ""
        if _usable(p["password_hash"]):
            if not a["pw"]:
                a["pw"] = p["password_hash"]
            elif p["password_hash"] != a["pw"]:
                a["legacy"] = p["password_hash"]
        a["verified"] = p["email_verified_at"] or a["verified"]
        a["created"], a["last"] = earliest(a["created"], p["created_at"]), latest(a["last"], p["last_login_at"])

    member_email = {m["id"]: _norm(m["email"]) for m in members}
    partner_email = {p["id"]: _norm(p["email"]) for p in partners}
    google_email: dict[int, str] = {}
    for g in googles:
        # tài khoản Google đã liên kết → về đúng tài khoản của hồ sơ đó; chưa liên kết (chờ hoàn tất) → tài khoản riêng
        email = member_email.get(g["member_user_id"]) or partner_email.get(g["partner_user_id"]) or _norm(g["email"])
        google_email[g["id"]] = email
        a = slot(email)
        a["name"] = a["name"] or g["full_name"] or ""
        a["picture"] = a["picture"] or g["picture"] or ""
        if _norm(g["email"]) == email:
            a["verified"] = a["verified"] or g["created_at"] or now  # Google đã xác thực email này
        a["created"], a["last"] = earliest(a["created"], g["created_at"]), latest(a["last"], g["last_login_at"])

    users = sa.table("users", *[sa.column(c) for c in (
        "email", "full_name", "password_hash", "legacy_password_hash", "email_verified_at", "picture", "status", "created_at", "last_login_at")])
    for email, a in acc.items():
        if not email:
            continue
        conn.execute(users.insert().values(
            email=email, full_name=(a["name"] or email.split("@")[0])[:100], password_hash=a["pw"], legacy_password_hash=a["legacy"],
            email_verified_at=a["verified"], picture=a["picture"][:500], status="active", created_at=a["created"] or now,
            last_login_at=a["last"]))
    uid = {r[1]: r[0] for r in conn.execute(sa.text("SELECT id, email FROM users"))}

    for email, a in acc.items():
        if a["member"]:
            conn.execute(sa.text("UPDATE member_users SET user_id = :u WHERE id = :i"), {"u": uid[email], "i": a["member"]})
        if a["partner"]:
            conn.execute(sa.text("UPDATE partner_users SET user_id = :u WHERE id = :i"), {"u": uid[email], "i": a["partner"]})
            if a["verified"]:  # kích hoạt đối tác = email đã xác thực (vd đã vào bằng Google cùng email)
                conn.execute(sa.text("UPDATE partner_users SET email_verified_at = :v WHERE id = :i AND email_verified_at IS NULL"),
                             {"v": a["verified"], "i": a["partner"]})

    idents = sa.table("user_identities", *[sa.column(c) for c in ("user_id", "provider", "subject", "email", "created_at", "last_login_at")])
    for g in googles:
        conn.execute(idents.insert().values(user_id=uid[google_email[g["id"]]], provider="google", subject=g["sub"], email=_norm(g["email"]),
                                            created_at=g["created_at"] or now, last_login_at=g["last_login_at"]))

    sessions = sa.table("user_sessions", *[sa.column(c) for c in ("token_hash", "user_id", "created_at", "expires_at", "ip", "user_agent")])
    rows = conn.execute(sa.text("SELECT token_hash, user_id, created_at, expires_at, ip FROM member_sessions WHERE expires_at > :n"), {"n": now}).mappings().all()
    for r in rows:
        if r["user_id"] in member_email:
            conn.execute(sessions.insert().values(token_hash=r["token_hash"], user_id=uid[member_email[r["user_id"]]], created_at=r["created_at"],
                                                  expires_at=r["expires_at"], ip=r["ip"] or "", user_agent=""))
    rows = conn.execute(sa.text(
        "SELECT token_hash, partner_id, created_at, expires_at, ip, user_agent FROM partner_sessions WHERE expires_at > :n"), {"n": now}).mappings().all()
    for r in rows:
        if r["partner_id"] in partner_email:
            conn.execute(sessions.insert().values(token_hash=r["token_hash"], user_id=uid[partner_email[r["partner_id"]]], created_at=r["created_at"],
                                                  expires_at=r["expires_at"], ip=r["ip"] or "", user_agent=r["user_agent"] or ""))
    if has_google:
        rows = conn.execute(sa.text(
            "SELECT token_hash, google_account_id, created_at, expires_at, ip FROM google_pending_sessions WHERE expires_at > :n"), {"n": now}).mappings().all()
        for r in rows:
            if r["google_account_id"] in google_email:
                conn.execute(sessions.insert().values(token_hash=r["token_hash"], user_id=uid[google_email[r["google_account_id"]]],
                                                      created_at=r["created_at"], expires_at=r["expires_at"], ip=r["ip"] or "", user_agent=""))

    codes = sa.table("user_codes", *[sa.column(c) for c in ("user_id", "purpose", "code_hash", "email", "attempts", "provider", "created_at", "expires_at")])
    for table, col, emails in (("password_resets", "user_id", member_email), ("partner_password_resets", "partner_id", partner_email)):
        rows = conn.execute(sa.text(f"SELECT token_hash, {col} AS owner, expires_at FROM {table} WHERE used_at IS NULL AND expires_at > :n"), {"n": now}).mappings().all()
        for r in rows:
            if r["owner"] in emails:
                email = emails[r["owner"]]
                conn.execute(codes.insert().values(user_id=uid[email], purpose="reset_password", code_hash=r["token_hash"], email=email,
                                                   attempts=0, provider="email", created_at=now, expires_at=r["expires_at"]))


def upgrade() -> None:
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=150), nullable=False),
        sa.Column('full_name', sa.String(length=100), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=True),
        sa.Column('legacy_password_hash', sa.String(length=255), nullable=True),
        sa.Column('email_verified_at', sa.DateTime(), nullable=True),
        sa.Column('picture', sa.String(length=500), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('last_login_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email'),
    )
    op.create_index(op.f('ix_users_status'), 'users', ['status'], unique=False)
    op.create_table(
        'user_identities',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('provider', sa.String(length=20), nullable=False),
        sa.Column('subject', sa.String(length=64), nullable=False),
        sa.Column('email', sa.String(length=150), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('last_login_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('provider', 'subject'),
    )
    op.create_index(op.f('ix_user_identities_user_id'), 'user_identities', ['user_id'], unique=False)
    op.create_table(
        'user_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('ip', sa.String(length=64), nullable=False),
        sa.Column('user_agent', sa.String(length=300), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token_hash'),
    )
    op.create_index(op.f('ix_user_sessions_user_id'), 'user_sessions', ['user_id'], unique=False)
    op.create_index(op.f('ix_user_sessions_expires_at'), 'user_sessions', ['expires_at'], unique=False)
    op.create_table(
        'user_codes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('purpose', sa.String(length=20), nullable=False),
        sa.Column('code_hash', sa.String(length=64), nullable=False),
        sa.Column('email', sa.String(length=150), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('provider', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('used_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_user_codes_user_id'), 'user_codes', ['user_id'], unique=False)
    op.create_index(op.f('ix_user_codes_purpose'), 'user_codes', ['purpose'], unique=False)
    op.create_index(op.f('ix_user_codes_code_hash'), 'user_codes', ['code_hash'], unique=False)
    op.create_index(op.f('ix_user_codes_created_at'), 'user_codes', ['created_at'], unique=False)

    for t in ('member_users', 'partner_users'):
        with op.batch_alter_table(t) as b:
            b.add_column(sa.Column('user_id', sa.Integer(), nullable=True))
            b.create_foreign_key(f'fk_{t}_user_id', 'users', ['user_id'], ['id'], ondelete='SET NULL')
            b.create_unique_constraint(f'uq_{t}_user_id', ['user_id'])
            b.alter_column('password_hash', existing_type=sa.String(length=255), server_default='')

    _move_data(op.get_bind())

    insp = sa.inspect(op.get_bind())
    if insp.has_table('google_pending_sessions'):
        op.drop_table('google_pending_sessions')
    if insp.has_table('google_accounts'):
        op.drop_table('google_accounts')


def downgrade() -> None:
    # Dữ liệu mới (tài khoản Google, phiên mới) không chuyển ngược — người dùng đăng nhập lại.
    op.create_table(
        'google_accounts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('sub', sa.String(length=64), nullable=False),
        sa.Column('email', sa.String(length=150), nullable=False),
        sa.Column('full_name', sa.String(length=100), nullable=False),
        sa.Column('picture', sa.String(length=500), nullable=False),
        sa.Column('member_user_id', sa.Integer(), nullable=True),
        sa.Column('partner_user_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('last_login_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['member_user_id'], ['member_users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['partner_user_id'], ['partner_users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('sub'),
        sa.UniqueConstraint('member_user_id'),
        sa.UniqueConstraint('partner_user_id'),
    )
    op.create_index(op.f('ix_google_accounts_email'), 'google_accounts', ['email'], unique=False)
    op.create_table(
        'google_pending_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('google_account_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('ip', sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(['google_account_id'], ['google_accounts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token_hash'),
    )
    op.create_index(op.f('ix_google_pending_sessions_google_account_id'), 'google_pending_sessions', ['google_account_id'], unique=False)
    op.create_index(op.f('ix_google_pending_sessions_expires_at'), 'google_pending_sessions', ['expires_at'], unique=False)
    # Mật khẩu đặt sau khi lên bản mới chỉ có ở users → chép về hồ sơ để bản cũ đăng nhập được
    conn = op.get_bind()
    for t in ('member_users', 'partner_users'):
        conn.execute(sa.text(
            f"UPDATE {t} SET password_hash = (SELECT u.password_hash FROM users u WHERE u.id = {t}.user_id) "
            f"WHERE user_id IS NOT NULL AND (SELECT u.password_hash FROM users u WHERE u.id = {t}.user_id) IS NOT NULL"))
        with op.batch_alter_table(t) as b:
            b.drop_constraint(f'uq_{t}_user_id', type_='unique')
            b.drop_constraint(f'fk_{t}_user_id', type_='foreignkey')
            b.drop_column('user_id')
    for idx, t in (('ix_user_codes_created_at', 'user_codes'), ('ix_user_codes_code_hash', 'user_codes'), ('ix_user_codes_purpose', 'user_codes'),
                   ('ix_user_codes_user_id', 'user_codes'), ('ix_user_sessions_expires_at', 'user_sessions'),
                   ('ix_user_sessions_user_id', 'user_sessions'), ('ix_user_identities_user_id', 'user_identities'), ('ix_users_status', 'users')):
        op.drop_index(op.f(idx), table_name=t)
    for t in ('user_codes', 'user_sessions', 'user_identities', 'users'):
        op.drop_table(t)
