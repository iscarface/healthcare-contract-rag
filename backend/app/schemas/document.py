from datetime import datetime
from typing import Optional, Any
from uuid import UUID
from pydantic import BaseModel
from app.models.document import DocumentType, ProcessingStatus


class ContractMetadataResponse(BaseModel):
    title: Optional[str] = None
    parties: Optional[str] = None
    country: Optional[str] = None
    disease_area: Optional[str] = None
    financial_summary: Optional[str] = None
    duration: Optional[str] = None
    special_provisions: Optional[Any] = None

    model_config = {"from_attributes": True}


class DocumentResponse(BaseModel):
    id: UUID
    filename: str
    document_type: DocumentType
    status: ProcessingStatus
    error_message: Optional[str] = None
    uploaded_at: datetime
    processed_at: Optional[datetime] = None
    metadata_record: Optional[ContractMetadataResponse] = None

    model_config = {"from_attributes": True}


class DocumentStatusResponse(BaseModel):
    id: UUID
    status: ProcessingStatus
    error_message: Optional[str] = None
    processed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class BatchUploadItemResult(BaseModel):
    filename: str
    success: bool
    document: Optional[DocumentResponse] = None
    error: Optional[str] = None


class BatchUploadResponse(BaseModel):
    results: list[BatchUploadItemResult]
