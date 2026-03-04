import io
import logging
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


async def process_document(doc_id: uuid.UUID, file_path: str, session: AsyncSession) -> None:
    await document_service.update_status(doc_id, ProcessingStatus.processing, session)
    logger.info("Processing document %s", doc_id)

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

    llm = ChatOpenAI(
        model="gpt-4o-mini",
        api_key=settings.openai_api_key,
        temperature=0,
    )

    # 2. Classify document
    classification_chain = CLASSIFICATION_PROMPT | llm.with_structured_output(ClassificationResult)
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
    extraction_chain = EXTRACTION_PROMPT | llm.with_structured_output(ContractMetadataSchema)
    metadata: ContractMetadataSchema = await extraction_chain.ainvoke({"text": full_text})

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

    # 4. Chunk text
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    chunks: list[LCDocument] = splitter.split_documents(pages)

    for chunk in chunks:
        chunk.metadata["document_id"] = str(doc_id)
        chunk.metadata["user_id"] = str(doc.user_id)
        chunk.metadata["filename"] = doc.filename

    # 5. Store in Qdrant
    await vector_store_service.add_documents(chunks)

    await document_service.update_status(doc_id, ProcessingStatus.completed, session)
    logger.info("Successfully processed document %s (%d chunks)", doc_id, len(chunks))
