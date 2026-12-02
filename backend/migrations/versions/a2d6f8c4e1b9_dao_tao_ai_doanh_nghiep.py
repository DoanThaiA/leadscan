"""Đào tạo AI doanh nghiệp: danh mục bài viết "Đào tạo", articles.org_name / event_date, bảng training_requests

Revision ID: a2d6f8c4e1b9
Revises: f4c8b2e6a9d3
Create Date: 2026-12-02 10:00:00.000000

"""
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a2d6f8c4e1b9'
down_revision: Union[str, Sequence[str], None] = 'f4c8b2e6a9d3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

roles = sa.table("admin_roles", sa.column("id", sa.Integer), sa.column("name", sa.String), sa.column("permissions", sa.JSON))
STAFF_ROLE = "Nhân viên"  # vai trò tạo sẵn ở c4f8a2d6e1b9 — được xem & xử lý đăng ký đào tạo như nhân viên trước đây
STAFF_TRAINING = {"training.view", "training.edit"}

SECTION_DESC = "Các chương trình đào tạo AI thực chiến LeadScan đã và sắp triển khai cho doanh nghiệp, ngân hàng và cộng đồng doanh nhân."


def upgrade() -> None:
    with op.batch_alter_table('articles') as b:
        b.add_column(sa.Column('org_name', sa.String(length=200), nullable=False, server_default=''))
        b.add_column(sa.Column('event_date', sa.Date(), nullable=True))

    conn = op.get_bind()
    if not conn.execute(sa.text("SELECT 1 FROM article_sections WHERE slug = 'dao-tao'")).first():
        now = datetime.utcnow()
        conn.execute(
            sa.text(
                "INSERT INTO article_sections (slug, name, description, sort_order, is_active, created_at, updated_at) "
                "VALUES ('dao-tao', 'Đào tạo', :d, 4, :a, :n, :n)"
            ),
            {"d": SECTION_DESC, "a": True, "n": now},
        )

    op.create_table(
        'training_requests',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('status', sa.String(length=16), nullable=False, server_default='new'),
        sa.Column('company_name', sa.String(length=200), nullable=False),
        sa.Column('contact_name', sa.String(length=100), nullable=False),
        sa.Column('phone', sa.String(length=20), nullable=False, server_default=''),
        sa.Column('email', sa.String(length=150), nullable=False, server_default=''),
        sa.Column('departments', sa.JSON(), nullable=False),
        sa.Column('problem', sa.Text(), nullable=False, server_default=''),
        sa.Column('needs_consultation', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('plan_id', sa.String(length=40), nullable=False, server_default=''),
        sa.Column('plan_name', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('source', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('utm_source', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('utm_medium', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('utm_campaign', sa.String(length=150), nullable=False, server_default=''),
        sa.Column('consent_at', sa.DateTime(), nullable=True),
        sa.Column('note', sa.Text(), nullable=False, server_default=''),
        sa.Column('ip', sa.String(length=64), nullable=False, server_default=''),
        sa.Column('user_agent', sa.String(length=300), nullable=False, server_default=''),
        sa.Column('email_sent_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_training_requests_status', 'training_requests', ['status'])
    op.create_index('ix_training_requests_created_at', 'training_requests', ['created_at'])

    for rid, perms in conn.execute(sa.select(roles.c.id, roles.c.permissions).where(roles.c.name == STAFF_ROLE)).all():
        conn.execute(roles.update().where(roles.c.id == rid).values(permissions=sorted(set(perms or []) | STAFF_TRAINING)))


def downgrade() -> None:
    conn = op.get_bind()
    for rid, perms in conn.execute(sa.select(roles.c.id, roles.c.permissions)).all():
        if any(str(p).startswith("training.") for p in perms or []):
            conn.execute(roles.update().where(roles.c.id == rid).values(permissions=[p for p in perms if not str(p).startswith("training.")]))
    op.drop_index('ix_training_requests_created_at', table_name='training_requests')
    op.drop_index('ix_training_requests_status', table_name='training_requests')
    op.drop_table('training_requests')
    with op.batch_alter_table('articles') as b:
        b.drop_column('event_date')
        b.drop_column('org_name')
    # Danh mục "Đào tạo" giữ lại nếu đã có bài (FK RESTRICT); không có bài thì xoá
    op.execute("DELETE FROM article_sections WHERE slug = 'dao-tao' AND id NOT IN (SELECT section_id FROM articles WHERE section_id IS NOT NULL)")
