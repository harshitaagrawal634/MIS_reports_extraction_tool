"""
AI-Powered Extraction Engine using Google Gemini.
Sends sheet data to Gemini 2.0 Flash for intelligent field identification.
Falls back to rule-based extraction if Gemini is unavailable.
"""
import json
import os
import re
import logging
from typing import List, Dict, Optional, Any

import openpyxl
from openpyxl.utils import get_column_letter

from field_schema import get_default_schema, FieldDefinition
from models import (
    CellLocation, ExtractedField, ExtractedValue, TimeSeriesValue,
    ConfidenceLevel
)

logger = logging.getLogger(__name__)


# =============================================
# Sheet-to-Text Conversion
# =============================================

def sheet_to_text(ws, max_rows: int = 80, max_cols: int = 20) -> str:
    """
    Convert a worksheet to a compact text representation.
    Format: Row number | Col A | Col B | ...
    Skips fully empty rows.
    """
    actual_rows = min(ws.max_row or 1, max_rows)
    actual_cols = min(ws.max_column or 1, max_cols)

    # Build header with column letters
    col_letters = [get_column_letter(c) for c in range(1, actual_cols + 1)]
    lines = ["ROW | " + " | ".join(col_letters)]
    lines.append("-" * 40)

    for r in range(1, actual_rows + 1):
        cells = []
        has_data = False
        for c in range(1, actual_cols + 1):
            val = ws.cell(row=r, column=c).value
            if val is None:
                cells.append("")
            elif isinstance(val, (int, float)):
                cells.append(str(round(val, 2)))
                has_data = True
            else:
                s = str(val).strip()
                # Truncate long strings
                if len(s) > 50:
                    s = s[:47] + "..."
                # Clean non-printable chars
                s = ''.join(ch if 32 <= ord(ch) < 127 else ' ' for ch in s)
                if s:
                    has_data = True
                cells.append(s)

        if has_data:
            lines.append(f"{r} | " + " | ".join(cells))

    return "\n".join(lines)


def build_extraction_prompt(sheet_text: str, sheet_name: str, field_names: List[str]) -> str:
    """
    Build the prompt for Gemini to extract financial fields.
    """
    fields_list = "\n".join(f"  - {name}" for name in field_names)

    return f"""You are a financial data extraction expert. Analyze this spreadsheet data and identify the locations of financial fields.

## Sheet: "{sheet_name}"

```
{sheet_text}
```

## Fields to Find

{fields_list}

## Instructions

1. For each field listed above, find the ROW that contains its label in the spreadsheet.
2. The label is usually in column A, B, or C. It may not match exactly — use your financial knowledge to identify the correct row.
3. For each found field, return the label column letter, the row number, the exact label text, and the columns containing numeric values.
4. Skip fields you cannot confidently identify.
5. If a row has a label like "Total Direct Operating Expenses", that maps to "Total Expenses" or "Direct Expenses".

## Response Format

Return ONLY a valid JSON array, no markdown, no explanation:

[
  {{
    "field_name": "Net Revenue",
    "row": 3,
    "label_column": "B",
    "label_text": "Revenue from Operations",
    "value_columns": ["C", "D", "E", "F"],
    "confidence": 0.95
  }}
]

If no fields are found, return an empty array: []
"""


