"""Security helpers for Excel (.xlsx) import validation and export formula neutralization."""

from collections.abc import Iterable
from io import BytesIO
from typing import Any
from zipfile import BadZipFile, ZipFile

from fastapi import UploadFile

from app.core.exceptions import ValidationAppError

MAX_EXCEL_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_EXCEL_UNCOMPRESSED_BYTES = 50 * 1024 * 1024  # 50 MB
MAX_EXCEL_ZIP_ENTRIES = 500
MAX_EXCEL_COMPRESSION_RATIO = 100.0
MAX_IMPORT_ROWS = 5000

_FORMULA_PREFIX_CHARS = frozenset({"=", "+", "-", "@", "\t", "\r", "\n"})
_ZIP_MAGIC_PREFIX = b"PK\x03\x04"


def sanitize_excel_cell(value: Any) -> Any:
    """
    Neutralize Excel / CSV Formula Injection (OWASP CWE-1236).
    Strings starting with formula trigger characters (=, +, -, @, TAB, CR, LF) or
    leading whitespace before a formula trigger are prefixed with a single quote so
    spreadsheet software treats them strictly as literal text.
    """
    if not isinstance(value, str) or not value:
        return value
    first_char = value[0]
    stripped = value.lstrip()
    if first_char in _FORMULA_PREFIX_CHARS or (stripped and stripped[0] in _FORMULA_PREFIX_CHARS):
        return f"'{value}"
    return value


def sanitize_excel_row(row: Iterable[Any]) -> list[Any]:
    return [sanitize_excel_cell(cell) for cell in row]


async def read_upload_bytes_limited(
    upload: UploadFile, max_bytes: int = MAX_EXCEL_UPLOAD_BYTES
) -> bytes:
    """Read an uploaded file in chunks while enforcing a hard memory/size ceiling."""
    chunks: list[bytes] = []
    total = 0
    chunk_size = 256 * 1024  # 256 KB
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ValidationAppError(
                "EXCEL_FILE_TOO_LARGE",
                f"Dung lượng file Excel vượt quá giới hạn cho phép ({max_bytes // (1024 * 1024)} MB).",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def validate_xlsx_archive_safe(file_bytes: bytes, file_name: str = "upload.xlsx") -> None:
    """
    Defensive validation before passing .xlsx bytes to openpyxl:
    - Enforces .xlsx extension & ZIP magic bytes
    - Caps raw size, archive entry count, uncompressed total size & compression ratio (Zip Bomb)
    - Rejects XML DTD / ENTITY declarations (XXE & Billion Laughs XML Bomb)
    """
    if not file_name.lower().endswith(".xlsx"):
        raise ValidationAppError(
            "INVALID_EXCEL_EXTENSION",
            "Chỉ hỗ trợ nhập file bảng tính định dạng .xlsx.",
        )
    if len(file_bytes) > MAX_EXCEL_UPLOAD_BYTES:
        raise ValidationAppError(
            "EXCEL_FILE_TOO_LARGE",
            f"Dung lượng file Excel vượt quá giới hạn cho phép ({MAX_EXCEL_UPLOAD_BYTES // (1024 * 1024)} MB).",
        )
    if len(file_bytes) < 4 or not file_bytes.startswith(_ZIP_MAGIC_PREFIX):
        raise ValidationAppError(
            "INVALID_EXCEL_FILE",
            "File tải lên không phải định dạng Excel (.xlsx) hợp lệ.",
        )

    try:
        with ZipFile(BytesIO(file_bytes)) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_EXCEL_ZIP_ENTRIES:
                raise ValidationAppError(
                    "EXCEL_ARCHIVE_TOO_MANY_ENTRIES",
                    "Cấu trúc file Excel bất thường (vượt quá giới hạn số thành phần nén).",
                )
            total_uncompressed = 0
            for info in infos:
                if info.flag_bits & 0x1:
                    raise ValidationAppError(
                        "ENCRYPTED_EXCEL_NOT_SUPPORTED",
                        "Không hỗ trợ file Excel có đặt mật khẩu mã hóa.",
                    )
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_EXCEL_UNCOMPRESSED_BYTES:
                    raise ValidationAppError(
                        "EXCEL_ZIP_BOMB_DETECTED",
                        "Dung lượng giải nén của file Excel vượt giới hạn an toàn (50 MB).",
                    )
                if info.compress_size > 0:
                    ratio = info.file_size / info.compress_size
                    if ratio > MAX_EXCEL_COMPRESSION_RATIO and info.file_size > 1024 * 1024:
                        raise ValidationAppError(
                            "EXCEL_ZIP_BOMB_DETECTED",
                            "Tỷ lệ nén của file Excel vượt ngưỡng an toàn cho phép.",
                        )
                if info.filename.lower().endswith((".xml", ".rels")):
                    # Inspect header/full small XML for DTD/ENTITY declarations
                    with zf.open(info, "r") as member:
                        head = member.read(65536)
                    upper = head.upper()
                    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
                        raise ValidationAppError(
                            "UNSAFE_XML_CONTENT",
                            "Phát hiện khai báo XML DTD/ENTITY không an toàn bên trong file Excel.",
                        )
    except ValidationAppError:
        raise
    except BadZipFile as exc:
        raise ValidationAppError(
            "INVALID_EXCEL_FILE",
            "File tải lên không phải định dạng Excel (.xlsx) hợp lệ.",
        ) from exc
