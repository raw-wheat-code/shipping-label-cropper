import os
import re
import shutil
import sys
from datetime import datetime
import pymupdf
from PIL import Image, ImageOps

try:
    import pytesseract
    HAS_PYTESSERACT = True
except ImportError:
    HAS_PYTESSERACT = False


def configure_tesseract():
    """Ensures pytesseract can locate tesseract.exe on Windows."""
    if not HAS_PYTESSERACT:
        return False

    if shutil.which("tesseract"):
        return True

    candidates = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
    ]
    for path in candidates:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            return True

    return False


def render_page_300dpi(input_pdf_path):
    """Renders page 0 of a PDF to an RGB Pillow image at 300 DPI."""
    doc = pymupdf.open(input_pdf_path)
    page = doc[0]
    zoom = 300 / 72
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    doc.close()
    return img, zoom


def detect_carrier_from_text(text):
    """
    Scans text for carrier keywords and tracking prefixes.
    Returns ('3', 'Amazon'), ('2', 'SpeedX'), ('1', 'USPS/Default'), or (None, None).
    """
    if not text:
        return None, None

    lower_text = text.lower()
    compact_text = re.sub(r"\s+", "", lower_text)

    if (
        "amazon" in compact_text
        or "returnauthorizationslip" in compact_text
        or re.search(r"\btba\d{12}\b", compact_text)
        or re.search(r"rma\b", lower_text)
    ):
        return "3", "Amazon"

    if (
        "speedx" in compact_text
        or "5peedx" in compact_text
        or re.search(r"\bspx[a-z0-9]{10,}\b", compact_text)
        or re.search(r"\bsdx\b", lower_text)
    ):
        return "2", "SpeedX"

    if (
        "usps" in compact_text
        or "prioritymail" in compact_text
        or "groundadvantage" in compact_text
    ):
        return "1", "USPS/Default"

    return None, None


def extract_all_text(input_pdf_path, img):
    """
    Attempts native PDF text extraction first (sorted visually); falls back to Tesseract OCR.
    If OCR misses a carrier on the upright page, retries rotated -90.
    """
    doc = pymupdf.open(input_pdf_path)
    native_text = doc[0].get_text("text", sort=True) or ""
    doc.close()

    if native_text.strip():
        print("Text source: embedded PDF text")
        return native_text

    if configure_tesseract():
        print("PDF appears rasterized. Running Tesseract OCR...")
        ocr_img = img.convert("L")
        ocr_img.thumbnail((1600, 2200), Image.Resampling.LANCZOS)
        ocr_text = pytesseract.image_to_string(ocr_img) or ""

        if detect_carrier_from_text(ocr_text)[0] is None:
            print("No carrier found upright; retrying OCR rotated 90 degrees...")
            rotated_img = ocr_img.rotate(-90, expand=True)
            rotated_text = pytesseract.image_to_string(rotated_img) or ""
            if detect_carrier_from_text(rotated_text)[0] is not None:
                return rotated_text
            return rotated_text if len(rotated_text) > len(ocr_text) else ocr_text

        return ocr_text

    print(
        "WARNING: PDF has no embedded text, and Tesseract/pytesseract is not available."
    )
    return ""


def sanitize_filename(name):
    """Converts a recipient name into a safe Windows filename stem."""
    cleaned = re.sub(r'[\\/*?:"<>|]', "", name)
    cleaned = re.sub(r"\s+", "_", cleaned.strip())
    return cleaned


def _clean_candidate(line):
    """Strips street addresses and right-column SpeedX/hub noise glued onto a name line."""
    # If sort=True merged the name and street address (e.g. "Valeria M 7118 Concord Avenue 1"),
    # keep only the part before the street number.
    street_split = re.split(r"\s+\d{1,6}\s+[A-Za-z]", line, maxsplit=1)
    cleaned = street_split[0]

    # Remove trailing hub codes like DFW-071, MCO-604, NOV, and standalone trailing digits
    cleaned = re.sub(r"\b(?:NOV|[A-Z]{3}-\d{2,4})\b", "", cleaned)
    cleaned = re.sub(r"\s+\d{1,2}\s*$", "", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" :,-.")


