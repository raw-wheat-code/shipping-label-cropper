# 4x6 Shipping Label Cropper

A lightweight Windows utility that converts standard 8.5×11 shipping label PDFs into clean, portrait **4×6 thermal-ready PDFs** (1200×1800 at 300 DPI).

It automatically detects the carrier (**USPS**, **SpeedX**, or **Amazon**), applies the appropriate crop/rotation workflow, names the output file using the recipient's name (or a timestamp for Amazon returns), saves it to `/output`, and opens the finished PDF for quick printing.

## Features

- **Automatic Carrier Detection:** Reads embedded PDF text (sorted visually) via PyMuPDF, with an automatic **Tesseract OCR** fallback (including a 90° rotation retry) for flattened or image-only PDFs.
- **Carrier-Specific Cropping:**
  - **USPS / Standard:** Tight bounding-box crop, auto-rotates landscape labels upright, centers on a 4×6 canvas with a clean margin.
  - **SpeedX:** Same bounding-box workflow with tighter padding and canvas margins tuned for SpeedX labels, plus matching for `SPX` tracking prefixes and `SDX` markers.
  - **Amazon Returns:** Detects the main label band, shaves off the dashed border, trims remaining whitespace using a high ink threshold, and rotates -90° to portrait 4×6.
- **Smart Output Naming:**
  - Extracts and cleans the recipient's name for USPS and SpeedX labels (with Enter-to-accept or manual override).
  - Automatically names Amazon return labels `amazon_return_YYYYMMDD_HHMMSS.pdf`.
- **Streamlined Workflow:** Single-key/Enter prompts via `run_crop.bat`. Saves all output into `/output`, opens the generated PDF in your default viewer, and closes the command window automatically unless an error occurs.

## Requirements

- **Windows** (uses `os.startfile()` to open output PDFs and includes a `.bat` launcher)
- **Python 3.9+**
- **Python packages:**
  ```bash
  pip install pymupdf pillow pytesseract
  ```
- **Optional (for scanned/rasterized PDFs):** [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) for Windows. The script automatically checks `PATH` and standard `Program Files` / `LocalAppData` install paths.

## Project Structure

```text
.
├── crop_labels.py     # Main script (file picker, detection, OCR fallback, cropping, naming)
├── run.bat            # Double-click Windows launcher
├── output/            # Generated 4x6 PDFs (git-ignored)
└── archive/           # Optional folder for old labels (git-ignored)
```

## Usage

1. Double-click `run.bat` (or run `python crop_labels.py`).
2. Select your downloaded shipping label PDF in the Windows file picker (defaults to your Downloads folder).
3. Press **Enter** to confirm the detected carrier (or type `n` to choose manually).
4. For USPS/SpeedX, press **Enter** to accept the detected recipient name (or type a custom filename). Amazon returns are named automatically with a timestamp.
5. The cropped 4×6 PDF is saved to `./output/` and opened automatically in your default PDF viewer.

### Command-Line Override

You can also bypass carrier auto-detection or pass a PDF path directly:

```bash
python crop_labels.py 1                          # Standard / USPS (opens file picker)
python crop_labels.py 2                          # SpeedX (opens file picker)
python crop_labels.py 3                          # Amazon (opens file picker)
python crop_labels.py path\to\label.pdf          # Skip file picker
```

## Notes

- **Privacy:** `input.pdf`, `/output/`, and `/archive/` are listed in `.gitignore` so personal addresses and shipping labels are never committed to GitHub.