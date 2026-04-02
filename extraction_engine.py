"""
Core Extraction Engine for MIS Data.
Parses Excel files and extracts financial data based on field schema.
"""
import openpyxl
from openpyxl.utils import get_column_letter, column_index_from_string
from typing import List, Dict, Optional, Tuple, Any
from datetime import datetime
import os
import re
import uuid

from field_schema import (
    get_default_schema, match_field_name, get_all_aliases_map,
    FieldSchema, FieldDefinition
)
from models import (
    CellLocation, ExtractedField, ExtractedValue, TimeSeriesValue,
    ExtractionResult, ExtractionStatus, ConfidenceLevel, SheetInfo, FileAnalysis
)


class ExcelParser:
    """Parse and extract data from Excel files."""
    
    def __init__(self, filepath: str):
        self.filepath = filepath
        self.filename = os.path.basename(filepath)
        self.file_id = str(uuid.uuid4())[:8]
        self.workbook = None
        self._load_workbook()
    
    def _load_workbook(self):
        """Load the Excel workbook."""
        self.workbook = openpyxl.load_workbook(
            self.filepath, 
            data_only=True,  # Get calculated values, not formulas
            read_only=False
        )
    
    def get_sheet_names(self) -> List[str]:
        """Get all sheet names in the workbook."""
        return self.workbook.sheetnames
    
    def analyze_file(self) -> FileAnalysis:
        """Analyze the Excel file structure."""
        sheets = []
        recommended = []
        detected_unit = None
        
        for sheet_name in self.workbook.sheetnames:
            ws = self.workbook[sheet_name]
            sheet_info = self._analyze_sheet(ws, sheet_name)
            sheets.append(sheet_info)
            
            if sheet_info.has_financial_data:
                recommended.append(sheet_name)
            
            # Try to detect unit from this sheet (e.g., "INR in lakhs")
            if not detected_unit:
                detected_unit = self._detect_unit(ws)
        
        return FileAnalysis(
            file_id=self.file_id,
            filename=self.filename,
            total_sheets=len(sheets),
            sheets=sheets,
            recommended_sheets=recommended,
            unit=detected_unit
        )
    
    def _detect_unit(self, ws) -> Optional[str]:
        """Detect unit/scale from sheet (e.g., 'INR in lakhs', 'Rs in Cr')."""
        # Check first few rows and columns for unit indicators
        unit_patterns = [
            (r'in\s*lakh', 'lakhs'),
            (r'in\s*lac', 'lakhs'),
            (r'inr.*lakh', 'lakhs'),
            (r'rs.*lakh', 'lakhs'),
            (r'in\s*cr', 'crores'),
            (r'inr.*cr', 'crores'),
            (r'rs.*cr', 'crores'),
            (r"in\s*'?000", 'thousands'),
            (r'in\s*million', 'millions'),
        ]
        
        for row_idx in range(1, min(6, (ws.max_row or 0) + 1)):
            for col_idx in range(1, min(6, (ws.max_column or 0) + 1)):
                cell_value = ws.cell(row=row_idx, column=col_idx).value
                if cell_value and isinstance(cell_value, str):
                    cell_lower = cell_value.lower()
                    for pattern, unit in unit_patterns:
                        if re.search(pattern, cell_lower):
                            return unit
        return None
    
    def _analyze_sheet(self, ws, sheet_name: str) -> SheetInfo:
        """Analyze a single sheet for structure and content."""
        max_row = ws.max_row or 0
        max_col = ws.max_column or 0
        
        # Get headers from first few rows
        headers = []
        for row_idx in range(1, min(5, max_row + 1)):
            for col_idx in range(1, min(10, max_col + 1)):
                val = ws.cell(row=row_idx, column=col_idx).value
                if val and isinstance(val, str):
                    headers.append(self._safe_str(val))
        
        # Check for financial keywords
        detected_fields = []
        has_financial = False
        alias_map = get_all_aliases_map()
        
        for row_idx in range(1, min(100, max_row + 1)):
            for col_idx in range(1, min(5, max_col + 1)):
                val = ws.cell(row=row_idx, column=col_idx).value
                if val and isinstance(val, str):
                    matched = match_field_name(val)
                    if matched and matched not in detected_fields:
                        detected_fields.append(matched)
                        has_financial = True
        
        return SheetInfo(
            name=self._safe_str(sheet_name),
            rows=max_row,
            columns=max_col,
            headers=headers[:20],  # Limit headers
            has_financial_data=has_financial,
            detected_fields=detected_fields
        )
    
    def _safe_str(self, val, max_len: int = 100) -> str:
        """Convert value to safe ASCII string."""
        if val is None:
            return ""
        try:
            s = str(val)
            # Keep only printable ASCII
            s = ''.join(c if 32 <= ord(c) < 127 else '?' for c in s)
            return s[:max_len]
        except:
            return "[?]"
    
    def close(self):
        """Close the workbook."""
        if self.workbook:
            self.workbook.close()


