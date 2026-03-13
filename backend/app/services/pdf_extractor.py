import re

import fitz

from app.services.exam.text_quality import clean_pdf_text, extract_candidate_phrases, extract_candidate_terms


class PDFExtractorService:
    @staticmethod
    def extract_text(file_path: str) -> str:
        document = PDFExtractorService.extract_document(file_path)
        return document["text"]

    @staticmethod
    def extract_document(file_path: str) -> dict:
        doc = fitz.open(file_path)
        pages = [clean_pdf_text(page.get_text("text")) for page in doc]
        doc.close()

        cleaned_pages = [page for page in pages if page]
        chunks = PDFExtractorService._build_chunks(cleaned_pages)

        return {
            "page_count": len(pages),
            "pages": cleaned_pages,
            "text": "\n\n".join(cleaned_pages).strip(),
            "chunks": chunks,
        }

    @staticmethod
    def _build_chunks(pages: list[str], max_chars: int = 1200) -> list[dict]:
        chunks: list[dict] = []

        for page_number, page_text in enumerate(pages, start=1):
            paragraphs = [segment.strip() for segment in re.split(r"\n\s*\n", page_text) if segment.strip()]
            if not paragraphs:
                paragraphs = [page_text]

            buffer = ""
            chunk_index = 1

            for paragraph in paragraphs:
                next_buffer = f"{buffer}\n\n{paragraph}".strip() if buffer else paragraph
                if len(next_buffer) <= max_chars:
                    buffer = next_buffer
                    continue

                if buffer:
                    chunks.append(PDFExtractorService._chunk_record(page_number, chunk_index, buffer))
                    chunk_index += 1
                    buffer = ""

                if len(paragraph) <= max_chars:
                    buffer = paragraph
                    continue

                for start in range(0, len(paragraph), max_chars):
                    part = paragraph[start : start + max_chars].strip()
                    if part:
                        chunks.append(PDFExtractorService._chunk_record(page_number, chunk_index, part))
                        chunk_index += 1

            if buffer:
                chunks.append(PDFExtractorService._chunk_record(page_number, chunk_index, buffer))

        return chunks

    @staticmethod
    def _chunk_record(page_number: int, chunk_index: int, text: str) -> dict:
        keywords = PDFExtractorService._extract_keywords(text)
        return {
            "page_number": page_number,
            "chunk_index": chunk_index,
            "text": text,
            "token_count": max(1, len(text.split())),
            "keywords": keywords,
        }

    @staticmethod
    def _extract_keywords(text: str, limit: int = 8) -> list[str]:
        return (extract_candidate_phrases(text, limit=limit) + extract_candidate_terms(text, limit=limit))[:limit]
