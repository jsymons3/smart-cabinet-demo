from fastapi import FastAPI, Form, UploadFile, File, Request
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from pathlib import Path
from datetime import datetime, date
import re, random, json, os
from typing import Optional, Dict, Any
import pandas as pd

from .database import Base, engine, get_db, SessionLocal
from .models import Business, Message, Document, DocExtraction, Action, Task

# ----- Optional OpenAI client -----
try:
    from openai import OpenAI
    OPENAI_KEY = os.environ.get("OPENAI_API_KEY")
    oaiclient = OpenAI(api_key=OPENAI_KEY) if OPENAI_KEY else None
except Exception:
    OPENAI_KEY = None
    oaiclient = None

app = FastAPI(title="Smart Cabinet Demo v2")

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True, parents=True)
EXPORT_XLSX = BASE_DIR / "data_export.xlsx"

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# --------- DB init & seed ---------
def seed(db: Session):
    names = ["TDS Distilling", "The WoodWork Collective"]
    for nm in names:
        if not db.query(Business).filter_by(name=nm).first():
            b = Business(name=nm)
            db.add(b)
            db.flush()
            for key, label in [("report_sales","Generate Sales Report"), ("find_missing_receipts","Find Missing Receipts"), ("create_po","Create Purchase Order")]:
                db.add(Action(business_id=b.id, key=key, label=label, config_json=None))
    db.commit()

@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed(db)
    finally:
        db.close()

# --------- Helpers ---------
VENDOR_HINTS = {
    "fedex": "FedEx", "ups": "UPS", "usps": "USPS", "stripe": "Stripe",
    "square": "Square", "shopify": "Shopify", "divine": "Divine Spirits",
    "mizunara": "Mizunara Co.", "hauser": "Hauser Packaging"
}

def classify_from_name(name: str) -> str:
    n = name.lower()
    if "bol" in n or "bill of lading" in n: return "bol"
    if "invoice" in n: return "invoice"
    if "po_" in n or "purchase order" in n: return "po"
    if "estimate" in n or "quote" in n: return "estimate"
    if "receipt" in n or "rcpt" in n: return "receipt"
    return "other"

def fake_extract(text_or_name: str):
    lower = text_or_name.lower()
    vendor = None
    for k, v in VENDOR_HINTS.items():
        if k in lower:
            vendor = v; break
    if vendor is None:
        import re
        m = re.findall(r"[A-Za-z]{3,}", text_or_name)
        vendor = (m[0].capitalize() if m else "Unknown Vendor")
    total = round(random.uniform(12.0, 480.0), 2)
    tax = round(total * random.choice([0.0, 0.06, 0.07, 0.1]), 2)
    today = date.today().isoformat()
    ref_no = f"{vendor[:3].upper()}-{random.randint(10000,99999)}"
    return {"vendor": vendor, "date": today, "total": total, "tax": tax, "currency": "USD", "ref_no": ref_no, "confidence": round(random.uniform(0.75, 0.98), 2), "json": {"detected_fields": ["vendor","date","total","tax","ref_no"]}}

def write_row_to_excel(row: Dict[str, Any]):
    df_new = pd.DataFrame([row])
    if EXPORT_XLSX.exists():
        try:
            df_existing = pd.read_excel(EXPORT_XLSX)
            df_out = pd.concat([df_existing, df_new], ignore_index=True)
        except Exception:
            df_out = df_new
    else:
        df_out = df_new
    df_out.to_excel(EXPORT_XLSX, index=False)

def ai_extract(text: Optional[str]=None) -> Optional[dict]:
    if oaiclient is None or not text:
        return None
    schema = {
        "type": "object",
        "properties": {
            "doc_type": {"type": "string", "enum": ["receipt","invoice","bol","po","estimate","other"]},
            "vendor": {"type": "string"},
            "date": {"type": "string"},
            "total": {"type": "number"},
            "tax": {"type": "number"},
            "currency": {"type": "string"},
            "ref_no": {"type": "string"},
            "line_items": {
                "type": "array",
                "items": {
                    "type":"object",
                    "properties": {
                        "description":{"type":"string"},
                        "quantity":{"type":"number"},
                        "unit":{"type":"string"},
                        "unit_price":{"type":"number"},
                        "amount":{"type":"number"}
                    },
                    "required":["description"]
                }
            }
        },
        "required":["doc_type"]
    }
    prompt = f"Extract JSON per schema from this message. Omit fields that are not present. Text: {text}"
    try:
        resp = oaiclient.responses.create(
            model="gpt-4.1-mini",
            input=[{"role":"user","content":prompt}],
            response_format={"type":"json_schema","json_schema":{"name":"DocExtract","schema":schema,"strict":False}}
        )
        content = resp.output[0].content[0].text if hasattr(resp, "output") else ""
        data = json.loads(content) if content else None
        return data
    except Exception:
        return None

