# Smart Cabinet Demo (WhatsApp-style Business Chats)

A tiny, runnable demo that looks like WhatsApp: each *chat* is a **business**. 
Send messages and upload files (receipts, invoices, BOLs). The backend simulates parsing and replies with a **system card**. 
Includes a simple **Actions** tab with tappable actions.

## Features (Demo)
- Chats list → pick a **business** (e.g., TDS Distilling).
- Chat thread with bubbles + inline **system cards**.
- Upload images/PDFs → Fake OCR/extraction → auto-reply card with (Vendor, Total, Date).
- **Actions tab** per business: _Report Sales_, _Find Missing Receipts_, _Create PO_ (returns a PDF stub).
- SQLite storage (messages, documents, extractions, actions, tasks).

> NOTE: This is a local demo. The "parser" is fake and deterministic for a few known vendor words in filenames or message text (e.g., "fedex", "ups", "usps", "stripe").

---

## Quick Start

### 1) Create a virtual environment and install deps
```bash
cd smart_cabinet_demo
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2) Run the server
```bash
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000 in your browser.

### 3) Seed example businesses (optional)
The app seeds two businesses on first run: **TDS Distilling** and **The WoodWork Collective**.

---

## Project Structure
```
smart_cabinet_demo/
  app/
    main.py            # FastAPI routes + fake parser + actions
    models.py          # SQLAlchemy models
    database.py        # SQLite session + init + seed
    templates/
      base.html
      index.html       # business list
      chat.html        # chat thread (WhatsApp-style)
      actions.html     # actions tab
    static/
      styles.css       # WhatsApp-like styling
      app.js           # Small interactions
    uploads/           # local file storage
  requirements.txt
  README.md
```

## Notes
- Files are stored under `app/uploads` (not encrypted in this demo).
- PDF stubs for POs are placed under `app/uploads/po_*.pdf`.
- This demo uses only local, open-source libs; no external services are called.

Enjoy!
