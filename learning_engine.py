"""
Learning Engine - Stores and manages confirmed field mappings.
Enables the system to learn from user feedback and improve over time.
"""
import json
import os
from typing import List, Dict, Optional
from datetime import datetime
import fnmatch

from models import (
    FieldMapping, StartupMappings, CellLocation, ExtractedField
)


class LearningEngine:
    """
    Manages field mappings learned from user confirmations.
    Stores mappings per startup and retrieves them for future extractions.
    """
    
    def __init__(self, mappings_dir: str = "mappings"):
        self.mappings_dir = mappings_dir
        self._ensure_dir_exists()
        self._cache: Dict[str, StartupMappings] = {}
    
    def _ensure_dir_exists(self):
        """Create mappings directory if it doesn't exist."""
        if not os.path.exists(self.mappings_dir):
            os.makedirs(self.mappings_dir)
    
    def _get_mapping_path(self, startup_id: str) -> str:
        """Get the file path for a startup's mappings."""
        safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in startup_id)
        return os.path.join(self.mappings_dir, f"{safe_id}.json")
    
    # =============================================
    # CRUD Operations
    # =============================================
    
    def get_startup_mappings(self, startup_id: str) -> Optional[StartupMappings]:
        """Get all mappings for a startup."""
        # Check cache first
        if startup_id in self._cache:
            return self._cache[startup_id]
        
        # Load from file
        filepath = self._get_mapping_path(startup_id)
        if os.path.exists(filepath):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                mappings = StartupMappings(**data)
                self._cache[startup_id] = mappings
                return mappings
            except Exception as e:
                print(f"Error loading mappings for {startup_id}: {e}")
        
        return None
    
    def save_startup_mappings(self, mappings: StartupMappings):
        """Save all mappings for a startup."""
        filepath = self._get_mapping_path(mappings.startup_id)
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(mappings.model_dump(mode='json'), f, indent=2, default=str)
            
            # Update cache
            self._cache[mappings.startup_id] = mappings
        except Exception as e:
            print(f"Error saving mappings for {mappings.startup_id}: {e}")
            raise
    
    def create_startup(
        self, 
        startup_id: str, 
        startup_name: str,
        file_patterns: Optional[List[str]] = None
    ) -> StartupMappings:
        """Create a new startup record."""
        mappings = StartupMappings(
            startup_id=startup_id,
            startup_name=startup_name,
            file_patterns=file_patterns or []
        )
        self.save_startup_mappings(mappings)
        return mappings
    
    def list_startups(self) -> List[str]:
        """List all startups with saved mappings."""
        startups = []
        for filename in os.listdir(self.mappings_dir):
            if filename.endswith('.json'):
                startups.append(filename[:-5])  # Remove .json
        return startups
    
    # =============================================
    # Field Mapping Operations
    # =============================================
    
    def confirm_field(
        self,
        startup_id: str,
        field_name: str,
        sheet: str,
        row: int,
        label_column: str,
        value_columns: List[str],
        label_text: str,
        startup_name: Optional[str] = None
    ) -> FieldMapping:
        """
        Confirm a field mapping from user feedback.
        Creates or updates the mapping for this startup.
        """
        # Get or create startup mappings
        mappings = self.get_startup_mappings(startup_id)
        if not mappings:
            mappings = self.create_startup(
                startup_id, 
                startup_name or startup_id
            )
        
        # Create the new mapping
        new_mapping = FieldMapping(
            field_name=field_name,
            sheet=sheet,
            row=row,
            label_column=label_column,
            value_columns=value_columns,
            label_text=label_text,
            confidence=1.0,
            confirmed_by="user"
        )
        
        # Check if we're updating an existing mapping
        existing = mappings.get_mapping_for_field(field_name)
        if existing:
            # Increment usage stats
            new_mapping.times_used = existing.times_used + 1
            new_mapping.times_correct = existing.times_correct + 1
        
        # Add or update the mapping
        mappings.add_or_update_mapping(new_mapping)
        self.save_startup_mappings(mappings)
        
        return new_mapping
    
    def reject_field(
        self,
        startup_id: str,
        field_name: str,
        correct_sheet: Optional[str] = None,
        correct_row: Optional[int] = None,
        correct_label_column: Optional[str] = None,
        correct_value_columns: Optional[List[str]] = None,
        correct_label_text: Optional[str] = None
    ) -> Optional[FieldMapping]:
        """
        Handle rejection of a field mapping.
        If correct location provided, save that instead.
        """
        mappings = self.get_startup_mappings(startup_id)
        if not mappings:
            # Create startup mappings if they don't exist yet
            mappings = self.create_startup(startup_id, startup_id)
        
        # Update stats for existing mapping (if any)
        existing = mappings.get_mapping_for_field(field_name)
        if existing:
            existing.times_used += 1
            # times_correct stays the same (it was wrong)
        
        # If correct location provided, save it
        if all([correct_sheet, correct_row, correct_label_column]):
            return self.confirm_field(
                startup_id=startup_id,
                field_name=field_name,
                sheet=correct_sheet,
                row=correct_row,
                label_column=correct_label_column,
                value_columns=correct_value_columns or [],
                label_text=correct_label_text or ""
            )
        
        self.save_startup_mappings(mappings)
        return existing
    
    def get_field_mapping(
        self, 
        startup_id: str, 
        field_name: str
    ) -> Optional[FieldMapping]:
        """Get a specific field mapping for a startup."""
        mappings = self.get_startup_mappings(startup_id)
        if mappings:
            return mappings.get_mapping_for_field(field_name)
        return None
    
    def remove_field_mapping(
        self,
        startup_id: str,
        field_name: str
    ) -> bool:
        """
        Remove a saved field mapping (undo confirm).
        Returns True if mapping was found and removed.
        """
        mappings = self.get_startup_mappings(startup_id)
        if not mappings:
            return False
        
        original_len = len(mappings.mappings)
        mappings.mappings = [
            m for m in mappings.mappings if m.field_name != field_name
        ]
        
        if len(mappings.mappings) < original_len:
            self.save_startup_mappings(mappings)
            return True
        return False
    
    def get_all_field_mappings(
        self, 
        startup_id: str
    ) -> Dict[str, FieldMapping]:
        """Get all field mappings for a startup as a dict."""
        mappings = self.get_startup_mappings(startup_id)
        if not mappings:
            return {}
        
        return {m.field_name: m for m in mappings.mappings}
    
    def get_mappings_for_extraction(
        self, 
        startup_id: str
    ) -> Dict[str, Dict]:
        """
        Get mappings in a format suitable for the extraction engine.
        Returns dict of field_name -> {sheet, row, label_column, ...}
        """
        mappings = self.get_startup_mappings(startup_id)
        if not mappings:
            return {}
        
        result = {}
        for m in mappings.mappings:
            result[m.field_name] = {
                "sheet": m.sheet,
                "row": m.row,
                "label_column": m.label_column,
                "value_columns": m.value_columns,
                "label_text": m.label_text,
                "confidence": m.confidence
            }
        
        return result
    
    # =============================================
    # Smart Matching
    # =============================================
    
    def find_startup_by_filename(self, filename: str) -> Optional[str]:
        """
        Try to find a startup ID based on filename pattern matching.
        Useful when user uploads a new file from known startup.
        """
        for startup_id in self.list_startups():
            mappings = self.get_startup_mappings(startup_id)
            if mappings:
                for pattern in mappings.file_patterns:
                    if fnmatch.fnmatch(filename, pattern):
                        return startup_id
        
        return None
    
    def add_file_pattern(
        self, 
        startup_id: str, 
        pattern: str
    ):
        """Add a file pattern to a startup for auto-matching."""
        mappings = self.get_startup_mappings(startup_id)
        if mappings and pattern not in mappings.file_patterns:
            mappings.file_patterns.append(pattern)
            self.save_startup_mappings(mappings)
    
    # =============================================
    # Statistics
    # =============================================
    
    def get_mapping_stats(self, startup_id: str) -> Dict:
        """Get statistics about mappings for a startup."""
        mappings = self.get_startup_mappings(startup_id)
        if not mappings:
            return {"startup_id": startup_id, "exists": False}
        
        total_mappings = len(mappings.mappings)
        total_uses = sum(m.times_used for m in mappings.mappings)
        total_correct = sum(m.times_correct for m in mappings.mappings)
        
        return {
            "startup_id": startup_id,
            "startup_name": mappings.startup_name,
            "exists": True,
            "total_mappings": total_mappings,
            "total_uses": total_uses,
            "total_correct": total_correct,
            "accuracy": total_correct / total_uses if total_uses > 0 else 1.0,
            "file_patterns": mappings.file_patterns,
            "fields_mapped": [m.field_name for m in mappings.mappings]
        }
    
    def get_global_stats(self) -> Dict:
        """Get global statistics across all startups."""
        startups = self.list_startups()
        total_mappings = 0
        total_uses = 0
        total_correct = 0
        
        for startup_id in startups:
            stats = self.get_mapping_stats(startup_id)
            if stats.get("exists"):
                total_mappings += stats["total_mappings"]
                total_uses += stats["total_uses"]
                total_correct += stats["total_correct"]
        
        return {
            "total_startups": len(startups),
            "total_mappings": total_mappings,
            "total_uses": total_uses,
            "total_correct": total_correct,
            "global_accuracy": total_correct / total_uses if total_uses > 0 else 1.0
        }
    
    # =============================================
    # Import/Export
    # =============================================
    
    def export_all_mappings(self) -> Dict:
        """Export all mappings for backup or transfer."""
        result = {}
        for startup_id in self.list_startups():
            mappings = self.get_startup_mappings(startup_id)
            if mappings:
                result[startup_id] = mappings.model_dump(mode='json')
        return result
    
    def import_mappings(self, data: Dict):
        """Import mappings from exported data."""
        for startup_id, mapping_data in data.items():
            mappings = StartupMappings(**mapping_data)
            self.save_startup_mappings(mappings)


