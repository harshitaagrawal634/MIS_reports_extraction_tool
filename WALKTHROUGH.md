# MIS Data Extraction System — Technical Walkthrough

> **Purpose**: Automate extraction of financial metrics from diverse Excel MIS reports across 40+ startups, eliminating manual data entry and powering internal dashboards.

---

## 1. Problem Statement

The firm currently receives MIS Excel reports from portfolio startups each month. Every startup uses a **different format** — different sheet names, row layouts, label naming conventions. Manually finding and copying fields like Revenue, EBITDA, and Cash Flow from each file is slow, error-prone, and doesn't scale.

**This system automates the process.**

---

## 2. How It Works

```
  ┌──────────────────┐
  │  Upload Excel    │
  │  MIS Report      │
  └────────┬─────────┘
           │
           ▼
  ┌──────────────────┐     ┌──────────────────┐
  │  AI Extraction   │────▶│  Rule-Based      │
  │  (Gemini Flash)  │     │  Fallback        │
  └────────┬─────────┘     └────────┬─────────┘
           │                        │
           ▼                        ▼
  ┌──────────────────────────────────────────┐
  │  Results Dashboard                       │
  │  28 financial fields with confidence %   │
  │  Exact cell locations shown              │
  └────────────────┬─────────────────────────┘
                   │
                   ▼
  ┌──────────────────────────────────────────┐
  │  Human Review                            │
  │  ✓ Confirm correct → saves mapping       │
  │  ✗ Reject wrong → click correct cell     │
  │  ↩ Undo mistake → removes saved mapping  │
  └────────────────┬─────────────────────────┘
                   │
                   ▼
  ┌──────────────────────────────────────────┐
  │  Learning Engine                         │
  │  Mappings saved per startup              │
  │  Next upload → instant & accurate        │
  └──────────────────────────────────────────┘
```

### Key Differentiator: It Learns

After reviewing results for a startup once, the system **remembers** which cell had "Revenue" and which had "EBITDA". Next month's report from the same startup is extracted **instantly and correctly** — no review needed.

---

## 3. Features At a Glance

| Feature | Description |
|---------|-------------|
| **28 Financial Fields** | Revenue, Gross Profit, EBITDA, Net Profit, Expenses, Cash Flow, Assets, Liabilities |
| **Smart Detection** | Matches 100+ label aliases (e.g., "Revenue from Operations" → Net Revenue) |
| **AI-Powered** | Gemini 2.0 Flash for intelligent field identification |
| **Confidence Scores** | Each field shows how confident the system is (🟢 High / 🟠 Medium / 🔴 Low) |
| **Cell References** | Shows exact cell location (e.g., P&LAc!B3) for verification |
| **Interactive Correction** | Click wrong fields → visual spreadsheet → click the correct cell |
| **Learning Engine** | Stores confirmed mappings per startup for future use |
| **Undo Confirm** | Mistakenly confirmed? Click ↩ to remove and re-detect |
| **Export** | JSON and CSV export for integration with other systems |
| **Month & Field Views** | Toggle between time-series and field-by-field views |

---

## 4. Architecture Overview

### Project Structure (Clean)

```
MIS reports extraction/
├── main.py                 # FastAPI backend (API endpoints, server)
├── extraction_engine.py    # Core rule-based extraction logic
├── ai_extractor.py         # Gemini AI extraction module
├── learning_engine.py      # Feedback storage & learning system
├── field_schema.py         # 28 field definitions with aliases
├── models.py               # Data models (Pydantic)
├── requirements.txt        # Python dependencies
├── .env                    # API keys (git-ignored)
├── static/
│   ├── index.html          # Web dashboard
│   ├── styles.css          # Dark-themed modern UI
│   ├── app.js              # Frontend logic
│   └── logo.png            # App branding
├── mappings/               # Learned mappings per startup (JSON)
├── uploads/                # Temporary uploaded files
└── sample_excels/          # 4 sample MIS files for testing
```

### Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python 3.12, FastAPI 0.109+, Uvicorn 0.27+ |
| **AI** | Google Gemini 2.0 Flash API |
| **Excel Parsing** | openpyxl |
| **Frontend** | Vanilla HTML/CSS/JS (no framework/Node.js needed) |
| **Storage** | File-based JSON (easy to migrate to PostgreSQL) |

---

## 5. Running the System

### Prerequisites
```powershell
pip install -r requirements.txt
```

### Start the Server
```powershell
cd "C:\Users\username\Documents\MIS reports extraction"
py -3 main.py
```

### Open Dashboard
Navigate to **http://localhost:8000** in your browser.

