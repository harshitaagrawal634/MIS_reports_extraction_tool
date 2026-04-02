MIS Data Extraction Engine

We have built an intelligent system that automatically extracts financial metrics from Excel MIS reports received from portfolio startups. Instead of manually searching for fields like Revenue, EBITDA, and Cash Flow across diverse Excel formats, the system reads the file, identifies the correct cells, and extracts the data — with no human effort after initial setup.

A web-based tool where an analyst can:

1. Upload a startup's MIS Excel file
2. Click Extract — the system automatically finds all 28 financial fields
3. Review results (each field shows the exact cell location and confidence score)
4. Confirm or correct any misidentified fields
5. Export clean data as JSON or CSV for dashboard integration

When an analyst confirms a mapping (e.g., "Yes, EBITDA is in cell B25 of the P&L sheet"), the system remembers it. Next month, when the same startup's MIS comes in, extraction is instant and automatic — no review needed.

How It Works — End to End

    ┌─────────────────────────────────────────────┐
    │           ANALYST UPLOADS EXCEL FILE         │
    │         Selects startup name + sheets        │
    └─────────────────┬───────────────────────────┘
                      │
                      ▼
    ┌─────────────────────────────────────────────┐
    │          EXTRACTION ENGINE RUNS              │
    │                                              │
    │  1. AI Engine (Google Gemini 2.0 Flash)      │
    │     → Reads the sheet, understands context   │
    │     → Identifies fields intelligently        │
    │                                              │
    │  2. Rule-Based Engine (Fallback)             │
    │     → Scans cells for 100+ keyword aliases   │
    │     → Matches "Revenue from Operations"      │
    │       → to canonical "Net Revenue"           │
    │                                              │
    │  3. Saved Mappings (Learned from feedback)   │
    │     → Uses previously confirmed locations    │
    │     → Instant, 100% accurate                 │
    └─────────────────┬───────────────────────────┘
                      │
                      ▼
    ┌─────────────────────────────────────────────┐
    │           RESULTS DASHBOARD                  │
    │                                              │
    │  Shows all fields with:                   │
    │  • Exact cell reference (e.g., P&LAc!B3)     │
    │  • Confidence score (High/Medium/Low)        │
    │  • Extracted value (₹134.04 Cr)              │
    │  • Time-series data (monthly values)         │
    └─────────────────┬───────────────────────────┘
                      │
                      ▼
    ┌─────────────────────────────────────────────┐
    │          ANALYST REVIEWS & CONFIRMS          │
    │                                              │
    │  ✓ Confirm correct → Saves for next time     │
    │  ✗ Wrong? → Click correct cell visually      │
    │  ↩ Undo? → Remove mistaken confirmation      │
    └─────────────────┬───────────────────────────┘
                      │
                      ▼
    ┌─────────────────────────────────────────────┐
    │         EXPORT CLEAN DATA                    │
    │     JSON / CSV for dashboard integration     │
    └─────────────────────────────────────────────┘

---

Financial Fields Extracted

Income - Net Revenue, MRP Sales, Other Income
Profitability - Gross Profit, EBITDA, EBITDA %, Net Profit, Gross Margin % 
Expenses - Total Expenses, Direct Expenses, Employee Cost, Marketing, Rent, Other Expenses 
Cash Flow- Operating CF, Investing CF, Financing CF, Net Cash Flow 
Assets- Total Assets, Current Assets, Cash & Equivalents, Inventory, Trade Receivables 
Liabilities - Total Liabilities, Current Liabilities, Trade Payables, Total Debt 

Each field is matched against aliases to handle naming variations across startups.


## Technology Stack

### Backend (Server-Side Logic)
Python 3.12 
FastAPI 0.109+ Web framework serving the API — handles file uploads, extraction requests, and data export
Uvicorn 0.27+ ASGI server that runs the FastAPI application
openpyxl 3.1+ Reads and parses Excel (.xlsx) files — extracts cell values, sheet names, and structure 
Pydantic 2.5+ Data validation ensures all extracted data follows consistent models
python-dotenv 1.0+ Manages API keys securely via environment variables
Google Gemini 2.0 Flash - AI model that understands Excel content in context — identifies financial fields even when labels are non-standard. Used as the primary extraction engine.
google-generativeai SDK Python library to communicate with Google's Gemini API

