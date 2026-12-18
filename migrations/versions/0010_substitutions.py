"""Substitutions of ingredients, what each kind of variant forbids, sporty flag.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | None = None
depends_on: str | None = None

BANS = {
    "nut_free": ["nuts", "peanut"],
    "lactose_free": ["lactose", "milk"],
    "gluten_free": ["gluten"],
    "vegan": [
        "meat",
        "poultry",
        "fish",
        "crustaceans",
        "molluscs",
        "milk",
        "lactose",
        "eggs",
        "honey",
        "gelatin",
    ],
}


def upgrade() -> None:
    op.create_table(
        "variant_ban",
        sa.Column("kind", sa.String(16), primary_key=True),
        sa.Column(
            "tag_id",
            sa.Integer(),
            sa.ForeignKey("tag.id", name="fk_variant_ban_tag_id_tag", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    for kind, codes in BANS.items():
        for code in codes:
            op.execute(
                sa.text(
                    "INSERT INTO variant_ban (kind, tag_id) SELECT :kind, id FROM tag "
                    "WHERE code = :code"
                ).bindparams(kind=kind, code=code)
            )
    op.create_table(
        "substitution",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("revision_id", sa.Integer(), nullable=False),
        sa.Column("line_key", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("ingredient_id", sa.Integer()),
        sa.Column("quantity", sa.Numeric(10, 3)),
        sa.Column("unit_id", sa.Integer()),
        sa.Column("grams", sa.Numeric(10, 2)),
        sa.Column("origin", sa.String(8), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("line_sig", sa.String(48), nullable=False),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["recipe_revision.id"],
            name="fk_substitution_revision_id_recipe_revision",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_id"], ["ingredient.id"], name="fk_substitution_ingredient_id_ingredient"
        ),
        sa.ForeignKeyConstraint(["unit_id"], ["unit.id"], name="fk_substitution_unit_id_unit"),
        sa.UniqueConstraint(
            "revision_id", "line_key", "kind", name="uq_substitution_revision_id_line_key_kind"
        ),
    )
    op.create_index("ix_substitution_revision_id", "substitution", ["revision_id"])
    op.add_column(
        "recipe_revision",
        sa.Column("sporty", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "recipe_revision",
        sa.Column("variants", sa.JSON(), server_default=sa.text("'{}'"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("recipe_revision", "variants")
    op.drop_column("recipe_revision", "sporty")
    op.drop_table("substitution")
    op.drop_table("variant_ban")
