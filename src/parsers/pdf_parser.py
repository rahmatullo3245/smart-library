from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess
import tempfile

import fitz


OCR_WORKERS = 4
OCR_BATCH_SIZE = OCR_WORKERS * 2


def _run_ocr(image_path: str, languages: str) -> tuple[str, str | None]:
    try:
        environment = dict(os.environ, OMP_THREAD_LIMIT="1")
        result = subprocess.run(
            ["tesseract", image_path, "stdout", "-l", languages, "--psm", "6"],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
            env=environment,
        )
        return result.stdout.strip(), None
    except Exception as exc:
        return "", str(exc)[:500]


def extract_pdf_pages(file_path: str | Path) -> list[dict]:
    """Extract page text and OCR scanned pages, preserving original page numbers."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"PDF topilmadi: {path}")

    languages = os.getenv("OCR_LANGUAGES", "tgk+rus+eng")
    pages: list[dict] = []
    ocr_queue: list[tuple[int, str, str]] = []

    def flush_ocr_batch(executor: ThreadPoolExecutor) -> None:
        if not ocr_queue:
            return
        futures = [executor.submit(_run_ocr, image_path, languages)
                   for _, image_path, _ in ocr_queue]
        for (page_index, image_path, original_text), future in zip(ocr_queue, futures):
            ocr_text, error = future.result()
            if len(ocr_text) > len(original_text):
                pages[page_index]["text"] = ocr_text
                pages[page_index]["ocr_used"] = bool(ocr_text)
            if error:
                pages[page_index]["ocr_error"] = error
            Path(image_path).unlink(missing_ok=True)
        ocr_queue.clear()

    with tempfile.TemporaryDirectory(prefix="library_pdf_ocr_") as temp_dir:
        with ThreadPoolExecutor(max_workers=OCR_WORKERS) as executor:
            with fitz.open(path) as document:
                for page_index, page in enumerate(document):
                    text = page.get_text("text").strip()
                    has_scanned_image = bool(page.get_images(full=True))
                    should_ocr = len(text) < 30 and has_scanned_image
                    result = {
                        "page_number": page_index + 1,
                        "text": text,
                        "ocr_attempted": should_ocr,
                        "ocr_used": False,
                    }
                    pages.append(result)
                    if should_ocr:
                        pixmap = page.get_pixmap(matrix=fitz.Matrix(1, 1), alpha=False)
                        image_path = Path(temp_dir) / f"page_{page_index + 1}.png"
                        image_path.write_bytes(pixmap.tobytes("png"))
                        ocr_queue.append((page_index, str(image_path), text))
                        if len(ocr_queue) >= OCR_BATCH_SIZE:
                            flush_ocr_batch(executor)
            flush_ocr_batch(executor)

    return pages
