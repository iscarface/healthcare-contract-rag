import io
import logging
import re
import uuid
from typing import Optional

import pdfplumber
from langchain_core.documents import Document as LCDocument
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.document import Document, ContractMetadata, DocumentType, ProcessingStatus
from app.services import document_service, storage_service
from app.services.prompt_service import get_prompt
from app.services.vector_store_service import vector_store_service

logger = logging.getLogger(__name__)
settings = get_settings()


class ClassificationResult(BaseModel):
    document_type: str = Field(
        description="Type of document: 'contract', 'report', or 'invoice'"
    )


class ContractMetadataSchema(BaseModel):
    title: Optional[str] = Field(None, description="Contract title")
    parties: Optional[str] = Field(None, description="Parties involved, as a single string")
    country: Optional[str] = Field(None, description="Country where contract applies")
    disease_area: Optional[str] = Field(None, description="Disease area or therapeutic area")
    financial_summary: Optional[str] = Field(None, description="Summary of financial terms")
    duration: Optional[str] = Field(None, description="Contract duration")
    special_provisions: Optional[list[str]] = Field(None, description="List of special provisions")


CLASSIFICATION_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "You are a document classifier. Classify the document as one of: 'contract', 'report', or 'invoice'.",
    ),
    ("human", "Document text (first 2000 chars):\n\n{text}\n\nClassify this document."),
])

EXTRACTION_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "You are an expert at extracting structured information from value-based healthcare contracts. "
        "Extract all available fields from the document text. If a field is not present, return null.",
    ),
    (
        "human",
        "Contract text:\n\n{text}\n\nExtract the contract metadata.",
    ),
])


SECTION_PATTERN = re.compile(
    r"^(?:"
    r"[A-Z][A-Z\s]{4,}$"           # ALL CAPS headers (at least 5 chars)
    r"|(?:Section|Article|SECTION|ARTICLE)\s+\d+"  # Section X / Article X
    r"|\d+\.\s+[A-Z]"              # Numbered headings like "1. Definitions"
    r"|[IVXLC]+\.\s+[A-Z]"         # Roman numeral headings
    r")",
    re.MULTILINE,
)


def _detect_sections(pages: list[LCDocument]) -> list[dict]:
    sections = []
    current_title = "Preamble"
    current_text = ""
    current_page_start = 1
    section_index = 0

    for page_doc in pages:
        page_num = page_doc.metadata.get("page", 1)
        lines = page_doc.page_content.split("\n")

        for line in lines:
            stripped = line.strip()
            if stripped and SECTION_PATTERN.match(stripped):
                if current_text.strip():
                    sections.append({
                        "title": current_title,
                        "text": current_text.strip(),
                        "index": section_index,
                        "page_start": current_page_start,
                        "page_end": page_num,
                    })
                    section_index += 1
                current_title = stripped
                current_text = ""
                current_page_start = page_num
            else:
                current_text += line + "\n"

    if current_text.strip():
        last_page = pages[-1].metadata.get("page", 1) if pages else 1
        sections.append({
            "title": current_title,
            "text": current_text.strip(),
            "index": section_index,
            "page_start": current_page_start,
            "page_end": last_page,
        })

    if not sections:
        full_text = "\n".join(p.page_content for p in pages)
        sections.append({
            "title": "Full Document",
            "text": full_text,
            "index": 0,
            "page_start": 1,
            "page_end": pages[-1].metadata.get("page", 1) if pages else 1,
        })

    return sections


