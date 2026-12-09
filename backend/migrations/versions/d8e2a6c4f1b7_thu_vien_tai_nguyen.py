"""thu vien tai nguyen tri thuc /tai-nguyen: tai lieu, the, dien gia, tep tai ve, lich su ban, mo khoa bang diem

Revision ID: d8e2a6c4f1b7
Revises: b3f7d1a9c5e2
Create Date: 2026-12-09 10:00:00.000000

Bảng mới, không đụng dữ liệu cũ. Quyền mới resources.*: quản trị viên có sẵn; nhân viên cần được tick ở Vai trò & quyền.
Bút toán ví khi mở khoá dùng kind "resource" (hoàn điểm dùng "refund" có sẵn) — wallet_transactions không đổi cấu trúc.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd8e2a6c4f1b7'
down_revision: Union[str, Sequence[str], None] = 'b3f7d1a9c5e2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'resource_tags',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('slug', sa.String(length=80), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('description', sa.String(length=400), nullable=False, server_default=''),
        sa.Column('is_topic', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('kind', 'slug', name='uq_resource_tag_kind_slug'),
    )
    op.create_index('ix_resource_tags_kind', 'resource_tags', ['kind'])

    op.create_table(
        'resource_people',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('slug', sa.String(length=120), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('title', sa.String(length=160), nullable=False, server_default=''),
        sa.Column('company_name', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('photo', sa.String(length=500), nullable=False, server_default=''),
        sa.Column('bio', sa.Text(), nullable=False, server_default=''),
        sa.Column('linkedin', sa.String(length=300), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('slug'),
    )

    op.create_table(
        'resources',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('slug', sa.String(length=160), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False, server_default='draft'),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('seo_title', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('subtitle', sa.String(length=300), nullable=False, server_default=''),
        sa.Column('summary', sa.Text(), nullable=False, server_default=''),
        sa.Column('content', sa.JSON(), nullable=False),
        sa.Column('cover_image', sa.String(length=500), nullable=False, server_default=''),
        sa.Column('youtube_id', sa.String(length=16), nullable=False, server_default=''),
        sa.Column('duration_sec', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('slide_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('article_id', sa.Integer(), nullable=True),
        sa.Column('company_name', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('company_mst', sa.String(length=20), nullable=False, server_default=''),
        sa.Column('company_logo', sa.String(length=500), nullable=False, server_default=''),
        sa.Column('revenue_band', sa.String(length=20), nullable=False, server_default=''),
        sa.Column('access', sa.String(length=10), nullable=False, server_default='free'),
        sa.Column('price_points', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('preview_lessons', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('is_featured', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('search_text', sa.Text(), nullable=False, server_default=''),
        sa.Column('published_at', sa.DateTime(), nullable=True),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['article_id'], ['articles.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by_id'], ['admin_users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('slug'),
        sa.UniqueConstraint('article_id'),
    )
    for col in ('kind', 'status', 'revenue_band', 'access', 'published_at'):
        op.create_index(f'ix_resources_{col}', 'resources', [col])

    op.create_table(
        'resource_tag_links',
        sa.Column('resource_id', sa.Integer(), nullable=False),
        sa.Column('tag_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['resource_id'], ['resources.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tag_id'], ['resource_tags.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('resource_id', 'tag_id'),
    )
    op.create_index('ix_resource_tag_links_tag_id', 'resource_tag_links', ['tag_id'])

    op.create_table(
        'resource_person_links',
        sa.Column('resource_id', sa.Integer(), nullable=False),
        sa.Column('person_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(length=16), nullable=False, server_default='speaker'),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.ForeignKeyConstraint(['resource_id'], ['resources.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['person_id'], ['resource_people.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('resource_id', 'person_id'),
    )
    op.create_index('ix_resource_person_links_person_id', 'resource_person_links', ['person_id'])

    op.create_table(
        'resource_assets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('resource_id', sa.Integer(), nullable=False),
        sa.Column('key', sa.String(length=400), nullable=False),
        sa.Column('filename', sa.String(length=160), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('content_type', sa.String(length=120), nullable=False),
        sa.Column('size', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('status', sa.String(length=12), nullable=False, server_default='uploading'),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['resource_id'], ['resources.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by_id'], ['admin_users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('key'),
    )
    op.create_index('ix_resource_assets_resource_id', 'resource_assets', ['resource_id'])

    op.create_table(
        'resource_revisions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('resource_id', sa.Integer(), nullable=False),
        sa.Column('content', sa.JSON(), nullable=False),
        sa.Column('note', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['resource_id'], ['resources.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['actor_id'], ['admin_users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_resource_revisions_resource_id', 'resource_revisions', ['resource_id'])
    op.create_index('ix_resource_revisions_created_at', 'resource_revisions', ['created_at'])

    op.create_table(
        'resource_unlocks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('resource_id', sa.Integer(), nullable=False),
        sa.Column('company_id', sa.Integer(), nullable=False),
        sa.Column('member_id', sa.Integer(), nullable=True),
        sa.Column('points', sa.BigInteger(), nullable=False),
        sa.Column('wallet_tx_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('refunded_at', sa.DateTime(), nullable=True),
        sa.Column('refund_note', sa.String(length=300), nullable=False, server_default=''),
        sa.Column('refund_tx_id', sa.Integer(), nullable=True),
        sa.Column('refunded_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['resource_id'], ['resources.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['company_id'], ['companies.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['member_id'], ['member_users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['wallet_tx_id'], ['wallet_transactions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['refund_tx_id'], ['wallet_transactions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['refunded_by_id'], ['admin_users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('resource_id', 'company_id', name='uq_resource_unlock'),
    )
    for col in ('resource_id', 'company_id', 'created_at'):
        op.create_index(f'ix_resource_unlocks_{col}', 'resource_unlocks', [col])

    op.create_table(
        'resource_downloads',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('resource_id', sa.Integer(), nullable=False),
        sa.Column('asset_id', sa.Integer(), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('ip', sa.String(length=64), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['resource_id'], ['resources.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['asset_id'], ['resource_assets.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_resource_downloads_resource_id', 'resource_downloads', ['resource_id'])
    op.create_index('ix_resource_downloads_asset_id', 'resource_downloads', ['asset_id'])
    op.create_index('ix_resource_downloads_user_time', 'resource_downloads', ['user_id', 'created_at'])


def downgrade() -> None:
    for table in ('resource_downloads', 'resource_unlocks', 'resource_revisions', 'resource_assets', 'resource_person_links',
                  'resource_tag_links', 'resources', 'resource_people', 'resource_tags'):
        op.drop_table(table)
