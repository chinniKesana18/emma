from app.db.client import get_db


def get_placeholders_dict() -> dict:
    """
    Fetch placeholders from DB and return as dict {key: description}
    """
    db = get_db()
    placeholders = db.template_placeholders.find({})

    return {p["key"]: p["description"] for p in placeholders}


def get_placeholder_keys() -> list:
    """
    Fetch only placeholder keys as list
    """
    db = get_db()
    placeholders = db.template_placeholders.find({})
    return [p["key"] for p in placeholders]


def get_placeholder_sample_data() -> dict:
    """
    Generate sample data for placeholders (for preview purpose)

    This can be expanded later if needed
    """
    placeholders = get_placeholders_dict()
    sample_data = {}

    for key in placeholders.keys():
        # Create dummy sample values for preview
        sample_data[key] = f"Sample {key.replace('_', ' ').title()}"

    return sample_data