async def process_document(doc_id: uuid.UUID, file_path: str, session: AsyncSession) -> None:
    await document_service.update_status(doc_id, ProcessingStatus.processing, session)
    logger.info("Processing document %s", doc_id)

    # 0. Clean up old vectors from previous processing (idempotent for first-time uploads)
    await vector_store_service.delete_document(str(doc_id))

    # 1. Download PDF from MinIO and extract text
    try:
        content = await storage_service.download_file(file_path)
        pages = []
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for i, page in enumerate(pdf.pages):
                text = page.extract_text() or ""
                pages.append(LCDocument(
                    page_content=text,
                    metadata={"page": i + 1, "source": file_path},
                ))
    except Exception as e:
        raise RuntimeError(f"Failed to load PDF: {e}") from e

    if not pages:
        raise RuntimeError("PDF contains no extractable text")

    full_text = "\n".join(p.page_content for p in pages)

    classification_llm = ChatOpenAI(
        model=settings.classification_model,
        api_key=settings.openai_api_key,
        temperature=0,
    )

    # 2. Classify document
    cls_prompt = get_prompt(settings.classification_prompt_name, fallback=CLASSIFICATION_PROMPT)
    classification_chain = cls_prompt | classification_llm.with_structured_output(ClassificationResult)
    classification: ClassificationResult = await classification_chain.ainvoke(
        {"text": full_text[:2000]}
    )
    doc_type_str = classification.document_type.lower()
    doc_type = DocumentType(doc_type_str) if doc_type_str in DocumentType.__members__ else DocumentType.unknown

    # Update document type
    result = await session.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one()
    doc.document_type = doc_type
    await session.commit()

    # 3. Extract structured metadata
    extraction_llm = ChatOpenAI(
        model=settings.extraction_model,
        api_key=settings.openai_api_key,
        temperature=0,
    )
    ext_prompt = get_prompt(settings.extraction_prompt_name, fallback=EXTRACTION_PROMPT)
    extraction_chain = ext_prompt | extraction_llm.with_structured_output(ContractMetadataSchema)
    metadata: ContractMetadataSchema = await extraction_chain.ainvoke({"text": full_text})

    existing_meta_result = await session.execute(
        select(ContractMetadata).where(ContractMetadata.document_id == doc_id)
    )
    existing_meta = existing_meta_result.scalar_one_or_none()
    if existing_meta:
        existing_meta.title = metadata.title
        existing_meta.parties = metadata.parties
        existing_meta.country = metadata.country
        existing_meta.disease_area = metadata.disease_area
        existing_meta.financial_summary = metadata.financial_summary
        existing_meta.duration = metadata.duration
        existing_meta.special_provisions = metadata.special_provisions
        existing_meta.raw_text = full_text[:50000]
    else:
        contract_meta = ContractMetadata(
            document_id=doc_id,
            title=metadata.title,
            parties=metadata.parties,
            country=metadata.country,
            disease_area=metadata.disease_area,
            financial_summary=metadata.financial_summary,
            duration=metadata.duration,
            special_provisions=metadata.special_provisions,
            raw_text=full_text[:50000],
        )
        session.add(contract_meta)
    await session.commit()

    # 3b. Upsert document summary for hierarchical retrieval
    summary_parts = [
        f"Contract: {metadata.title or doc.filename}",
        f"Country: {metadata.country or 'Unknown'}",
        f"Parties: {metadata.parties or 'Unknown'}",
        f"Disease Area: {metadata.disease_area or 'Unknown'}",
        f"Duration: {metadata.duration or 'Unknown'}",
    ]
    summary_text = " | ".join(summary_parts)
    await vector_store_service.ensure_summary_collection()
    await vector_store_service.upsert_document_summary(
        str(doc_id), str(doc.user_id), summary_text
    )

    # 4. Section-aware chunking
    sections = _detect_sections(pages)
    splitter = RecursiveCharacterTextSplitter(chunk_size=1500, chunk_overlap=200)
    chunks: list[LCDocument] = []
    chunk_index = 0

    for section in sections:
        section_doc = LCDocument(
            page_content=section["text"],
            metadata={
                "section_title": section["title"],
                "section_index": section["index"],
                "page_start": section["page_start"],
                "page_end": section["page_end"],
            },
        )
        section_chunks = splitter.split_documents([section_doc])
        for sc in section_chunks:
            sc.metadata["document_id"] = str(doc_id)
            sc.metadata["user_id"] = str(doc.user_id)
            sc.metadata["filename"] = doc.filename
            sc.metadata["document_type"] = doc_type.value
            sc.metadata["contract_title"] = metadata.title or ""
            sc.metadata["parties"] = metadata.parties or ""
            sc.metadata["country"] = metadata.country or ""
            sc.metadata["chunk_index"] = chunk_index
            chunk_index += 1
            prefix = f"Contract: {metadata.title or doc.filename} | Country: {metadata.country or 'Unknown'}\n\n"
            sc.page_content = prefix + sc.page_content
        chunks.extend(section_chunks)

    # 5. Store in Qdrant
    await vector_store_service.add_documents(chunks)

    await document_service.update_status(doc_id, ProcessingStatus.completed, session)
    logger.info("Successfully processed document %s (%d chunks)", doc_id, len(chunks))
