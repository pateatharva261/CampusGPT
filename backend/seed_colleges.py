"""Run python -m seed_colleges --apply to add the Pune registry. Default is a dry run."""

import argparse
import asyncio
import json
import secrets
from pathlib import Path

from pydantic import HttpUrl

from app.core.academic_catalog import seed_catalogs
from app.api.auth import admin_application
from app.core.database import connect
from app.core.models import AdminRegister, CollegeCreate, CollegeID
from app.api.super_admin import scrape_logo
from app.core.tenant_schema import install


class SeedCollege(CollegeCreate):
    code_source: HttpUrl
    domain_source: HttpUrl
    cet_code: CollegeID | None = None

    def registry_record(self):
        record = super().registry_record()
        if self.cet_code:
            record["cet_code"] = self.cet_code
        return record


def registry():
    rows = json.loads(Path(__file__).with_name("pune_colleges.json").read_text(encoding="utf-8"))
    result = [SeedCollege.model_validate(row).registry_record() for row in rows]
    ids = [row["college_id"] for row in result]
    domains = [domain for row in result for domain in row["allowed_email_domains"]]
    if len(set(ids)) != len(ids) or len(set(domains)) != len(domains):
        raise ValueError("College codes and routing domains must be unique.")
    return result


SAMPLES = {
    "06006": ("Aditi Kulkarni", "Registrar"),
    "06271": ("Rahul Joshi", "Head of Department"),
    "06175": ("Sneha Patil", "IQAC Coordinator"),
    "06146": ("Vikram Deshmukh", "Academic Coordinator"),
    "06276": ("Neha Shah", "Registrar"),
}


async def seed_samples(db, records, apply=False):
    count = 0
    for row in records:
        code = row["college_id"]
        scope = {"college_id": code}
        if code not in SAMPLES or await db.college_admins.find_one(scope, {"_id": 1}):
            continue
        if not apply:
            count += 1
            continue
        name, designation = SAMPLES[code]
        data = AdminRegister(name=name, designation=designation, college_id=code,
                             email=f"campusgpt-demo-{code}@" + row["allowed_email_domains"][0],
                             password=secrets.token_urlsafe(48), employee_id=f"DEMO-{code}")
        sample = await admin_application(data, row["name"], sample=True)
        result = await db.college_admins.update_one(scope, {"$setOnInsert": sample}, upsert=True)
        count += int(result.upserted_id is not None)
    return count


async def previous_record(db, row):
    """Only migrate exact matches for the previous version of these three public records."""
    before = dict(row)
    if row["college_id"] == "06006":
        before.pop("cet_code")
        before["college_id"] = "16006"
    elif row["college_id"] == "06271":
        before["allowed_email_domains"] = ["pict.edu"]
    elif row["college_id"] == "06276":
        before.update(short_name="CCOEW", official_website="https://www.cumminscollege.org",
                      website_url="https://www.cumminscollege.org/")
    else:
        return None
    if not await db.colleges.find_one(before, {"_id": 1}):
        return None
    if before["college_id"] == "16006":
        for name in ("students", "college_admins", "documents", "chat_sessions", "unanswered_queries"):
            if await db[name].find_one({"college_id": {"$in": ["06006", "16006"]}}, {"_id": 1}):
                raise RuntimeError("COEP has tenant data. Migrate dependent records before changing its ID.")
    return before


async def seed(db, records, apply=False):
    pending, migrations = [], []
    for row in records:
        code = row["college_id"]
        domains = row["allowed_email_domains"]
        matches = await db.colleges.find({"$or": [
            {"college_id": code}, {"allowed_email_domains": {"$in": domains}},
            {"official_domain": {"$in": domains}},
        ]}).to_list(length=2)
        if not matches:
            pending.append(row)
        elif len(matches) != 1 or any(matches[0].get(key) != value for key, value in row.items()):
            previous = await previous_record(db, row) if len(matches) == 1 else None
            if not previous:
                raise RuntimeError(f"Registry conflict for {code}. No existing college was overwritten.")
            migrations.append((previous, row))
            print("Updating" if apply else "Would update", code, row["short_name"])
    if not apply:
        return len(pending)

    await install(db)
    for previous, row in migrations:
        result = await db.colleges.update_one(previous, {"$set": row})
        if result.matched_count != 1:
            raise RuntimeError("College changed since preflight. Recheck the registry.")
    semaphore = asyncio.Semaphore(5)

    async def prepare(row):
        async with semaphore:
            logo = await scrape_logo(row["official_website"])
            return {**row, "logo_url": logo}

    prepared = await asyncio.gather(*(prepare(row) for row in pending))
    for row in prepared:
        await db.colleges.update_one({"college_id": row["college_id"]}, {"$setOnInsert": row}, upsert=True)
    for row in records:
        actual = await db.colleges.find_one({"college_id": row["college_id"], "is_verified": True})
        if not actual or actual["allowed_email_domains"] != row["allowed_email_domains"]:
            raise RuntimeError(f"Failed to verify {row['college_id']}")
        logo = actual.get("logo_url") or ""
        kind = "stored icon" if logo.startswith("data:") else "website logo" if logo else "no icon"
        print(row["college_id"], row["short_name"], kind)
    await seed_catalogs(db, (record["college_id"] for record in records))
    return len(prepared)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--onboarding", action="store_true", help="Five engineering colleges and sample requests")
    group.add_argument("--pair-only", action="store_true", help="Only MITAOE and PCCOE")
    args = parser.parse_args()
    records = registry()
    if args.pair_only:
        records = [r for r in records if r["college_id"] in ("06146", "06175")]
    if args.onboarding:
        records = [row for row in records if row["college_id"] in SAMPLES]
        if len(records) != len(SAMPLES):
            raise RuntimeError("Missing an onboarding college.")
    async with connect(initialize_indexes=args.apply) as db:
        count = await seed(db, records, args.apply)
        if args.onboarding:
            samples = await seed_samples(db, records, args.apply)
            print("Created" if args.apply else "Would create", samples, "sample admin requests.")
        print("Inserted" if args.apply else "Would insert", count, "of", len(records), "institutions.")


if __name__ == "__main__":
    asyncio.run(main())
