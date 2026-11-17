"""email_key: one mailbox - one account

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-12
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GMAIL = {"gmail.com", "googlemail.com"}


def _key(email: str) -> str:
    # Та же логика, что в app/services/email_policy.email_key (копия: миграция не должна зависеть от кода)
    local, _, domain = email.lower().strip().rpartition("@")
    local = local.split("+", 1)[0]
    if domain in GMAIL:
        local, domain = local.replace(".", ""), "gmail.com"
    return f"{local}@{domain}"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {c["name"] for c in inspector.get_columns("users")}
    if "email_key" not in columns:
        op.add_column("users", sa.Column("email_key", sa.String(length=255), nullable=True))
    # Заполняем у существующих аккаунтов. Если у двух аккаунтов получился один ключ
    # (старые «двойники»), второму ключ не ставим — иначе уникальный индекс не создастся.
    rows = bind.execute(sa.text("SELECT id, email FROM users WHERE email IS NOT NULL AND email != '' ORDER BY id")).all()
    seen: set[str] = set()
    for user_id, email in rows:
        key = _key(email)
        if key in seen:
            continue
        seen.add(key)
        bind.execute(sa.text("UPDATE users SET email_key = :k WHERE id = :i"), {"k": key, "i": user_id})
    indexes = {i["name"] for i in inspector.get_indexes("users")}
    if op.f("ix_users_email_key") not in indexes:
        op.create_index(op.f("ix_users_email_key"), "users", ["email_key"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_users_email_key"), table_name="users")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("email_key")
