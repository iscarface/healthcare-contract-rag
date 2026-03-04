import pytest
from unittest.mock import MagicMock
from fastapi import UploadFile

from app.services.document_service import validate_upload_file


def make_upload_file(filename: str, content_type: str = "application/pdf") -> UploadFile:
    mock = MagicMock(spec=UploadFile)
    mock.filename = filename
    mock.content_type = content_type
    return mock


@pytest.mark.unit
class TestFileValidation:
    def test_valid_pdf_passes(self):
        f = make_upload_file("contract.pdf")
        validate_upload_file(f)  # should not raise

    def test_txt_file_rejected(self):
        f = make_upload_file("document.txt", "text/plain")
        with pytest.raises(TypeError, match="Only PDF"):
            validate_upload_file(f)

    def test_no_extension_rejected(self):
        f = make_upload_file("noextension", "application/octet-stream")
        with pytest.raises(TypeError, match="Only PDF"):
            validate_upload_file(f)

    def test_docx_file_rejected(self):
        f = make_upload_file("report.docx", "application/vnd.openxmlformats-officedocument")
        with pytest.raises(TypeError, match="Only PDF"):
            validate_upload_file(f)

    def test_pdf_with_any_mime_passes_extension_check(self):
        f = make_upload_file("contract.pdf", "application/octet-stream")
        validate_upload_file(f)  # only extension is checked

    def test_missing_filename_rejected(self):
        f = make_upload_file("", "application/pdf")
        with pytest.raises(ValueError, match="required"):
            validate_upload_file(f)