def parse_gemini_response(
    response_text: str,
    ws,
    sheet_name: str,
    field_names: List[str]
) -> List[ExtractedField]:
    """
    Parse Gemini's JSON response into ExtractedField objects.
    """
    # Extract JSON from response (handle markdown code blocks)
    text = response_text.strip()
    if text.startswith("```"):
        # Remove markdown code fence
        text = re.sub(r'^```(?:json)?\s*', '', text)
        text = re.sub(r'\s*```$', '', text)
        text = text.strip()

    try:
        items = json.loads(text)
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse Gemini response as JSON: {e}")
        logger.debug(f"Response was: {text[:500]}")
        return []

    if not isinstance(items, list):
        logger.error("Gemini response is not a list")
        return []

    # Convert to valid field names set for validation
    valid_fields = set(fn.lower() for fn in field_names)
    field_name_map = {fn.lower(): fn for fn in field_names}

    extracted = []
    for item in items:
        try:
            raw_name = item.get("field_name", "")
            # Map to canonical name
            canonical = field_name_map.get(raw_name.lower())
            if not canonical:
                # Try partial match
                for fn_lower, fn_canon in field_name_map.items():
                    if fn_lower in raw_name.lower() or raw_name.lower() in fn_lower:
                        canonical = fn_canon
                        break
            if not canonical:
                continue

            row = int(item.get("row", 0))
            label_col = str(item.get("label_column", "A")).upper()
            label_text = str(item.get("label_text", ""))
            confidence = float(item.get("confidence", 0.85))
            value_cols = item.get("value_columns", [])

            if row <= 0:
                continue

            # Determine column index
            try:
                from openpyxl.utils import column_index_from_string
                col_idx = column_index_from_string(label_col)
            except Exception:
                col_idx = 1

            location = CellLocation(
                sheet=sheet_name,
                row=row,
                column=label_col,
                column_index=col_idx
            )

            # Extract actual values from the worksheet
            values = _extract_values(ws, row, col_idx, value_cols)

            # Determine confidence level
            if confidence >= 0.9:
                conf_level = ConfidenceLevel.HIGH
            elif confidence >= 0.6:
                conf_level = ConfidenceLevel.MEDIUM
            else:
                conf_level = ConfidenceLevel.LOW

            # Determine category from schema
            schema = get_default_schema()
            category = "income"
            for f in schema.fields:
                if f.name == canonical:
                    category = f.category
                    break

            if values:  # Only include if we got actual values
                extracted.append(ExtractedField(
                    field_name=canonical,
                    category=category,
                    label_found=label_text or f"Row {row}",
                    label_location=location,
                    values=values,
                    confidence=round(confidence, 2),
                    confidence_level=conf_level,
                ))

        except Exception as e:
            logger.warning(f"Error parsing Gemini field item: {e}")
            continue

    return extracted


def _extract_values(
    ws,
    row: int,
    label_col_idx: int,
    value_cols: List[str]
) -> List[ExtractedValue]:
    """
    Extract numeric values from the row, using either specified value columns
    or auto-detecting columns with numbers.
    """
    values = []

    # Determine header row (usually row 1 or 2)
    header_row = 1
    for r in range(1, min(5, row)):
        cell_val = ws.cell(row=r, column=label_col_idx + 1).value
        if cell_val and isinstance(cell_val, str):
            header_row = r
            break

    if value_cols:
        # Use specified columns
        for col_letter in value_cols:
            try:
                from openpyxl.utils import column_index_from_string
                ci = column_index_from_string(col_letter.upper())
                cell = ws.cell(row=row, column=ci)
                val = cell.value

                if val is not None:
                    num_val = _parse_number(val)
                    if num_val is not None:
                        # Try to get period from header
                        period = _get_period(ws, header_row, ci)
                        loc = CellLocation(
                            sheet=ws.title,
                            row=row,
                            column=col_letter.upper(),
                            column_index=ci
                        )
                        values.append(ExtractedValue(
                            period=period,
                            value=num_val,
                            location=loc
                        ))
            except Exception:
                continue
    else:
        # Auto-detect: scan columns after label for numeric values
        max_col = min(ws.max_column or 1, 20)
        for ci in range(label_col_idx + 1, max_col + 1):
            cell = ws.cell(row=row, column=ci)
            val = cell.value
            if val is not None:
                num_val = _parse_number(val)
                if num_val is not None:
                    col_letter = get_column_letter(ci)
                    period = _get_period(ws, header_row, ci)
                    loc = CellLocation(
                        sheet=ws.title,
                        row=row,
                        column=col_letter,
                        column_index=ci
                    )
                    values.append(ExtractedValue(
                        period=period,
                        value=num_val,
                        location=loc
                    ))

    return values


def _parse_number(val) -> Optional[float]:
    """Parse a cell value as a number."""
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        # Remove common formatting
        cleaned = val.replace(',', '').replace('₹', '').replace('$', '').strip()
        cleaned = cleaned.replace('(', '-').replace(')', '')
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _get_period(ws, header_row: int, col_idx: int) -> str:
    """Get period label from the header row for a column."""
    try:
        header_val = ws.cell(row=header_row, column=col_idx).value
        if header_val:
            if hasattr(header_val, 'strftime'):
                return header_val.strftime('%Y-%m-%d')
            s = str(header_val).strip()
            if len(s) > 30:
                s = s[:27] + "..."
            return s
    except Exception:
        pass
    return f"Col_{get_column_letter(col_idx)}"


# =============================================
# Main AI Extraction Class
# =============================================

