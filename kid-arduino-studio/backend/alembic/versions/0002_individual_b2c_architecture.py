"""Individual (B2C) Architecture: account_type, nullable institution_id for individual flows,
parent pairing codes, personal user inventories, parent_note, and tenant_key usage counters.

Revision ID: 0002_individual_b2c
Revises: 0001_initial_rbac
Create Date: 2026-12-14 21:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_individual_b2c"
down_revision: Union[str, None] = "0001_initial_rbac"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. users: account_type kolonu + bireysel/kurumsal CheckConstraint güncellemesi
    with op.batch_alter_table("users", recreate="always") as batch_op:
        batch_op.add_column(
            sa.Column(
                "account_type",
                sa.String(length=24),
                nullable=False,
                server_default="institutional",
            )
        )
        batch_op.drop_constraint("ck_users_institution_required", type_="check")
        batch_op.create_check_constraint(
            "ck_users_account_type",
            "account_type IN ('institutional', 'individual')",
        )
        batch_op.create_check_constraint(
            "ck_users_institution_required",
            "(role = 'super_admin' AND institution_id IS NULL) "
            "OR (role IN ('school_admin', 'school_staff', 'teacher') AND institution_id IS NOT NULL AND account_type = 'institutional') "
            "OR (role IN ('student', 'parent') AND ("
            "(account_type = 'institutional' AND institution_id IS NOT NULL) "
            "OR (account_type = 'individual' AND institution_id IS NULL)"
            "))",
        )
        batch_op.create_index("ix_users_account_type", ["account_type"])

    # 2. parent_students: institution_id nullable
    with op.batch_alter_table("parent_students", recreate="always") as batch_op:
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=True)

    # 3. consents: institution_id nullable
    with op.batch_alter_table("consents", recreate="always") as batch_op:
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=True)

    # 4. projects: institution_id nullable + parent_note
    with op.batch_alter_table("projects", recreate="always") as batch_op:
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=True)
        batch_op.add_column(sa.Column("parent_note", sa.Text(), nullable=True))

    # 5. media: institution_id nullable
    with op.batch_alter_table("media", recreate="always") as batch_op:
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=True)

    # 6. notifications: institution_id nullable
    with op.batch_alter_table("notifications", recreate="always") as batch_op:
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=True)

    # 7. usage_counters: institution_id nullable + tenant_key + yeni unique constraint
    with op.batch_alter_table("usage_counters", recreate="always") as batch_op:
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=True)
        batch_op.add_column(
            sa.Column(
                "tenant_key",
                sa.String(length=64),
                nullable=False,
                server_default="individual",
            )
        )
        batch_op.drop_constraint("uq_usage_inst_scope_date", type_="unique")
        batch_op.create_unique_constraint(
            "uq_usage_tenant_scope_date",
            ["tenant_key", "scope_key", "usage_date"],
        )
        batch_op.create_index("ix_usage_counters_tenant_key", ["tenant_key"])

    # Mevcut kurumsal sayaç kayıtlarında tenant_key = institution_id olarak eşitle
    op.execute(
        "UPDATE usage_counters SET tenant_key = institution_id "
        "WHERE institution_id IS NOT NULL AND tenant_key = 'individual'"
    )

    # 8. parent_pairing_codes tablosu
    op.create_table(
        "parent_pairing_codes",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("student_id", sa.String(length=64), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_by_parent_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["used_by_parent_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_parent_pairing_codes_student_id", "parent_pairing_codes", ["student_id"])
    op.create_index("ix_parent_pairing_codes_code", "parent_pairing_codes", ["code"], unique=True)

    # 9. user_inventories tablosu
    op.create_table(
        "user_inventories",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("component_key", sa.String(length=80), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "component_key", name="uq_user_inventory_user_component"),
    )
    op.create_index("ix_user_inventories_user_id", "user_inventories", ["user_id"])


def downgrade() -> None:
    op.drop_table("user_inventories")
    op.drop_table("parent_pairing_codes")

    with op.batch_alter_table("usage_counters", recreate="always") as batch_op:
        batch_op.drop_index("ix_usage_counters_tenant_key")
        batch_op.drop_constraint("uq_usage_tenant_scope_date", type_="unique")
        batch_op.drop_column("tenant_key")
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=False)
        batch_op.create_unique_constraint(
            "uq_usage_inst_scope_date",
            ["institution_id", "scope_key", "usage_date"],
        )

    with op.batch_alter_table("notifications", recreate="always") as batch_op:
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=False)

    with op.batch_alter_table("media", recreate="always") as batch_op:
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=False)

    with op.batch_alter_table("projects", recreate="always") as batch_op:
        batch_op.drop_column("parent_note")
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=False)

    with op.batch_alter_table("consents", recreate="always") as batch_op:
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=False)

    with op.batch_alter_table("parent_students", recreate="always") as batch_op:
        batch_op.alter_column("institution_id", existing_type=sa.String(length=64), nullable=False)

    with op.batch_alter_table("users", recreate="always") as batch_op:
        batch_op.drop_index("ix_users_account_type")
        batch_op.drop_constraint("ck_users_institution_required", type_="check")
        batch_op.drop_constraint("ck_users_account_type", type_="check")
        batch_op.drop_column("account_type")
        batch_op.create_check_constraint(
            "ck_users_institution_required",
            "role = 'super_admin' OR institution_id IS NOT NULL",
        )
