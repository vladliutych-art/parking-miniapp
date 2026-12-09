"""Add users

Revision ID: 0f6b352bf929
Revises: 15cd0416c419
Create Date: 2026-12-09 14:26:15.580159

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0f6b352bf929'
down_revision: Union[str, Sequence[str], None] = '15cd0416c419'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=True),
    sa.Column('password_hash', sa.String(length=255), nullable=True),
    sa.Column('telegram_id', sa.BigInteger(), nullable=True),
    sa.Column('is_admin', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('email'),
    sa.UniqueConstraint('telegram_id')
    )

    # Раньше в parkings.user_id лежал Telegram ID. Заводим по пользователю
    # на каждый такой ID и меняем ссылку на id из таблицы users.
    op.execute("""
        INSERT INTO users (name, telegram_id, is_admin, created_at)
        SELECT DISTINCT 'Telegram ' || user_id, user_id, 0, CURRENT_TIMESTAMP
        FROM parkings
        WHERE user_id IS NOT NULL
    """)
    op.execute("""
        UPDATE parkings
        SET user_id = (SELECT id FROM users WHERE users.telegram_id = parkings.user_id)
        WHERE user_id IS NOT NULL
    """)

    with op.batch_alter_table('parkings', schema=None) as batch_op:
        batch_op.alter_column('user_id', existing_type=sa.BigInteger(), type_=sa.Integer())
        batch_op.create_foreign_key('fk_parkings_user_id_users', 'users', ['user_id'], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('parkings', schema=None) as batch_op:
        batch_op.drop_constraint('fk_parkings_user_id_users', type_='foreignkey')
        batch_op.alter_column('user_id', existing_type=sa.Integer(), type_=sa.BigInteger())

    op.execute("""
        UPDATE parkings
        SET user_id = (SELECT telegram_id FROM users WHERE users.id = parkings.user_id)
        WHERE user_id IS NOT NULL
    """)
    op.drop_table('users')