class GeminiExtractor:
    """
    AI-powered field extraction using Google Gemini.
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")
        self.model = None
        self._initialized = False
        self._quota_failed = False  # Circuit breaker for quota errors

    def is_available(self) -> bool:
        """Check if Gemini is available (API key set and library installed)."""
        if not self.api_key:
            return False
        if self._quota_failed:
            return False
        try:
            import google.generativeai
            return True
        except ImportError:
            logger.warning("google-generativeai not installed. Run: pip install google-generativeai")
            return False

    def _init_model(self):
        """Initialize the Gemini model lazily."""
        if self._initialized:
            return

        try:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel("gemini-2.0-flash")
            self._initialized = True
            logger.info("Gemini model initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Gemini: {e}")
            self.model = None

    def extract_from_sheet(
        self,
        ws,
        sheet_name: str,
        field_names: List[str]
    ) -> List[ExtractedField]:
        """
        Extract fields from a single worksheet using Gemini.
        """
        if not self.is_available():
            return []

        self._init_model()
        if not self.model:
            return []

        try:
            # Convert sheet to text
            sheet_text = sheet_to_text(ws)

            if len(sheet_text.strip().split("\n")) <= 3:
                # Sheet is mostly empty
                return []

            # Build prompt
            prompt = build_extraction_prompt(sheet_text, sheet_name, field_names)

            # Call Gemini
            logger.info(f"Calling Gemini for sheet '{sheet_name}' ({len(field_names)} fields)...")
            response = self.model.generate_content(
                prompt,
                generation_config={
                    "temperature": 0.1,
                    "max_output_tokens": 4096,
                }
            )

            if not response or not response.text:
                logger.warning("Empty response from Gemini")
                return []

            logger.info(f"Gemini response received ({len(response.text)} chars)")

            # Parse response
            fields = parse_gemini_response(
                response.text, ws, sheet_name, field_names
            )

            logger.info(f"Extracted {len(fields)} fields from sheet '{sheet_name}' via Gemini")
            return fields

        except Exception as e:
            error_str = str(e)
            # Circuit breaker: if quota exceeded, stop trying for this session
            if "429" in error_str or "quota" in error_str.lower():
                logger.warning(f"Gemini quota exhausted. Disabling AI for this session.")
                self._quota_failed = True
            else:
                logger.error(f"Gemini extraction failed for sheet '{sheet_name}': {e}")
            return []

    def extract_from_file(
        self,
        filepath: str,
        sheets_to_scan: Optional[List[str]] = None,
        fields_to_extract: Optional[List[str]] = None
    ) -> List[ExtractedField]:
        """
        Extract fields from an entire Excel file using Gemini.
        Scans each sheet and collects unique fields.
        """
        if not self.is_available():
            return []

        schema = get_default_schema()

        # Determine target fields
        if fields_to_extract:
            field_names = fields_to_extract
        else:
            field_names = [f.name for f in schema.fields]

        try:
            wb = openpyxl.load_workbook(filepath, data_only=True, read_only=False)
        except Exception as e:
            logger.error(f"Failed to open workbook: {e}")
            return []

        try:
            # Determine sheets to scan
            if sheets_to_scan:
                target_sheets = [s for s in sheets_to_scan if s in wb.sheetnames]
            else:
                target_sheets = wb.sheetnames

            all_extracted = []
            found_fields = set()

            for sheet_name in target_sheets:
                # Circuit breaker: stop if quota failed
                if self._quota_failed:
                    logger.info("Skipping remaining sheets (quota exhausted)")
                    break

                # Only request fields we haven't found yet
                remaining = [f for f in field_names if f not in found_fields]
                if not remaining:
                    break

                ws = wb[sheet_name]
                fields = self.extract_from_sheet(ws, sheet_name, remaining)

                for field in fields:
                    if field.field_name not in found_fields:
                        all_extracted.append(field)
                        found_fields.add(field.field_name)

            return all_extracted

        finally:
            wb.close()


# Singleton instance
_gemini_extractor: Optional[GeminiExtractor] = None


def get_gemini_extractor(api_key: Optional[str] = None) -> GeminiExtractor:
    """Get or create the singleton Gemini extractor."""
    global _gemini_extractor
    if _gemini_extractor is None or (api_key and api_key != _gemini_extractor.api_key):
        _gemini_extractor = GeminiExtractor(api_key)
    return _gemini_extractor
