"""
Pydantic models for the MIS Extraction System.
"""
from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum


class ExtractionStatus(str, Enum):
    """Status of an extraction."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ConfidenceLevel(str, Enum):
    """Confidence level of extracted data."""
    HIGH = "high"      # > 0.9 - Exact match or user confirmed
    MEDIUM = "medium"  # 0.6 - 0.9 - Partial match
    LOW = "low"        # < 0.6 - Fuzzy match


class CellLocation(BaseModel):
    """Location of a cell in an Excel file."""
    sheet: str
    row: int
    column: str  # Excel column letter (A, B, C, etc.)
    column_index: int  # 1-indexed column number
    
    @property
    def cell_reference(self) -> str:
        """Return Excel-style cell reference like 'A1'."""
        return f"{self.column}{self.row}"
    
    def __str__(self) -> str:
        return f"{self.sheet}!{self.cell_reference}"


class ExtractedValue(BaseModel):
    """A single extracted value with its location and confidence."""
    field_name: str  # Canonical field name (e.g., "Net Revenue")
    value: Optional[Any] = None  # The extracted numeric value
    raw_value: Optional[str] = None  # Original value as string
    label_found: str  # The actual label text that matched
    location: CellLocation  # Where the label was found
    value_location: Optional[CellLocation] = None  # Where the value was found
    confidence: float = 0.0  # 0.0 to 1.0
    confidence_level: ConfidenceLevel = ConfidenceLevel.LOW
    is_confirmed: bool = False  # User has confirmed this mapping
    
    @property
    def confidence_emoji(self) -> str:
        """Return emoji based on confidence level."""
        if self.confidence >= 0.9:
            return "✅"
        elif self.confidence >= 0.6:
            return "🔶"
        else:
            return "⚠️"


class TimeSeriesValue(BaseModel):
    """A value with its associated time period."""
    period: str  # e.g., "2024-01", "Q1-2024", "FY2024"
    value: Optional[float] = None
    location: Optional[CellLocation] = None


class ExtractedField(BaseModel):
    """Complete extracted field with time series data."""
    field_name: str
    category: str
    label_found: str
    label_location: CellLocation
    values: List[TimeSeriesValue] = []
    confidence: float = 0.0
    confidence_level: ConfidenceLevel = ConfidenceLevel.LOW
    is_confirmed: bool = False
    confirmed_at: Optional[datetime] = None
    
    @property
    def latest_value(self) -> Optional[float]:
        """Get the most recent value."""
        if self.values:
            return self.values[-1].value
        return None


class ExtractionResult(BaseModel):
    """Complete result of extracting data from an Excel file."""
    file_id: str
    filename: str
    startup_id: Optional[str] = None
    extracted_at: datetime = Field(default_factory=datetime.now)
    status: ExtractionStatus = ExtractionStatus.PENDING
    sheets_processed: List[str] = []
    fields_extracted: List[ExtractedField] = []
    errors: List[str] = []
    warnings: List[str] = []
    
    @property
    def total_fields(self) -> int:
        return len(self.fields_extracted)
    
    @property
    def confirmed_fields(self) -> int:
        return sum(1 for f in self.fields_extracted if f.is_confirmed)
    
    @property
    def high_confidence_fields(self) -> int:
        return sum(1 for f in self.fields_extracted 
                   if f.confidence_level == ConfidenceLevel.HIGH)


# ============================================
# Mapping/Learning Models
# ============================================

class FieldMapping(BaseModel):
    """A confirmed mapping between a field and a cell location."""
    field_name: str  # Canonical field name
    sheet: str
    row: int
    label_column: str
    value_columns: List[str]  # Columns containing values (for time series)
    label_text: str  # The text that was matched
    confidence: float = 1.0
    confirmed_by: str = "user"  # "user" or "ai"
    confirmed_at: datetime = Field(default_factory=datetime.now)
    times_used: int = 1
    times_correct: int = 1
    
    @property
    def accuracy(self) -> float:
        """Calculate accuracy based on usage history."""
        if self.times_used == 0:
            return 1.0
        return self.times_correct / self.times_used


class StartupMappings(BaseModel):
    """Stored mappings for a specific startup."""
    startup_id: str
    startup_name: str
    file_patterns: List[str] = []  # e.g., ["StartupA_MIS_*.xlsx"]
    mappings: List[FieldMapping] = []
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    
    def get_mapping_for_field(self, field_name: str) -> Optional[FieldMapping]:
        """Get the stored mapping for a specific field."""
        for m in self.mappings:
            if m.field_name.lower() == field_name.lower():
                return m
        return None
    
    def add_or_update_mapping(self, mapping: FieldMapping):
        """Add a new mapping or update existing one."""
        for i, m in enumerate(self.mappings):
            if m.field_name.lower() == mapping.field_name.lower():
                self.mappings[i] = mapping
                self.updated_at = datetime.now()
                return
        self.mappings.append(mapping)
        self.updated_at = datetime.now()


# ============================================
# API Request/Response Models
# ============================================

class UploadResponse(BaseModel):
    """Response after uploading a file."""
    file_id: str
    filename: str
    sheets: List[str]
    message: str = "File uploaded successfully"


class ExtractRequest(BaseModel):
    """Request to extract data from a file."""
    file_id: str
    startup_id: Optional[str] = None
    fields_to_extract: Optional[List[str]] = None  # If None, extract all
    use_saved_mappings: bool = True


class ConfirmFieldRequest(BaseModel):
    """Request to confirm or correct a field mapping."""
    file_id: str
    field_name: str
    is_correct: bool
    correct_location: Optional[CellLocation] = None  # If not correct


class ExportRequest(BaseModel):
    """Request to export extracted data."""
    file_id: str
    format: str = "json"  # json, csv, excel
    fields: Optional[List[str]] = None  # If None, export all
    time_range: Optional[str] = None  # e.g., "monthly", "quarterly"


class ExportResponse(BaseModel):
    """Response with exported data or download link."""
    format: str
    data: Optional[Any] = None  # For JSON format
    download_url: Optional[str] = None  # For file downloads
    filename: Optional[str] = None


# ============================================
# Sheet Analysis Models
# ============================================

class SheetInfo(BaseModel):
    """Information about a single sheet in an Excel file."""
    name: str
    rows: int
    columns: int
    headers: List[str] = []
    has_financial_data: bool = False
    detected_fields: List[str] = []


class FileAnalysis(BaseModel):
    """Complete analysis of an Excel file."""
    file_id: str
    filename: str
    total_sheets: int
    sheets: List[SheetInfo]
    recommended_sheets: List[str] = []  # Sheets likely to contain MIS data
    unit: Optional[str] = None  # Detected unit like 'lakhs', 'crores', etc.