# --------- Routes ---------
@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    db = next(get_db())
    businesses = db.query(Business).order_by(Business.created_at.asc()).all()
    return templates.TemplateResponse("index.html", {"request": request, "businesses": businesses})

@app.get("/business/{bid}", response_class=HTMLResponse)
def chat(request: Request, bid: int):
    db = next(get_db())
    b = db.query(Business).get(bid)
    if not b:
        return RedirectResponse(url="/")
    messages = db.query(Message).filter_by(business_id=bid).order_by(Message.created_at.asc()).all()
    actions = db.query(Action).filter_by(business_id=bid).all()
    return templates.TemplateResponse("chat.html", {"request": request, "business": b, "messages": messages, "actions": actions})

@app.post("/business/{bid}/send")
async def send_message(request: Request, bid: int, text: str = Form(None), file: UploadFile = File(None)):
    db = next(get_db())
    b = db.query(Business).get(bid)
    if not b:
        return RedirectResponse(url="/")
    msg = Message(business_id=bid, sender="user", type="text" if file is None else "file", text=text or "")
    db.add(msg); db.flush()

    if file is not None:
        safe_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{file.filename.replace(' ', '_')}"
        dest = UPLOAD_DIR / safe_name
        with open(dest, "wb") as out:
            out.write(await file.read())
        dtype = classify_from_name(file.filename or "")
        doc = Document(business_id=bid, type=dtype, storage_path=str(dest), mime=file.content_type or "application/octet-stream", message_id=msg.id)
        db.add(doc); db.flush()
        ex = fake_extract(file.filename or "")
        ext = DocExtraction(document_id=doc.id, vendor=ex["vendor"], date=ex["date"], total=ex["total"], tax=ex["tax"], currency=ex["currency"], ref_no=ex["ref_no"], json=ex["json"], confidence=ex["confidence"])
        db.add(ext)
        write_row_to_excel({"business_id": bid, "doc_id": doc.id, "type": dtype, "vendor": ex["vendor"], "date": ex["date"], "total": ex["total"], "tax": ex["tax"], "currency": ex["currency"], "ref_no": ex["ref_no"], "source": "file", "created_at": datetime.utcnow().isoformat()})
        card = f"Parsed • Type: {dtype.capitalize()} • Vendor: {ex['vendor']} • Total: ${ex['total']:.2f} • Date: {ex['date']} • Ref: {ex['ref_no']}"
        sys = Message(business_id=bid, sender="system", type="system", text=card)
        db.add(sys)

    elif text:
        if text.strip().startswith("/"):
            sys = handle_command(db, bid, text.strip())
            db.add(sys)
        else:
            ex_ai = ai_extract(text)
            if ex_ai:
                dtype = ex_ai.get("doc_type","other")
                safe_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_note.txt"
                dest = UPLOAD_DIR / safe_name
                with open(dest, "w") as out:
                    out.write(text)
                doc = Document(business_id=bid, type=dtype, storage_path=str(dest), mime="text/plain", message_id=msg.id)
                db.add(doc); db.flush()
                ext = DocExtraction(document_id=doc.id, vendor=ex_ai.get("vendor"), date=ex_ai.get("date"), total=ex_ai.get("total"), tax=ex_ai.get("tax"), currency=ex_ai.get("currency"), ref_no=ex_ai.get("ref_no"), json=ex_ai, confidence=0.9)
                db.add(ext)
                write_row_to_excel({"business_id": bid, "doc_id": doc.id, "type": dtype, "vendor": ex_ai.get("vendor"), "date": ex_ai.get("date"), "total": ex_ai.get("total"), "tax": ex_ai.get("tax"), "currency": ex_ai.get("currency"), "ref_no": ex_ai.get("ref_no"), "source": "text", "created_at": datetime.utcnow().isoformat()})
                sys = Message(business_id=bid, sender="system", type="system", text=f"Parsed (AI) • Type: {dtype.capitalize()} • Vendor: {ex_ai.get('vendor')} • Total: {ex_ai.get('total')} • Date: {ex_ai.get('date')} • Ref: {ex_ai.get('ref_no')}")
                db.add(sys)
            else:
                ex = fake_extract(text)
                safe_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_note.txt"
                dest = UPLOAD_DIR / safe_name
                with open(dest, "w") as out:
                    out.write(text)
                dtype = "other"
                doc = Document(business_id=bid, type=dtype, storage_path=str(dest), mime="text/plain", message_id=msg.id)
                db.add(doc); db.flush()
                ext = DocExtraction(document_id=doc.id, vendor=ex["vendor"], date=ex["date"], total=ex["total"], tax=ex["tax"], currency=ex["currency"], ref_no=ex["ref_no"], json=ex["json"], confidence=ex["confidence"])
                db.add(ext)
                write_row_to_excel({"business_id": bid, "doc_id": doc.id, "type": dtype, "vendor": ex["vendor"], "date": ex["date"], "total": ex["total"], "tax": ex["tax"], "currency": ex["currency"], "ref_no": ex["ref_no"], "source": "text", "created_at": datetime.utcnow().isoformat()})
                sys = Message(business_id=bid, sender="system", type="system", text=f"Understood (demo). Vendor={ex['vendor']} total=${ex['total']:.2f}")
                db.add(sys)

    db.commit()
    return RedirectResponse(url=f"/business/{bid}", status_code=303)

