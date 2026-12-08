"""trang noi dung sua tren quan tri: site_pages + site_page_revisions (trang Mo hinh /gioi-thieu/mo-hinh)

Revision ID: b3f7d1a9c5e2
Revises: a4d8e2c6f1b9
Create Date: 2026-12-08 16:00:00.000000

Chưa có dòng trong site_pages = trang hiện nội dung mặc định (app/content/mo_hinh.json), nên không cần nạp dữ liệu.
Quyền mới pages.view / pages.edit: quản trị viên có sẵn; nhân viên cần được tick ở Vai trò & quyền.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'b3f7d1a9c5e2'
down_revision: Union[str, Sequence[str], None] = 'a4d8e2c6f1b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'site_pages',
        sa.Column('key', sa.String(length=40), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['updated_by_id'], ['admin_users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('key'),
    )
    op.create_table(
        'site_page_revisions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('page_key', sa.String(length=40), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('note', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['admin_users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_site_page_revisions_page_key', 'site_page_revisions', ['page_key'])
    op.create_index('ix_site_page_revisions_created_at', 'site_page_revisions', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_site_page_revisions_created_at', table_name='site_page_revisions')
    op.drop_index('ix_site_page_revisions_page_key', table_name='site_page_revisions')
    op.drop_table('site_page_revisions')
    op.drop_table('site_pages')