def _is_valid_name_candidate(candidate):
    """Filters out single letters, carrier banners, numbers, and long instruction lines."""
    if not candidate:
        return False
    cleaned = candidate.strip(" :,-.")
    if len(cleaned) < 3 or len(cleaned) > 45:
        return False
    if any(ch.isdigit() for ch in cleaned):
        return False

    banned_keywords = (
        "usps", "ground", "advantage", "priority", "mail", "postage",
        "paid", "imi", "commercial", "zone", "tracking", "easypost",
        "speedx", "amazon", "return", "vinted", "billing", "desc",
        "sdx", "dgd", "dfw", "mco", "nov",
        "ship to", "deliver to", "bill to", "from:",
    )
    lower = cleaned.lower()
    if any(kw in lower for kw in banned_keywords):
        return False

    words = cleaned.split()
    if len(words) < 2 or len(words) > 6:
        return False
    return True


def extract_recipient_from_text(text):
    """
    Attempts to extract the recipient name from extracted PDF/OCR text.
    Returns None if no confident match is found.
    """
    # lines = [line.strip() for line in text.splitlines() if line.strip()]
    # print(f"[DEBUG] lines = {lines}")
    
    if not text or not text.strip():
        return None

    lines = [line.strip() for line in text.splitlines() if line.strip()]

    # Strategy 1: Strict anchor match (require colon after standalone "TO:")
    anchor_pattern = re.compile(
        r"^(?:SHIP\s*TO|DELIVER\s*TO|TO\s*:)\s*:?\s*(.*)$", re.IGNORECASE
    )
    for i, line in enumerate(lines):
        match = anchor_pattern.match(line)
        if match:
            trailing = _clean_candidate(match.group(1))
            if _is_valid_name_candidate(trailing):
                return trailing
            for j in range(i + 1, min(i + 4, len(lines))):
                candidate = _clean_candidate(lines[j])
                if _is_valid_name_candidate(candidate):
                    return candidate

    # Strategy 2: Find a street address line and grab the line above it
    street_pattern = re.compile(r"^\d{1,6}\s+[A-Za-z]")
    for i in range(len(lines) - 1, 2, -1):
        if street_pattern.match(lines[i]):
            for j in range(i - 1, max(i - 4, -1), -1):
                candidate = _clean_candidate(lines[j])
                if _is_valid_name_candidate(candidate):
                    return candidate

    return None


def place_on_4x6_canvas(img, margin=40):
    """Centers an image onto a strict 4x6 portrait canvas (1200x1800 at 300 DPI)."""
    target_w = 4 * 300   # 1200 px
    target_h = 6 * 300   # 1800 px

    canvas = Image.new("RGB", (target_w, target_h), (255, 255, 255))
    img.thumbnail((target_w - margin, target_h - margin), Image.Resampling.LANCZOS)

    offset_x = (target_w - img.width) // 2
    offset_y = (target_h - img.height) // 2
    canvas.paste(img, (offset_x, offset_y))
    return canvas


def crop_standard(img, zoom, pad_pt=10, margin=40):
    """Handles standard (USPS/UPS) and SpeedX labels."""
    gray = img.convert("L")
    inverted = ImageOps.invert(gray)
    binary = inverted.point(lambda p: 255 if p > 30 else 0)

    bbox = binary.getbbox()
    if bbox:
        pad = int(pad_pt * zoom)
        x0 = max(0, bbox[0] - pad)
        y0 = max(0, bbox[1] - pad)
        x1 = min(img.width, bbox[2] + pad)
        y1 = min(img.height, bbox[3] + pad)
        img = img.crop((x0, y0, x1, y1))

    if img.width > img.height:
        img = img.rotate(90, expand=True)

    return place_on_4x6_canvas(img, margin=margin)


