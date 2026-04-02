"""
MIS Data Extraction API - FastAPI Backend
"""
from fastapi import FastAPI, File, UploadFile, HTTPException, Query, Form
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Optional
import os
import uuid
import json
import shutil
import logging
from datetime import datetime

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

from extraction_engine import MISExtractor, ExcelParser
from learning_engine import get_learning_engine, LearningEngine
from field_schema import get_default_schema, get_fields_by_category
from ai_extractor import GeminiExtractor, get_gemini_extractor
from models import (
    ExtractionResult, ConfirmFieldRequest, ExportRequest,
    ExportResponse, StartupMappings, FieldMapping
)

logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="MIS Data Extraction API",
    description="Extract financial data from MIS Excel reports with AI-powered field detection and human-in-the-loop learning",
    version="1.0.0"
)

# CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

class NoCacheMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

app.add_middleware(NoCacheMiddleware)

# Configuration
UPLOAD_DIR = "uploads"
MAPPINGS_DIR = "mappings"

# Ensure directories exist
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(MAPPINGS_DIR, exist_ok=True)

# In-memory storage for uploaded files and extraction results
uploaded_files = {}  # file_id -> {filename, filepath, uploaded_at, startup_id}
extraction_results = {}  # file_id -> ExtractionResult

# Initialize components
# AI extractor (uses GEMINI_API_KEY from .env)
ai_extractor = get_gemini_extractor()
extractor = MISExtractor()
learning_engine = get_learning_engine(MAPPINGS_DIR)


# =============================================
# File Upload Endpoints
# =============================================

@app.post("/api/upload")
async def upload_file(
    file: UploadFile = File(...),
    startup_id: Optional[str] = Form(None),
    startup_name: Optional[str] = Form(None)
):
    """
    Upload an Excel file for extraction.
    Optionally specify a startup ID/name for learned mappings.
    """
    # Validate file type
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(400, "Only Excel files (.xlsx, .xls) are supported")
    
    # Generate file ID
    file_id = str(uuid.uuid4())[:8]
    
    # Save file
    filepath = os.path.join(UPLOAD_DIR, f"{file_id}_{file.filename}")
    with open(filepath, 'wb') as f:
        shutil.copyfileobj(file.file, f)
    
    # Try to auto-detect startup from filename
    if not startup_id:
        startup_id = learning_engine.find_startup_by_filename(file.filename)
    
    # Analyze file
    try:
        parser = ExcelParser(filepath)
        analysis = parser.analyze_file()
        parser.close()
    except Exception as e:
        raise HTTPException(500, f"Error analyzing file: {str(e)}")
    
    # Store file info
    uploaded_files[file_id] = {
        "file_id": file_id,
        "filename": file.filename,
        "filepath": filepath,
        "uploaded_at": datetime.now().isoformat(),
        "startup_id": startup_id,
        "startup_name": startup_name
    }
    
    return {
        "file_id": file_id,
        "filename": file.filename,
        "startup_id": startup_id,
        "startup_detected": startup_id is not None,
        "total_sheets": analysis.total_sheets,
        "sheets": [
            {
                "name": s.name,
                "rows": s.rows,
                "columns": s.columns,
                "has_financial_data": s.has_financial_data,
                "detected_fields": s.detected_fields
            }
            for s in analysis.sheets
        ],
        "recommended_sheets": analysis.recommended_sheets,
        "message": "File uploaded successfully"
    }


@app.get("/api/files")
async def list_uploaded_files():
    """List all uploaded files."""
    return list(uploaded_files.values())


@app.get("/api/files/{file_id}")
async def get_file_info(file_id: str):
    """Get info about a specific uploaded file."""
    if file_id not in uploaded_files:
        raise HTTPException(404, "File not found")
    return uploaded_files[file_id]


