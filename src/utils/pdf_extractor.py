"""PDF text extraction: PyPDF2 first, Tesseract OCR fallback."""
import logging
from pathlib import Path
from typing import Tuple

logger = logging.getLogger(__name__)


def extract_with_pypdf2(pdf_path: Path) -> str:
    try:
        import PyPDF2
        text_parts = []
        with open(pdf_path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            for page in reader.pages:
                page_text = page.extract_text() or ""
                text_parts.append(page_text)
        return "\n".join(text_parts).strip()
    except Exception as e:
        logger.warning(f"PyPDF2 failed for {pdf_path.name}: {e}")
        return ""


def extract_with_ocr(pdf_path: Path) -> str:
    try:
        from pdf2image import convert_from_path
        import pytesseract
        images = convert_from_path(str(pdf_path), dpi=200)
        texts = []
        for img in images:
            texts.append(pytesseract.image_to_string(img))
        return "\n".join(texts).strip()
    except Exception as e:
        logger.warning(f"OCR failed for {pdf_path.name}: {e}")
        return ""


def extract_text(pdf_path: Path) -> Tuple[str, str]:
    """
    Returns (text, method) where method is 'pypdf2', 'ocr', or 'failed'.
    """
    text = extract_with_pypdf2(pdf_path)
    if len(text) > 50:
        return text, "pypdf2"

    logger.info(f"PyPDF2 returned sparse text for {pdf_path.name}, trying OCR...")
    text = extract_with_ocr(pdf_path)
    if len(text) > 50:
        return text, "ocr"

    return text or "", "failed"