### AI Setup (Optional)
1. Get a free API key from [Google AI Studio](https://aistudio.google.com/apikey)
2. Enter it in the AI Configuration section on the dashboard
3. AI extraction will activate automatically

---

## 6. Extraction Pipeline (Technical Detail)

### Step 1: Upload & Analyze
- User uploads an Excel file and selects a startup identifier
- System analyzes all sheets, detects which contain financial data
- User selects sheets to scan (e.g., P&L, Balance Sheet)

### Step 2: Extraction (Two Engines)

**AI Engine (Primary)** — When Gemini API is available:
- Converts sheet data to text format
- Sends to Gemini with structured prompt listing 28 target fields
- Parses AI's JSON response into field detections
- Circuit breaker: if quota exhausted, instantly falls back

**Rule-Based Engine (Fallback)** — Always available:
- Scans each cell in label columns (A-J) for text matches
- Uses 100+ aliases per field (e.g., "Net Revenue" matches "Revenue from Operations", "Total Revenue", "Net Sales", etc.)
- Calculates confidence score based on match quality
- Extracts numeric values from adjacent columns

### Step 3: Merge & Display
- AI results take priority (if available)
- Rule-based fills any gaps AI missed
- Saved mappings from previous confirmations are applied (confidence → 100%)
- Results shown in dashboard with confidence badges

### Step 4: Human Review
- **✓ Confirm**: Saves the mapping (sheet, row, column) for future use
- **✗ Reject**: Opens interactive spreadsheet to click the correct cell
- **↩ Undo**: Removes a mistakenly confirmed mapping

### Step 5: Learning
- Confirmed mappings stored as JSON in `mappings/{startup}.json`
- Next extraction for same startup uses saved mappings first
- Confidence of saved mappings = 100% (user-verified)

---

## 7. Financial Fields Extracted

| Category | Fields |
|----------|--------|
| **Income** | Net Revenue, MRP Sales, Other Income |
| **Profit** | Gross Profit, EBITDA, EBITDA %, Net Profit, Gross Margin % |
| **Expense** | Total Expenses, Direct Expenses, Employee Cost, Marketing Expenses, Rent, Other Expenses |
| **Cash Flow** | Operating Cash Flow, Investing Cash Flow, Financing Cash Flow, Net Cash Flow |
| **Assets** | Total Assets, Current Assets, Cash & Equivalents, Inventory, Trade Receivables |
| **Liabilities** | Total Liabilities, Current Liabilities, Trade Payables, Total Debt |

Each field has **multiple aliases** to handle naming variations across startups.

---

## 8. API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/upload` | POST | Upload Excel file |
| `/api/extract/{file_id}` | POST | Run extraction |
| `/api/feedback/confirm` | POST | Confirm a field mapping |
| `/api/feedback/reject` | POST | Reject and correct a mapping |
| `/api/feedback/unconfirm` | POST | Undo a confirmed mapping |
| `/api/export/{file_id}` | GET | Export data (JSON/CSV) |
| `/api/ai/status` | GET | Check AI availability |
| `/api/ai/key` | POST | Set Gemini API key |
| `/api/startups` | GET | List startups with mappings |
| `/api/schema` | GET | Get field definitions |
| `/health` | GET | Health check |

---

## 9. Integration Path (Internal App)

To integrate into the existing internal FastAPI platform:

1. **Copy core modules**: `extraction_engine.py`, `ai_extractor.py`, `learning_engine.py`, `field_schema.py`, `models.py`
2. **Mount routes**: Use FastAPI's `APIRouter` to add endpoints under `/mis/`
3. **Replace file storage**: Swap JSON-based mappings for PostgreSQL
4. **Connect to dashboard**: Feed extracted data into existing financial dashboards

---

## 10. Tested With

| Startup | Sheets Used | Fields Found | Notes |
|---------|-------------|-------------|-------|
| Startup B | P&LAc, BS | 19 | P&L and Balance Sheet |
| Startup A | MIS NEW | 15+ | Single consolidated sheet |
| BBK | Multiple | 20+ | Complex multi-sheet layout |
| Snitch | Multiple | 18+ | Fashion/retail format |

---

## 11. Dependencies

```
fastapi>=0.104.0
uvicorn>=0.24.0
openpyxl>=3.1.2
pydantic>=2.5.0
python-multipart>=0.0.6
google-generativeai>=0.3.0
python-dotenv>=1.0.0
```

---

## 12. Tips for Best Results

1. **Select the right sheets** — Choose only P&L and Balance Sheet tabs, not summary or chart sheets
2. **Confirm 5-10 fields** on first upload for each startup — system remembers them
3. **Use Reject + Click** for wrong detections — the interactive cell selector makes corrections easy
4. **Export as CSV** for quick integration with Excel or Google Sheets
5. **AI works best** with a valid Gemini API key — free tier allows ~1500 requests/day
