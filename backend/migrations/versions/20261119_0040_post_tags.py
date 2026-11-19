"""Indexed hashtags for new and existing posts."""
import re
import unicodedata
from alembic import op
import sqlalchemy as sa

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("post_tags",
        sa.Column("post_id", sa.Integer(), sa.ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("tag", sa.String(256), primary_key=True))
    op.create_index("ix_post_tags_tag", "post_tags", ["tag"])
    connection = op.get_bind()
    table = sa.table("post_tags", sa.column("post_id"), sa.column("tag"))
    cursor = 0
    while True:
        rows = connection.execute(sa.text("SELECT id, title, text FROM posts WHERE id > :id ORDER BY id LIMIT 500"), {"id": cursor}).all()
        if not rows:
            break
        entries = []
        for pid, title, text in rows:
            content = re.sub(r"https?://\S+", " ", unicodedata.normalize("NFKC", f"{title or ''}\n{text or ''}"), flags=re.IGNORECASE)
            tags = {m.group(1).casefold() for m in re.finditer(r"(?<![\w/#@])#(\w{1,64})(?!\w)", content)}
            entries.extend({"post_id": pid, "tag": tag} for tag in tags)
        if entries:
            connection.execute(sa.insert(table), entries)
        cursor = rows[-1][0]


def downgrade():
    op.drop_table("post_tags")
