
from pathlib import Path

from app.services.version_service import update_document_version

DOCUMENT_ID = "6b0c836ea032cdfbdafcac57"

NEW_PDF = Path("staging/version_test_v2.pdf")

if not NEW_PDF.exists():
    raise FileNotFoundError(
        "Version 2 PDF not found: staging/version_test_v2.pdf"
    )

result = update_document_version(
    document_id=DOCUMENT_ID,
    new_file_path=str(NEW_PDF),
    uploaded_by="test_admin"
)

print("\n========== VERSION UPDATE RESULT ==========")
print(result)
