
from datetime import datetime, timezone
from bson import ObjectId


def create_document_record(
    title,
    university_id,
    college_id,
    department_id,
    category,
    academic_year,
    file_path,
    uploaded_by
):
    document = {
        "_id": ObjectId(),

        "title": title,
        "university_id": university_id,
        "college_id": college_id,
        "department_id": department_id,

        "category": category,
        "academic_year": academic_year,

        "versions": [
            {
                "version": 1,
                "file_path": file_path,
                "status": "active",
                "uploaded_at": datetime.now(timezone.utc),
                "uploaded_by": uploaded_by
            }
        ],

        "active_version": 1,
        "document_status": "active",

        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc)
    }

    return document