### Frontend (User Interface)

HTML5
CSS3
Vanilla JavaScript (No Framework / No Node.js required)

### Storage
JSON files - Stores learned mappings per startup (e.g., `mappings/startup_b.json`) — lightweight, human-readable, easy to migrate to a database later
File system - Temporary storage for uploaded Excel files 

┌──────────────────────────────────────────────────────────┐
│                    USER'S BROWSER                        │
│                                                          │
│  index.html ─── styles.css ─── app.js                    │
│  (Dashboard)    (Dark theme)   (Upload, Extract, Review) │
└──────────────────────┬───────────────────────────────────┘
                       │  HTTP Requests (REST API)
                       ▼
┌──────────────────────────────────────────────────────────┐
│                 FASTAPI SERVER (main.py)                  │
│                                                          │
│  /api/upload          → Receives Excel file              │
│  /api/extract/{id}    → Triggers extraction pipeline     │
│  /api/feedback/*      → Saves confirm/reject/undo        │
│  /api/export/{id}     → Returns JSON or CSV              │
│  /api/ai/*            → AI status and key management     │
└───┬──────────────┬──────────────┬────────────────────────┘
    │              │              │
    ▼              ▼              ▼
┌────────┐  ┌───────────┐  ┌──────────────┐
│ AI     │  │ Rule-Based│  │ Learning     │
│Extract │  │ Extract   │  │ Engine       │
│        │  │           │  │              │
│Gemini  │  │Keyword    │  │Saves/loads   │
│2.0     │  │matching   │  │confirmed     │
│Flash   │  │+ aliases  │  │mappings      │
│API     │  │           │  │per startup   │
└────────┘  └───────────┘  └──────────────┘
ai_extractor extraction_  learning_engine
.py          engine.py     .py

Supporting modules:
• field_schema.py  → Defines all 28 fields + aliases
• models.py        → Data structures (Pydantic models)


## Extraction Accuracy & Confidence System

The system uses a three-tier confidence scoring:

High| 90–100% | Exact keyword match or user-confirmed mapping | None — auto-trusted |
Medium| 60–89% | Partial match (e.g., "Total Revenue" for "Net Revenue") | Quick review recommended |
Low| Below 60% | Fuzzy match — might be wrong | Manual verification needed |

User-confirmed mappings always score 100% and are reused in future extractions.


## Sample Workflow

1. Upload `Startup B MIS -Example.xlsx`
2. Select sheets: P&LAc (Profit & Loss) and BS (Balance Sheet)
3. Click Extract Data
4. System finds 19 fields:
   - Net Revenue → "Total Revenue" at P&LAc!B3 (81% confidence)
   - EBITDA → "EBITDA" at P&LAc!B71 (confirmed)
   - Total Assets → "Total Assets" at BS!A15 (88% confidence)
5. Analyst confirms correct fields, corrects 2 wrong ones
6. Export to CSV → feed into internal dashboard

Next Month's Startup B Report

1. Upload new file
2. Click Extract Data
3. All 19 fields found instantly using saved mappings — 100% confidence
4. Export immediately — < 30 seconds total

## Deployment

### Current Setup (Standalone)

```
py -3 main.py
→ Open http://localhost:8000
```

Runs locally on any Windows/Mac/Linux machine with Python 3.12+.

### Future: Integration with Internal Platform

The extraction modules (`extraction_engine.py`, `ai_extractor.py`, `learning_engine.py`, `field_schema.py`, `models.py`) are modular and self-contained. They can be:

1. Imported directly into the existing internal FastAPI backend
2. Connected to PostgreSQL instead of JSON files for enterprise-grade storage
3. Exposed as a microservice with its own API if preferred