class FieldDetector:
    """Detect and match fields in Excel sheets."""
    
    def __init__(self, schema: Optional[FieldSchema] = None):
        self.schema = schema or get_default_schema()
        self.alias_map = get_all_aliases_map()
    
    def find_field_in_sheet(
        self, 
        ws, 
        field: FieldDefinition,
        saved_mapping: Optional[Dict] = None
    ) -> Optional[ExtractedField]:
        """
        Find a specific field in a worksheet.
        If saved_mapping provided, check that location first.
        """
        sheet_name = ws.title
        
        # If we have a saved mapping, check it first
        if saved_mapping and saved_mapping.get('sheet') == sheet_name:
            result = self._check_saved_location(ws, field, saved_mapping)
            if result:
                result.confidence = 1.0
                result.confidence_level = ConfidenceLevel.HIGH
                result.is_confirmed = True
                return result
        
        # Otherwise, scan the sheet for the field
        max_row = min(ws.max_row or 0, 500)  # Limit scan depth
        max_col = min(ws.max_column or 0, 10)  # Labels usually in first columns
        
        best_match = None
        best_confidence = 0.0
        
        for row_idx in range(1, max_row + 1):
            for col_idx in range(1, max_col + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell_value = cell.value
                
                if not cell_value or not isinstance(cell_value, str):
                    continue
                
                # Check if this cell matches any alias
                confidence = self._calculate_match_confidence(cell_value, field)
                
                if confidence > best_confidence and confidence >= 0.5:
                    # Found a potential match
                    col_letter = get_column_letter(col_idx)
                    location = CellLocation(
                        sheet=sheet_name,
                        row=row_idx,
                        column=col_letter,
                        column_index=col_idx
                    )
                    
                    # Try to extract values from adjacent columns
                    values = self._extract_values_from_row(ws, row_idx, col_idx)
                    
                    if values:
                        best_match = ExtractedField(
                            field_name=field.name,
                            category=field.category,
                            label_found=self._safe_str(cell_value),
                            label_location=location,
                            values=values,
                            confidence=confidence,
                            confidence_level=self._get_confidence_level(confidence)
                        )
                        best_confidence = confidence
        
        return best_match
    
    def _calculate_match_confidence(
        self, 
        cell_text: str, 
        field: FieldDefinition
    ) -> float:
        """Calculate how well a cell text matches a field with WORD BOUNDARY check."""
        cell_lower = cell_text.lower().strip()
        
        # Skip very short or generic cell texts that would match too many things
        GENERIC_WORDS = {'total', 'amount', 'value', 'balance', 'sum', 'net', 'gross'}
        if cell_lower in GENERIC_WORDS:
            # Cell is just a generic word - don't match
            return 0.0
        
        # Check each alias
        for alias in field.aliases:
            alias_lower = alias.lower().strip()
            
            # Exact match
            if cell_lower == alias_lower:
                return 1.0
            
            # Cell contains alias - but check WORD BOUNDARIES
            if alias_lower in cell_lower:
                # Use regex to check if it's a complete word match
                # This prevents "Accessories" matching "Asset"
                pattern = r'\b' + re.escape(alias_lower) + r'\b'
                if re.search(pattern, cell_lower):
                    # It's a word boundary match
                    len_ratio = len(alias_lower) / len(cell_lower)
                    return 0.7 + (0.2 * len_ratio)
                else:
                    # Partial word match - very low confidence (likely false positive)
                    continue  # Skip this alias
            
            # Alias contains cell text (e.g., cell says "Revenue", alias is "Net Revenue")
            if cell_lower in alias_lower:
                # Check word boundaries
                pattern = r'\b' + re.escape(cell_lower) + r'\b'
                if re.search(pattern, alias_lower):
                    # Require that cell text is at least 50% of alias length
                    # This prevents "Total" matching "Total Current Assets"
                    len_ratio = len(cell_lower) / len(alias_lower)
                    
                    # If cell text is too short relative to alias, penalize heavily
                    if len_ratio < 0.4:
                        continue  # Skip - too generic
                    
                    return 0.5 + (0.2 * len_ratio)
        
        return 0.0
    
    def _check_saved_location(
        self, 
        ws, 
        field: FieldDefinition, 
        mapping: Dict
    ) -> Optional[ExtractedField]:
        """Check if the saved mapping location still has the expected data."""
        try:
            row = mapping.get('row')
            col = column_index_from_string(mapping.get('label_column', 'A'))
            
            cell = ws.cell(row=row, column=col)
            cell_value = cell.value
            
            if not cell_value:
                return None
            
            # Verify the text still matches
            confidence = self._calculate_match_confidence(str(cell_value), field)
            if confidence >= 0.5:
                location = CellLocation(
                    sheet=ws.title,
                    row=row,
                    column=mapping.get('label_column', 'A'),
                    column_index=col
                )
                values = self._extract_values_from_row(ws, row, col)
                
                # Only return if we actually found values
                if not values:
                    return None
                
                return ExtractedField(
                    field_name=field.name,
                    category=field.category,
                    label_found=self._safe_str(cell_value),
                    label_location=location,
                    values=values,
                    confidence=confidence,
                    confidence_level=ConfidenceLevel.HIGH
                )
        except Exception as e:
            pass
        
        return None
    
    def _extract_values_from_row(
        self, 
        ws, 
        row: int, 
        label_col: int
    ) -> List[TimeSeriesValue]:
        """Extract numeric values from the row after the label."""
        values = []
        max_col = min(ws.max_column or 0, 100)  # Limit to 100 columns
        
        # Look at the header row to get period names
        header_row = 1
        if row > 1:
            # Try to find a header row (usually row 1-3)
            for hr in range(1, min(4, row)):
                test_cell = ws.cell(row=hr, column=label_col + 1)
                if test_cell.value:
                    header_row = hr
                    break
        
        for col_idx in range(label_col + 1, max_col + 1):
            cell = ws.cell(row=row, column=col_idx)
            cell_value = cell.value
            
            # Skip empty cells
            if cell_value is None:
                continue
            
            # Try to get the period from header
            header_cell = ws.cell(row=header_row, column=col_idx)
            period = self._parse_period(header_cell.value, col_idx)
            
            # Try to parse as number
            numeric_value = self._parse_number(cell_value)
            
            if numeric_value is not None:
                col_letter = get_column_letter(col_idx)
                values.append(TimeSeriesValue(
                    period=period,
                    value=numeric_value,
                    location=CellLocation(
                        sheet=ws.title,
                        row=row,
                        column=col_letter,
                        column_index=col_idx
                    )
                ))
        
        return values
    
    def _parse_period(self, header_value, col_idx: int) -> str:
        """Parse a period from header cell or generate a placeholder."""
        if header_value is None:
            return f"Col-{col_idx}"
        
        # If it's a datetime
        if isinstance(header_value, datetime):
            return header_value.strftime("%Y-%m")
        
        # Try to parse date string
        val_str = str(header_value).strip()
        
        # Skip YTD/Total/Summary columns - return special marker
        summary_patterns = [
            r'^ytd',
            r'^total',
            r'^fy\s*\d',
            r'^q[1-4]\s*total',
            r'^annual',
            r'^cumulative',
            r'^sum$',
        ]
        val_lower = val_str.lower()
        for pattern in summary_patterns:
            if re.search(pattern, val_lower):
                return f"SUMMARY:{val_str[:15]}"  # Mark as summary column
        
        # Common date patterns
        date_patterns = [
            r'(\d{4})-(\d{2})',  # 2024-01
            r'(\w+)[\'/\- ](\d{2,4})',  # Jan'24, Jan-24, Jan 24
            r'(\d{2})/(\d{4})',  # 01/2024
        ]
        
        for pattern in date_patterns:
            match = re.search(pattern, val_str)
            if match:
                return val_str[:20]  # Return first 20 chars
        
        return self._safe_str(val_str, 20) or f"Col-{col_idx}"
    
    def _parse_number(self, value) -> Optional[float]:
        """Parse a value as a number."""
        if isinstance(value, (int, float)):
            return float(value)
        
        if isinstance(value, str):
            # Remove common formatting
            cleaned = value.replace(',', '').replace(' ', '')
            cleaned = cleaned.replace('₹', '').replace('$', '')
            cleaned = cleaned.replace('(', '-').replace(')', '')
            
            try:
                return float(cleaned)
            except ValueError:
                pass
        
        return None
    
    def _get_confidence_level(self, confidence: float) -> ConfidenceLevel:
        """Convert numeric confidence to level."""
        if confidence >= 0.9:
            return ConfidenceLevel.HIGH
        elif confidence >= 0.6:
            return ConfidenceLevel.MEDIUM
        return ConfidenceLevel.LOW
    
    def _safe_str(self, val, max_len: int = 100) -> str:
        """Convert to safe string."""
        if val is None:
            return ""
        try:
            s = str(val)
            s = ''.join(c if 32 <= ord(c) < 127 else '?' for c in s)
            return s[:max_len]
        except:
            return "[?]"


class MISExtractor:
    """Main class for extracting MIS data from Excel files."""
    
    def __init__(self, schema: Optional[FieldSchema] = None):
        self.schema = schema or get_default_schema()
        self.detector = FieldDetector(self.schema)
    
    def extract(
        self, 
        filepath: str,
        startup_id: Optional[str] = None,
        saved_mappings: Optional[Dict] = None,
        fields_to_extract: Optional[List[str]] = None,
        sheets_to_scan: Optional[List[str]] = None
    ) -> ExtractionResult:
        """
        Extract MIS data from an Excel file.
        
        Args:
            filepath: Path to the Excel file
            startup_id: Optional startup ID for mapping lookup
            saved_mappings: Pre-loaded mappings from learning engine
            fields_to_extract: Specific fields to extract (None = all)
            sheets_to_scan: Specific sheets to scan (None = all with financial data)
        
        Returns:
            ExtractionResult with all extracted fields
        """
        parser = ExcelParser(filepath)
        
        result = ExtractionResult(
            file_id=parser.file_id,
            filename=parser.filename,
            startup_id=startup_id,
            status=ExtractionStatus.PROCESSING
        )
        
        try:
            # Analyze file structure
            analysis = parser.analyze_file()
            
            # Determine which sheets to scan
            if sheets_to_scan:
                target_sheets = sheets_to_scan
            else:
                target_sheets = analysis.recommended_sheets or parser.get_sheet_names()
            
            # Determine which fields to extract
            if fields_to_extract:
                target_fields = [
                    f for f in self.schema.fields 
                    if f.name in fields_to_extract
                ]
            else:
                target_fields = self.schema.fields
            
            # Sort by priority (higher priority first)
            target_fields = sorted(target_fields, key=lambda f: -f.priority)
            
            # Track which fields we've found
            found_fields = set()
            
            # Scan each sheet
            for sheet_name in target_sheets:
                try:
                    ws = parser.workbook[sheet_name]
                    result.sheets_processed.append(sheet_name)
                    
                    # Try to find each field
                    for field in target_fields:
                        if field.name in found_fields:
                            continue  # Already found this field
                        
                        # Check if we have a saved mapping for this field
                        field_mapping = None
                        if saved_mappings:
                            field_mapping = saved_mappings.get(field.name)
                        
                        extracted = self.detector.find_field_in_sheet(
                            ws, field, field_mapping
                        )
                        
                        if extracted and extracted.values:
                            result.fields_extracted.append(extracted)
                            found_fields.add(field.name)
                
                except Exception as e:
                    result.warnings.append(f"Error processing sheet '{sheet_name}': {str(e)}")
            
            result.status = ExtractionStatus.COMPLETED
            
        except Exception as e:
            result.status = ExtractionStatus.FAILED
            result.errors.append(str(e))
        
        finally:
            parser.close()
        
        return result
    
    def extract_to_dict(
        self, 
        filepath: str,
        startup_id: Optional[str] = None,
        saved_mappings: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Extract data and return as a simple dictionary.
        Useful for quick access to extracted values.
        """
        result = self.extract(filepath, startup_id, saved_mappings)
        
        output = {
            "file_id": result.file_id,
            "filename": result.filename,
            "status": result.status.value,
            "data": {}
        }
        
        for field in result.fields_extracted:
            output["data"][field.field_name] = {
                "label_found": field.label_found,
                "location": str(field.label_location),
                "confidence": field.confidence,
                "values": [
                    {"period": v.period, "value": v.value}
                    for v in field.values
                ]
            }
        
        return output


if __name__ == "__main__":
    # Test extraction
    import sys
    
    test_files = [
        "sample_excels/StartupA_MIS_Example.xlsx",
        "sample_excels/BBK_MIS_Example.xlsx",
        "sample_excels/Snitch_MIS_Example.xlsx"
    ]
    
    extractor = MISExtractor()
    
    for filepath in test_files:
        if os.path.exists(filepath):
            print(f"\n{'='*60}")
            print(f"Testing: {filepath}")
            print('='*60)
            
            result = extractor.extract(filepath)
            
            print(f"Status: {result.status.value}")
            print(f"Sheets processed: {len(result.sheets_processed)}")
            print(f"Fields extracted: {len(result.fields_extracted)}")
            
            if result.errors:
                print(f"Errors: {result.errors}")
            
            print("\nExtracted Fields:")
            for field in result.fields_extracted[:10]:  # Show first 10
                values_preview = field.values[:3] if field.values else []
                values_str = ", ".join([
                    f"{v.period}: {v.value:,.0f}" if v.value else f"{v.period}: N/A"
                    for v in values_preview
                ])
                print(f"  {field.confidence_level.value.upper():6} - {field.field_name}")
                print(f"          Found: '{field.label_found}' at {field.label_location}")
                if values_str:
                    print(f"          Values: {values_str}...")