def handle_command(db: Session, bid: int, cmd: str) -> Message:
    lower = cmd.lower()
    if lower.startswith("/report"):
        total = round(random.uniform(20000, 120000), 2)
        orders = random.randint(60, 500)
        tax = round(total * 0.04, 2)
        return Message(business_id=bid, sender="system", type="system", text=f"Sales Report • Total: ${total:,.2f} • Orders: {orders} • Est. tax: ${tax:,.2f} [Download CSV]")
    if "/find" in lower and "receipt" in lower:
        missing = random.randint(1, 6)
        items = ", ".join([f"{random.choice(['UPS','Fuel','Lunch','Hotel','Stripe Fee'])} {random.randint(1,28)}/09" for _ in range(missing)])
        return Message(business_id=bid, sender="system", type="system", text=f"Missing Receipts • {missing} items: {items}. Please upload or mark as non-reimbursable.")
    if "/create" in lower and "po" in lower:
        from reportlab.pdfgen import canvas
        from reportlab.lib.pagesizes import LETTER
        import time
        po_name = f"po_{int(time.time())}.pdf"
        path = UPLOAD_DIR / po_name
        c = canvas.Canvas(str(path), pagesize=LETTER)
        c.setTitle("Purchase Order")
        c.drawString(72, 720, "Purchase Order (Demo)")
        c.drawString(72, 700, f"Business ID: {bid}")
        c.drawString(72, 680, f"Command: {cmd}")
        c.drawString(72, 660, f"Date: {date.today().isoformat()}")
        c.showPage(); c.save()
        doc = Document(business_id=bid, type="po", storage_path=str(path), mime="application/pdf", message_id=None)
        db.add(doc); db.flush()
        return Message(business_id=bid, sender="system", type="system", text=f"PO Created • Saved as {po_name} [Open]")
    return Message(business_id=bid, sender="system", type="system", text=f"Unknown command: {cmd}")

@app.get("/download/{fname}")
def download(fname: str):
    fpath = UPLOAD_DIR / fname
    if not fpath.exists():
        return FileResponse(UPLOAD_DIR / fname)
    return FileResponse(fpath)

@app.get("/actions/{bid}", response_class=HTMLResponse)
def actions(request: Request, bid: int):
    db = next(get_db())
    b = db.query(Business).get(bid)
    if not b:
        return RedirectResponse(url="/")
    actions = db.query(Action).filter_by(business_id=bid).all()
    return templates.TemplateResponse("actions.html", {"request": request, "business": b, "actions": actions})

@app.post("/actions/{bid}/run/{key}")
def run_action(request: Request, bid: int, key: str):
    db = next(get_db())
    b = db.query(Business).get(bid)
    if not b:
        return RedirectResponse(url="/")
    sys_msg = handle_command(db, bid, f"/{key.replace('_',' ')}")
    db.add(sys_msg); db.commit()
    return RedirectResponse(url=f"/business/{bid}", status_code=303)

@app.get("/export/{bid}/xlsx")
def export_xlsx(bid: int):
    if not EXPORT_XLSX.exists():
        pd.DataFrame([]).to_excel(EXPORT_XLSX, index=False)
    import tempfile
    df = pd.read_excel(EXPORT_XLSX)
    dfb = df[df["business_id"] == bid] if "business_id" in df.columns else df
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
    dfb.to_excel(tmp.name, index=False)
    return FileResponse(tmp.name, filename=f"business_{bid}_export.xlsx")