@app.get("/api/files/{file_id}/sheet-data")
async def get_sheet_data(
    file_id: str,
    sheet: Optional[str] = None,
    max_rows: int = Query(500, le=1000),
    max_cols: int = Query(20, le=50)
):
    """
    Get raw cell data from an uploaded Excel file for the interactive cell selector.
    Returns a 2D array of cell values with column letters and row numbers.
    """
    if file_id not in uploaded_files:
        raise HTTPException(404, "File not found")
    
    filepath = uploaded_files[file_id]["filepath"]
    
    try:
        from openpyxl.utils import get_column_letter
        import openpyxl
        
        # Don't use read_only=True — it can report wrong max_row for some files
        wb = openpyxl.load_workbook(filepath, data_only=True)
        sheet_names = wb.sheetnames
        
        # Use specified sheet or default to first
        target_sheet = sheet if sheet and sheet in sheet_names else sheet_names[0]
        ws = wb[target_sheet]
        
        # Read cell data
        rows_data = []
        col_letters = []
        
        # Determine actual dimensions
        actual_max_row = min(ws.max_row or 1, max_rows)
        actual_max_col = min(ws.max_column or 1, max_cols)
        
        # Generate column letters
        for c in range(1, actual_max_col + 1):
            col_letters.append(get_column_letter(c))
        
        # Read rows
        from datetime import datetime as dt
        for row_idx in range(1, actual_max_row + 1):
            row_data = []
            for col_idx in range(1, actual_max_col + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                val = cell.value
                if val is None:
                    row_data.append("")
                elif isinstance(val, dt):
                    # Format dates nicely (e.g., "Apr-2024" instead of "2024-04-01 00:00:00")
                    row_data.append(val.strftime("%b-%Y"))
                elif isinstance(val, (int, float)):
                    # Round floats to 2 decimal places to avoid long precision
                    if isinstance(val, float):
                        # If it's close to an integer, show as integer
                        if val == int(val):
                            row_data.append(int(val))
                        else:
                            row_data.append(round(val, 2))
                    else:
                        row_data.append(val)
                else:
                    # Convert to safe string
                    try:
                        s = str(val)
                        s = ''.join(c if 32 <= ord(c) < 127 else ' ' for c in s)
                        row_data.append(s[:200])
                    except:
                        row_data.append("[?]")
            rows_data.append(row_data)
        
        wb.close()
        
        return {
            "file_id": file_id,
            "sheet": target_sheet,
            "sheets": sheet_names,
            "columns": col_letters,
            "total_rows": actual_max_row,
            "total_cols": actual_max_col,
            "rows": rows_data
        }
    
    except Exception as e:
        raise HTTPException(500, f"Error reading sheet data: {str(e)}")


# =============================================
# Extraction Endpoints
# =============================================

@app.post("/api/extract/{file_id}")
async def extract_data(
    file_id: str,
    startup_id: Optional[str] = None,
    fields: Optional[str] = None,  # Comma-separated field names
    sheets: Optional[str] = None,  # Comma-separated sheet names
    use_saved_mappings: bool = True
):
    """
    Extract MIS data from an uploaded file.
    
    - Fields and sheets can be specified to limit extraction scope
    - If startup_id provided, loads saved mappings for that startup
    """
    if file_id not in uploaded_files:
        raise HTTPException(404, "File not found. Please upload first.")
    
    file_info = uploaded_files[file_id]
    filepath = file_info["filepath"]
    
    # Use startup ID from file upload if not specified
    if not startup_id:
        startup_id = file_info.get("startup_id")
    
    # Load saved mappings if available
    saved_mappings = None
    if startup_id and use_saved_mappings:
        saved_mappings = learning_engine.get_mappings_for_extraction(startup_id)
    
    # Parse optional filters
    fields_to_extract = fields.split(",") if fields else None
    sheets_to_scan = sheets.split(",") if sheets else None
    
    # Run extraction
    try:
        ai_used = False
        
        # Try AI extraction first (if Gemini is available)
        if ai_extractor.is_available():
            logger.info(f"Attempting AI extraction for file {file_id}...")
            ai_fields = ai_extractor.extract_from_file(
                filepath=filepath,
                sheets_to_scan=sheets_to_scan,
                fields_to_extract=fields_to_extract
            )
            
            if ai_fields:
                ai_used = True
                logger.info(f"AI extracted {len(ai_fields)} fields")
                
                # Build result from AI fields
                from models import ExtractionStatus
                result = ExtractionResult(
                    file_id=file_id,
                    filename=file_info["filename"],
                    startup_id=startup_id,
                    status=ExtractionStatus.COMPLETED
                )
                result.fields_extracted = ai_fields
                
                # Track sheets processed
                sheets_seen = set()
                for f in ai_fields:
                    sheets_seen.add(f.label_location.sheet)
                result.sheets_processed = list(sheets_seen)
                
                # Also run rule-based to fill any gaps
                rule_result = extractor.extract(
                    filepath=filepath,
                    startup_id=startup_id,
                    saved_mappings=saved_mappings,
                    fields_to_extract=fields_to_extract,
                    sheets_to_scan=sheets_to_scan
                )
                
                # Add rule-based fields not found by AI
                ai_field_names = {f.field_name for f in ai_fields}
                for f in rule_result.fields_extracted:
                    if f.field_name not in ai_field_names:
                        result.fields_extracted.append(f)
                
                # Merge sheets processed
                for s in rule_result.sheets_processed:
                    if s not in result.sheets_processed:
                        result.sheets_processed.append(s)
        
        # Fallback: rule-based only
        if not ai_used:
            result = extractor.extract(
                filepath=filepath,
                startup_id=startup_id,
                saved_mappings=saved_mappings,
                fields_to_extract=fields_to_extract,
                sheets_to_scan=sheets_to_scan
            )
        
        # Apply saved mappings as confirmed (override AI/rule results)
        if saved_mappings:
            for f in result.fields_extracted:
                mapping = saved_mappings.get(f.field_name)
                if mapping and mapping.get('sheet') == f.label_location.sheet:
                    f.is_confirmed = True
                    f.confidence = 1.0
        
        # Store result
        extraction_results[file_id] = result
        
        # Format response
        return {
            "file_id": file_id,
            "filename": file_info["filename"],
            "startup_id": startup_id,
            "status": result.status.value,
            "sheets_processed": result.sheets_processed,
            "total_fields_extracted": len(result.fields_extracted),
            "used_saved_mappings": bool(saved_mappings),
            "ai_powered": ai_used,
            "fields": [
                {
                    "field_name": f.field_name,
                    "category": f.category,
                    "label_found": f.label_found,
                    "location": str(f.label_location),
                    "sheet": f.label_location.sheet,
                    "row": f.label_location.row,
                    "column": f.label_location.column,
                    "confidence": round(f.confidence, 2),
                    "confidence_level": f.confidence_level.value,
                    "is_confirmed": f.is_confirmed,
                    "values": [
                        {
                            "period": v.period,
                            "value": v.value,
                            "location": str(v.location) if v.location else None
                        }
                        for v in f.values[:12]  # Limit to 12 periods
                    ],
                    "latest_value": f.latest_value
                }
                for f in result.fields_extracted
            ],
            "warnings": result.warnings,
            "errors": result.errors
        }
    
    except Exception as e:
        raise HTTPException(500, f"Extraction failed: {str(e)}")


@app.get("/api/extract/{file_id}/results")
async def get_extraction_results(file_id: str):
    """Get the cached extraction results for a file."""
    if file_id not in extraction_results:
        raise HTTPException(404, "No extraction results found. Run extraction first.")
    
    return extraction_results[file_id].model_dump(mode='json')


# =============================================
# Feedback/Learning Endpoints
# =============================================

@app.post("/api/feedback/confirm")
async def confirm_field_mapping(
    file_id: str = Form(...),
    field_name: str = Form(...),
    startup_id: str = Form(...),
    startup_name: Optional[str] = Form(None),
    sheet: str = Form(...),
    row: int = Form(...),
    label_column: str = Form(...),
    value_columns: str = Form(""),  # Comma-separated
    label_text: str = Form("")
):
    """
    Confirm that an extracted field mapping is correct.
    This saves the mapping for future extractions.
    """
    value_cols = [c.strip() for c in value_columns.split(",") if c.strip()]
    
    mapping = learning_engine.confirm_field(
        startup_id=startup_id,
        field_name=field_name,
        sheet=sheet,
        row=row,
        label_column=label_column,
        value_columns=value_cols,
        label_text=label_text,
        startup_name=startup_name
    )
    
    # Update extraction result if exists
    if file_id in extraction_results:
        for f in extraction_results[file_id].fields_extracted:
            if f.field_name == field_name:
                f.is_confirmed = True
                f.confirmed_at = datetime.now()
    
    # Add file pattern for auto-detection
    if file_id in uploaded_files:
        filename = uploaded_files[file_id]["filename"]
        # Create a pattern from filename
        base_name = os.path.splitext(filename)[0]
        # Replace numbers/dates with wildcards
        import re
        pattern = re.sub(r'\d+', '*', base_name) + "*.xlsx"
        learning_engine.add_file_pattern(startup_id, pattern)
    
    return {
        "success": True,
        "message": f"Confirmed mapping for '{field_name}'",
        "mapping": mapping.model_dump(mode='json')
    }


@app.post("/api/feedback/reject")
async def reject_field_mapping(
    file_id: str = Form(...),
    field_name: str = Form(...),
    startup_id: str = Form(...),
    correct_sheet: Optional[str] = Form(None),
    correct_row: Optional[int] = Form(None),
    correct_label_column: Optional[str] = Form(None),
    correct_value_columns: Optional[str] = Form(None),
    correct_label_text: Optional[str] = Form(None)
):
    """
    Reject an incorrect field mapping.
    Optionally provide the correct location.
    """
    value_cols = None
    if correct_value_columns:
        value_cols = [c.strip() for c in correct_value_columns.split(",") if c.strip()]
    
    mapping = learning_engine.reject_field(
        startup_id=startup_id,
        field_name=field_name,
        correct_sheet=correct_sheet,
        correct_row=correct_row,
        correct_label_column=correct_label_column,
        correct_value_columns=value_cols,
        correct_label_text=correct_label_text
    )
    
    return {
        "success": True,
        "message": f"Rejected mapping for '{field_name}'",
        "corrected": correct_sheet is not None
    }


@app.post("/api/feedback/unconfirm")
async def unconfirm_field_mapping(
    field_name: str = Form(...),
    startup_id: str = Form(...)
):
    """
    Remove a saved field mapping (undo a mistaken confirm).
    The field will be re-detected fresh on next extraction.
    """
    removed = learning_engine.remove_field_mapping(startup_id, field_name)
    
    if removed:
        return {
            "success": True,
            "message": f"Removed saved mapping for '{field_name}'. It will be re-detected on next extraction."
        }
    else:
        return {
            "success": False,
            "message": f"No saved mapping found for '{field_name}' in startup '{startup_id}'"
        }


@app.get("/api/startups")
async def list_startups():
    """List all startups with saved mappings."""
    startup_ids = learning_engine.list_startups()
    startups = []
    
    for sid in startup_ids:
        stats = learning_engine.get_mapping_stats(sid)
        startups.append(stats)
    
    return startups


@app.get("/api/startups/{startup_id}/mappings")
async def get_startup_mappings(startup_id: str):
    """Get all saved mappings for a startup."""
    mappings = learning_engine.get_startup_mappings(startup_id)
    if not mappings:
        raise HTTPException(404, "Startup not found")
    
    return mappings.model_dump(mode='json')


# =============================================
# Export Endpoints
# =============================================

@app.get("/api/export/{file_id}")
async def export_data(
    file_id: str,
    format: str = Query("json", enum=["json", "csv"]),
    fields: Optional[str] = None
):
    """
    Export extracted data in various formats.
    """
    if file_id not in extraction_results:
        raise HTTPException(404, "No extraction results found. Run extraction first.")
    
    result = extraction_results[file_id]
    
    # Filter fields if specified
    field_names = fields.split(",") if fields else None
    extracted_fields = result.fields_extracted
    if field_names:
        extracted_fields = [f for f in extracted_fields if f.field_name in field_names]
    
    if format == "json":
        export_data = {
            "file_id": file_id,
            "filename": result.filename,
            "extracted_at": result.extracted_at.isoformat(),
            "fields": {}
        }
        
        for f in extracted_fields:
            export_data["fields"][f.field_name] = {
                "category": f.category,
                "values": {v.period: v.value for v in f.values}
            }
        
        return JSONResponse(content=export_data)
    
    elif format == "csv":
        # Build CSV content
        import io
        import csv
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Header row
        if extracted_fields:
            periods = [v.period for v in extracted_fields[0].values]
            writer.writerow(["Field Name", "Category"] + periods)
            
            for f in extracted_fields:
                row = [f.field_name, f.category]
                row.extend([v.value for v in f.values])
                writer.writerow(row)
        
        csv_content = output.getvalue()
        
        return JSONResponse(content={
            "format": "csv",
            "filename": f"{file_id}_export.csv",
            "content": csv_content
        })


# =============================================
# Schema Endpoints
# =============================================

@app.get("/api/schema")
async def get_field_schema():
    """Get the default field schema with all extractable fields."""
    schema = get_default_schema()
    return {
        "total_fields": len(schema.fields),
        "time_granularity": schema.time_granularity,
        "categories": list(set(f.category for f in schema.fields)),
        "fields": [
            {
                "name": f.name,
                "aliases": f.aliases,
                "type": f.type,
                "category": f.category,
                "priority": f.priority
            }
            for f in schema.fields
        ]
    }


@app.get("/api/schema/{category}")
async def get_fields_by_cat(category: str):
    """Get all fields in a specific category."""
    fields = get_fields_by_category(category)
    if not fields:
        raise HTTPException(404, f"Category '{category}' not found")
    
    return {
        "category": category,
        "fields": [
            {
                "name": f.name,
                "aliases": f.aliases,
                "type": f.type,
                "priority": f.priority
            }
            for f in fields
        ]
    }


# =============================================
# Stats Endpoints
# =============================================

@app.get("/api/stats")
async def get_global_stats():
    """Get global statistics about the system."""
    learning_stats = learning_engine.get_global_stats()
    
    return {
        "uploaded_files": len(uploaded_files),
        "extractions_completed": len(extraction_results),
        **learning_stats
    }


# =============================================
# AI Settings Endpoints
# =============================================

@app.get("/api/ai/status")
async def get_ai_status():
    """Check if AI extraction is available."""
    return {
        "available": ai_extractor.is_available(),
        "has_key": bool(ai_extractor.api_key),
    }


@app.post("/api/ai/key")
async def set_api_key(api_key: str = Form(...)):
    """Set the Gemini API key at runtime."""
    global ai_extractor
    ai_extractor = get_gemini_extractor(api_key)
    
    # Also write to .env for persistence
    env_path = os.path.join(os.path.dirname(__file__), '.env')
    lines = []
    found = False
    if os.path.exists(env_path):
        with open(env_path, 'r') as f:
            for line in f:
                if line.strip().startswith('GEMINI_API_KEY'):
                    lines.append(f'GEMINI_API_KEY={api_key}\n')
                    found = True
                else:
                    lines.append(line)
    if not found:
        lines.append(f'GEMINI_API_KEY={api_key}\n')
    
    with open(env_path, 'w') as f:
        f.writelines(lines)
    
    return {
        "success": True,
        "available": ai_extractor.is_available(),
    }


# =============================================
# Static Files & Health Check
# =============================================

@app.get("/")
async def root():
    """Serve the main dashboard."""
    return FileResponse("static/index.html")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
