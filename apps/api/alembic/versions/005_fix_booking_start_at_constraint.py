"""Fix booking start_at constraint to allow cancelled bookings

Revision ID: 005
Revises: 004
Create Date: 2025-09-19 13:58:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '005'
down_revision = '004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop the old unique constraint that applied to all bookings
    op.execute("ALTER TABLE bookings DROP CONSTRAINT IF EXISTS bookings_start_at_key")
    
    # Create a partial unique index that only applies to reserved and done bookings
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS ux_bookings_start_at_active         ON bookings (start_at)         WHERE status IN ('reserved', 'done')
    """)


def downgrade() -> None:
    # Drop the partial unique index
    op.execute("DROP INDEX IF EXISTS ux_bookings_start_at_active")
    
    # Recreate the old unique constraint (this might fail if there are cancelled bookings)
    op.execute("ALTER TABLE bookings ADD CONSTRAINT bookings_start_at_key UNIQUE (start_at)")
