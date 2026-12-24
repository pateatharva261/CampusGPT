"""Canonical document labels shared by the API, registry seed and standalone RAG."""

import unicodedata

GENERAL = "General"
ALL_YEARS = "All years"
DEFAULTS = {
    "departments": (GENERAL, "Computer Engineering", "IT", "ENTC", "Mechanical", "Civil", "AIML", "Data Science"),
    "academic_years": ("FE", "SE", "TE", "BE"),
}


def normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split())


def catalog_entry(code: str, name: str) -> dict:
    name = normalize(name)
    return {"college_id": code, "key": name.casefold(), "name": name, "active": True}


async def seed_catalogs(db, codes):
    """Add missing defaults without changing existing names or reactivating archived entries."""
    from pymongo import UpdateOne

    codes = list(codes)
    for collection, names in DEFAULTS.items():
        operations = []
        for code in codes:
            for name in names:
                item = catalog_entry(code, name)
                operations.append(UpdateOne({"college_id": code, "key": item["key"]},
                                            {"$setOnInsert": item}, upsert=True))
        if operations:
            await db[collection].bulk_write(operations, ordered=False)