# Singleton instance
_learning_engine: Optional[LearningEngine] = None


def get_learning_engine(mappings_dir: str = "mappings") -> LearningEngine:
    """Get the singleton learning engine instance."""
    global _learning_engine
    if _learning_engine is None:
        _learning_engine = LearningEngine(mappings_dir)
    return _learning_engine


if __name__ == "__main__":
    # Test the learning engine
    engine = LearningEngine("test_mappings")
    
    # Create a startup
    print("Creating test startup...")
    engine.create_startup(
        "startup_a_001", 
        "Startup A",
        ["StartupA_MIS_*.xlsx", "StartupA*.xlsx"]
    )
    
    # Confirm some fields
    print("Confirming field mappings...")
    engine.confirm_field(
        startup_id="startup_a_001",
        field_name="Net Revenue",
        sheet="MIS NEW",
        row=51,
        label_column="A",
        value_columns=["B", "C", "D", "E"],
        label_text="Revenue from Operations"
    )
    
    engine.confirm_field(
        startup_id="startup_a_001",
        field_name="Gross Profit",
        sheet="MIS NEW",
        row=64,
        label_column="A",
        value_columns=["B", "C", "D", "E"],
        label_text="Gross Profit"
    )
    
    # Get mappings
    print("\nRetrieving mappings...")
    mappings = engine.get_mappings_for_extraction("startup_a_001")
    for field_name, mapping in mappings.items():
        print(f"  {field_name}: {mapping['sheet']}!{mapping['label_column']}{mapping['row']}")
    
    # Get stats
    print("\nStatistics:")
    stats = engine.get_mapping_stats("startup_a_001")
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    # Test pattern matching
    print("\nFilename pattern matching:")
    matched = engine.find_startup_by_filename("StartupA_MIS_Jan2025.xlsx")
    print(f"  'StartupA_MIS_Jan2025.xlsx' -> {matched}")
    
    # Cleanup test directory
    import shutil
    shutil.rmtree("test_mappings", ignore_errors=True)
    print("\nTest completed and cleaned up!")