def crop_amazon(img):
    """Detects label band, shaves dashed border, trims ink, and rotates -90."""
    w, h = img.size

    gray = img.convert("L")
    inverted = ImageOps.invert(gray)
    binary = inverted.point(lambda p: 255 if p > 40 else 0)

    pixels = binary.load()
    row_has_ink = [
        sum(1 for x in range(0, w, 4) if pixels[x, y] > 0) > 5
        for y in range(h)
    ]

    max_gap = 40
    bands = []
    in_band = False
    start_y = 0
    gap = 0

    for y, has_ink in enumerate(row_has_ink):
        if has_ink:
            if not in_band:
                start_y = y
                in_band = True
            gap = 0
        elif in_band:
            gap += 1
            if gap > max_gap:
                bands.append((start_y, y - gap))
                in_band = False
    if in_band:
        bands.append((start_y, h - 1))

    if bands:
        y0, y1 = max(bands, key=lambda b: b[1] - b[0])
        img = img.crop((0, y0, w, y1))
        print(f"Detected label band: y={y0} to {y1}")

    inset = 16
    cw, ch = img.size
    if cw > inset * 2 and ch > inset * 2:
        img = img.crop((inset, inset, cw - inset, ch - inset))

    gray = img.convert("L")
    inverted = ImageOps.invert(gray)
    binary = inverted.point(lambda p: 255 if p > 150 else 0)
    bbox = binary.getbbox()
    if bbox:
        img = img.crop(bbox)

    img = img.rotate(-90, expand=True)

    return place_on_4x6_canvas(img, margin=40)


def prompt_carrier_choice():
    """Asks the user to manually choose a label type."""
    print("Select label type:")
    print("  1. Standard (USPS/Default)")
    print("  2. SpeedX")
    print("  3. Amazon")
    return input("Enter 1, 2, or 3: ").strip().lower()


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    input_pdf = os.path.join(script_dir, "input.pdf")
    output_dir = os.path.join(script_dir, "output")

    if not os.path.exists(input_pdf):
        print(f"ERROR: Missing {input_pdf}")
        sys.exit(1)

    img, zoom = render_page_300dpi(input_pdf)
    text = extract_all_text(input_pdf, img)

    # Allow CLI override, otherwise auto-detect carrier
    if len(sys.argv) > 1:
        choice = sys.argv[1].strip().lower()
    else:
        detected_code, detected_name = detect_carrier_from_text(text)
        if detected_code:
            confirm = input(
                f"Detected carrier: {detected_name} (Enter to keep, or 'n' to change): "
            ).strip().lower()
            if confirm in ("n", "no"):
                choice = prompt_carrier_choice()
            else:
                choice = detected_code
        else:
            print("Could not auto-detect carrier (Amazon, SpeedX, or USPS) from input.pdf.")
            choice = prompt_carrier_choice()

    # Route by carrier and handle output naming
    if choice in ("3", "amazon"):
        default_stem = "output_amazon_4x6"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        recipient = f"amazon_return_{timestamp}"
        print(f"Amazon label detected. Naming output: {recipient}.pdf")
        canvas = crop_amazon(img)
    elif choice in ("1", "label", "standard", "usps", "default", "2", "speedx"):
        detected_recipient = extract_recipient_from_text(text)
        if detected_recipient:
            user_name = input(
                f"Recipient name [{detected_recipient}] (Enter to keep, or type override): "
            ).strip()
            recipient = user_name if user_name else detected_recipient
        else:
            recipient = input(
                "Could not auto-detect name. Enter recipient name (or Enter for default): "
            ).strip()

        if choice in ("1", "label", "standard", "usps", "default"):
            default_stem = "output_4x6"
            canvas = crop_standard(img, zoom, pad_pt=10, margin=40)
        else:
            default_stem = "speedx_4x6"
            canvas = crop_standard(img, zoom, pad_pt=6, margin=20)
    else:
        print(f"ERROR: Invalid choice '{choice}'. Use 1, 2, or 3.")
        sys.exit(1)

    os.makedirs(output_dir, exist_ok=True)

    stem = sanitize_filename(recipient) if recipient else default_stem
    output_pdf = os.path.join(output_dir, f"{stem}.pdf")

    canvas.save(output_pdf, "PDF", resolution=300.0)
    print(f"DONE: Created {output_pdf} ({canvas.width}x{canvas.height} portrait)")

    os.startfile(output_pdf)


if __name__ == "__main__":
    main()