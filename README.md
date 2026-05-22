# PDF Text Editor

Browser-based PDF text editor for WEBTE2. The user uploads a PDF, edits detected text directly inside the rendered preview, and downloads a regenerated PDF with the applied changes.

## Live Project

- Live demo: [https://node82.webte.fei.stuba.sk/webte_z5/](https://node82.webte.fei.stuba.sk/webte_z5/)
- GitHub repository: [https://github.com/shudiehov1902/pdf-text-editor](https://github.com/shudiehov1902/pdf-text-editor)

The deployment runs on a temporary university server. If the link is unavailable when you read this, the server may already have been turned off, reset, or reassigned.

## Main Features

- drag-and-drop PDF upload
- client-side PDF preview with PDF.js
- click-to-edit text directly in the preview
- visual change counter
- generation of a new edited PDF
- backend text-fragment extraction with PyMuPDF
- fallback text extraction through PDF.js
- style-aware replacement of edited text
- handling of Slovak and Czech diacritics
- support for fragmented LaTeX-like text output
- font fallback for Computer Modern, New Computer Modern, and Times-like text
- warning panel for edits that cannot be applied perfectly

## Technology Stack

- Python 3
- Flask
- PyMuPDF (`fitz`)
- HTML
- CSS
- JavaScript
- PDF.js from CDN

The project does not use a database. Uploaded files and generated outputs are stored on disk while the Flask app is running.

## Project Structure

```text
app.py                  Flask app, PDF parsing, edit application, output generation
fonts/                  Bundled font fallbacks used during PDF regeneration
static/
  index.html            Upload and editor UI
  style.css             Viewer and editor styling
  app.js                PDF.js rendering, inline editing, API calls
```

Runtime folders are created automatically and ignored by Git:

```text
storage/uploads/
storage/output/
storage/temp/
```

## API Endpoints

- `GET /` - serves the web editor
- `POST /api/upload` - uploads a PDF and returns a `document_id`
- `GET /api/document?document_id=...` - returns uploaded PDF metadata/file
- `GET /api/fragments?document_id=...` - returns backend-extracted editable text fragments
- `POST /api/generate_pdf` - applies edited fragments and creates a new PDF
- `GET /api/output?document_id=...` - downloads the generated PDF

## Local Setup

1. Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

2. Install dependencies:

```bash
pip install Flask PyMuPDF
```

3. Start the app:

```bash
python app.py
```

4. Open the local server in a browser. Flask usually starts at:

```text
http://127.0.0.1:5000
```

## How To Use

1. Open the application.
2. Drag a PDF into the drop area or click `Vybrat PDF`.
3. Wait until the pages are rendered.
4. Click directly on text in the preview.
5. Edit the text inline.
6. Click the download button to generate the edited PDF.
7. Review warnings if some fragments could not be matched perfectly.

## Deployment Notes

The deployed course URL is:

```text
https://node82.webte.fei.stuba.sk/webte_z5/
```

For production-like deployment, run Flask behind a real web server such as Nginx and proxy requests to the Python process. Uploaded files and generated files should be stored in a writable directory owned by the app user.

## Limitations

PDF editing is difficult because many PDFs do not store text as clean sentences. Text can be split into small fragments, have missing font information, or be positioned letter by letter. This project handles many common cases, including LaTeX-like fragmented text, but some documents may still require manual review after export.

## Verification Checklist

- PDF upload rejects non-PDF files
- uploaded PDF renders in the browser
- text fragments are clickable
- edited text updates the change counter
- generated PDF downloads correctly
- warnings are shown when a fragment cannot be applied cleanly
