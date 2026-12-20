"""What a full card has. An incomplete one is not indexed and not put into collections."""

# Conditions over a revision called `rr`, by the name of what is lacking.
LACKS = {
    "кухня": "rr.cuisine_id IS NULL",
    "тип блюда": "rr.dish_type_id IS NULL",
    "КБЖУ": "rr.nutrition_missing::text <> '[]'",
    "шаги": "NOT EXISTS (SELECT 1 FROM recipe_step s WHERE s.revision_id = rr.id)",
    "фото": "NOT EXISTS (SELECT 1 FROM recipe_photo p WHERE p.revision_id = rr.id)",
}
COMPLETE = " AND ".join(f"NOT ({condition})" for condition in LACKS.values())
