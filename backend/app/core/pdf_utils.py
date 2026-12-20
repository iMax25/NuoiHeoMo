"""Unicode TTF font discovery & registration for Vietnamese PDF generation in ReportLab."""

from functools import lru_cache
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont

FONT_REGULAR_NAME = "VietDeltaSans"
FONT_BOLD_NAME = "VietDeltaSans-Bold"

_FONT_CANDIDATE_PAIRS: tuple[tuple[str, str], ...] = (
    # Linux / Debian / Docker (fonts-dejavu-core)
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    ),
    # Windows system Unicode fonts (full Vietnamese diacritic coverage)
    (
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
    ),
    (
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
    ),
    (
        r"C:\Windows\Fonts\tahoma.ttf",
        r"C:\Windows\Fonts\tahomabd.ttf",
    ),
    # macOS fallback
    (
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ),
)


@lru_cache(maxsize=1)
def get_unicode_pdf_fonts() -> tuple[str, str]:
    """
    Register and return (regular_font_name, bold_font_name) supporting full Vietnamese UTF-8.
    Falls back to Helvetica only if no Unicode TTF font exists on the host OS.
    """
    for regular_path, bold_path in _FONT_CANDIDATE_PAIRS:
        reg_p = Path(regular_path)
        if not reg_p.is_file():
            continue
        bold_p = Path(bold_path)
        resolved_bold = bold_p if bold_p.is_file() else reg_p
        try:
            pdfmetrics.registerFont(TTFont(FONT_REGULAR_NAME, str(reg_p)))
            pdfmetrics.registerFont(TTFont(FONT_BOLD_NAME, str(resolved_bold)))
            registerFontFamily(
                FONT_REGULAR_NAME,
                normal=FONT_REGULAR_NAME,
                bold=FONT_BOLD_NAME,
                italic=FONT_REGULAR_NAME,
                boldItalic=FONT_BOLD_NAME,
            )
            return FONT_REGULAR_NAME, FONT_BOLD_NAME
        except Exception:
            continue
    return "Helvetica", "Helvetica-Bold"
