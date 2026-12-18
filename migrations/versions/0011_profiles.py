"""Questionnaire, exclusions, diets, withdrawal of consent.

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | None = None
depends_on: str | None = None

DIETS = {
    "vegetarian": (
        "вегетарианский",
        ["meat", "poultry", "fish", "crustaceans", "molluscs", "gelatin"],
    ),
    "pescatarian": ("пескетарианский", ["meat", "poultry", "gelatin"]),
    "vegan": (
        "веганский",
        [
            "meat",
            "poultry",
            "fish",
            "crustaceans",
            "molluscs",
            "gelatin",
            "milk",
            "lactose",
            "eggs",
            "honey",
        ],
    ),
}


def upgrade() -> None:
    op.add_column("consent", sa.Column("revoked_at", sa.DateTime(timezone=True)))
    diet = op.create_table(
        "diet",
        sa.Column("code", sa.String(16), primary_key=True),
        sa.Column("name", sa.String(32), nullable=False),
    )
    op.bulk_insert(diet, [{"code": code, "name": name} for code, (name, _) in DIETS.items()])
    op.create_table(
        "diet_ban",
        sa.Column(
            "diet_code",
            sa.String(16),
            sa.ForeignKey("diet.code", name="fk_diet_ban_diet_code_diet", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "tag_id",
            sa.Integer(),
            sa.ForeignKey("tag.id", name="fk_diet_ban_tag_id_tag", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    for code, (_, tags) in DIETS.items():
        for tag in tags:
            op.execute(
                sa.text(
                    "INSERT INTO diet_ban (diet_code, tag_id) SELECT :diet, id FROM tag"
                    " WHERE code = :tag"
                ).bindparams(diet=code, tag=tag)
            )
    op.create_table(
        "health_profile",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("user.id", name="fk_health_profile_user_id_user", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("goal", sa.String(16)),
        sa.Column(
            "diet",
            sa.String(16),
            sa.ForeignKey("diet.code", name="fk_health_profile_diet_diet", ondelete="SET NULL"),
        ),
        sa.Column("kcal", sa.Integer()),
        sa.Column("protein", sa.Integer()),
        sa.Column("fat", sa.Integer()),
        sa.Column("carbs", sa.Integer()),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_table(
        "dietary_exclusion",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("tag_id", sa.Integer()),
        sa.Column("ingredient_id", sa.Integer()),
        sa.Column("reason", sa.String(8), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.id"],
            name="fk_dietary_exclusion_user_id_user",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tag_id"], ["tag.id"], name="fk_dietary_exclusion_tag_id_tag", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_id"],
            ["ingredient.id"],
            name="fk_dietary_exclusion_ingredient_id_ingredient",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "(tag_id IS NULL) <> (ingredient_id IS NULL)", name="ck_dietary_exclusion_one_target"
        ),
        sa.UniqueConstraint("user_id", "tag_id", name="uq_dietary_exclusion_user_id_tag_id"),
        sa.UniqueConstraint(
            "user_id", "ingredient_id", name="uq_dietary_exclusion_user_id_ingredient_id"
        ),
    )
    op.create_index("ix_dietary_exclusion_user_id", "dietary_exclusion", ["user_id"])


def downgrade() -> None:
    op.drop_table("dietary_exclusion")
    op.drop_table("health_profile")
    op.drop_table("diet_ban")
    op.drop_table("diet")
    op.drop_column("consent", "revoked_at")
