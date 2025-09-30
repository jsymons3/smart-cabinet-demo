# Smart Cabinet Demo v2 (WhatsApp-style, Excel + OpenAI)

This is an enhanced version of the WhatsApp-style "Business Chats" demo:
- **OpenAI extraction** for free-text messages (optional; falls back to demo extraction if no key).
- **Excel export**: every parsed document or extracted text is appended to `app/data_export.xlsx`.
- Local SQLite DB + file storage.

## Quick Start
```bash
cd smart_cabinet_demo_v2
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Set your OpenAI key (optional but recommended for real extraction)
export OPENAI_API_KEY="sk-..."     # PowerShell: $env:OPENAI_API_KEY="sk-..."

uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000

## Notes
- Two sample businesses are seeded: **TDS Distilling** and **The WoodWork Collective**.
- Upload images/PDFs; send free text like:  
  `attached is an estimate for 3,584.20 from Hauser Packaging for 2,340 cognacaise-750 glass bottles`
- Download per-business Excel from the **Actions** page.
