
import pymupdf
from pathlib import Path

# Folder containing the original PDFs
PDF_FOLDER = Path("data/organization_pdfs")

# Folder where extracted text will be saved
OUTPUT_FOLDER = Path("data/extracted_text")
OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

pdf_files = list(PDF_FOLDER.glob("*.pdf"))

if not pdf_files:
    print("No PDF files found in:", PDF_FOLDER)
    raise SystemExit(1)

for pdf_file in pdf_files:
    print(f"\nProcessing: {pdf_file.name}")

    try:
        document = pymupdf.open(pdf_file)
        extracted_pages = []

        for page_number, page in enumerate(document, start=1):
            page_text = page.get_text("text")
            extracted_pages.append(
                f"\n--- PAGE {page_number} ---\n{page_text}"
            )

        document.close()

        output_file = OUTPUT_FOLDER / f"{pdf_file.stem}.txt"
        output_file.write_text(
            "\n".join(extracted_pages),
            encoding="utf-8"
        )

        print("Saved:", output_file)
        print("Pages extracted:", len(extracted_pages))

    except Exception as error:
        print(f"Error processing {pdf_file.name}: {error}")

print("\nPDF extraction completed.")
