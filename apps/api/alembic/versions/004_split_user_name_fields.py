"""Split user name into first_name and last_name

Revision ID: 004
Revises: 003
Create Date: 2025-01-14 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '004'
down_revision: Union[str, None] = '003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add new columns
    op.add_column('users', sa.Column('first_name', sa.String(), nullable=True))
    op.add_column('users', sa.Column('last_name', sa.String(), nullable=True))
    
    # Migrate existing data: split name into first_name and last_name
    connection = op.get_bind()
    
    # Get all users
    result = connection.execute(sa.text("SELECT id, name FROM users"))
    
    for user_id, full_name in result:
        if full_name:
            # Split name by space, first part is first_name, rest is last_name
            name_parts = full_name.strip().split(' ', 1)
            first_name = name_parts[0] if name_parts else ''
            last_name = name_parts[1] if len(name_parts) > 1 else ''
            
            connection.execute(
                sa.text("UPDATE users SET first_name = :first_name, last_name = :last_name WHERE id = :user_id"),
                {"first_name": first_name, "last_name": last_name, "user_id": user_id}
            )
    
    # Make the new columns non-nullable after migration
    op.alter_column('users', 'first_name', nullable=False)
    op.alter_column('users', 'last_name', nullable=False)
    
    # Drop the old name column
    op.drop_column('users', 'name')


def downgrade() -> None:
    # Add back the name column
    op.add_column('users', sa.Column('name', sa.String(), nullable=True))
    
    # Migrate data back: combine first_name and last_name into name
    connection = op.get_bind()
    
    # Get all users
    result = connection.execute(sa.text("SELECT id, first_name, last_name FROM users"))
    
    for user_id, first_name, last_name in result:
        full_name = f"{first_name} {last_name}".strip()
        connection.execute(
            sa.text("UPDATE users SET name = :name WHERE id = :user_id"),
            {"name": full_name, "user_id": user_id}
        )
    
    # Make name column non-nullable
    op.alter_column('users', 'name', nullable=False)
    
    # Drop the new columns
    op.drop_column('users', 'last_name')
    op.drop_column('users', 'first_name')
