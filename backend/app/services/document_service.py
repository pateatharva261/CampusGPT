
from app.database.mongodb import get_database
from bson import ObjectId


def save_document(document):
    db = get_database()
    result = db.documents.insert_one(document)
    print("Document saved successfully!")
    return str(result.inserted_id)


def get_all_documents():
    db = get_database()

    documents = list(
        db.documents.find(
            {"document_status": "active"}
        )
    )

    return documents


def get_document_by_id(document_id):
    db = get_database()

    try:
        object_id = ObjectId(document_id)
    except Exception:
        return None

    return db.documents.find_one({"_id": object_id})
