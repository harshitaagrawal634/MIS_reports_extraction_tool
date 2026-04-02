"""
Field Schema - Defines the default MIS fields and their aliases for detection.
This is extensible - new fields can be added via the API or UI.
"""
from typing import List, Dict, Optional
from pydantic import BaseModel


class FieldDefinition(BaseModel):
    """Definition of a single extractable field."""
    name: str  # Canonical name (e.g., "Net Revenue")
    aliases: List[str]  # Alternative names to match
    type: str = "currency"  # currency, percentage, number, text
    category: str  # income, expense, profit, cashflow, asset, liability
    priority: int = 1  # Higher = more important to extract


class FieldSchema(BaseModel):
    """Complete schema of fields to extract."""
    fields: List[FieldDefinition]
    time_granularity: List[str] = ["monthly", "quarterly", "yearly"]


# Default MIS fields based on analysis of sample Excel files
DEFAULT_FIELD_SCHEMA = FieldSchema(
    fields=[
        # Income Fields
        FieldDefinition(
            name="Net Revenue",
            aliases=[
                "Revenue", "Net Revenue", "Gross Revenue", "Total Income",
                "Revenue from Operations", "Total Revenue", "Sales Revenue",
                "Income", "Turnover", "Net Sales", "Total Sales"
            ],
            category="income",
            priority=10
        ),
        FieldDefinition(
            name="MRP Sales",
            aliases=[
                "MRP Sales", "Gross Sales", "MRP", "Gross MRP Sales"
            ],
            category="income",
            priority=8
        ),
        FieldDefinition(
            name="Other Income",
            aliases=[
                "Other Income", "Non-Operating Income", "Miscellaneous Income",
                "Interest Income", "Indirect Income"
            ],
            category="income",
            priority=5
        ),
        
        # Profit Fields
        FieldDefinition(
            name="Gross Profit",
            aliases=[
                "Gross Profit", "GP", "Gross Margin", "Contribution Margin"
            ],
            category="profit",
            priority=9
        ),
        FieldDefinition(
            name="EBITDA",
            aliases=[
                "EBITDA", "Store Level EBITDA", "Operating EBITDA",
                "Earnings Before Interest", "Operating Profit"
            ],
            category="profit",
            priority=9
        ),
        FieldDefinition(
            name="Net Profit",
            aliases=[
                "Net Profit", "PAT", "Profit After Tax", "Net Income",
                "Bottom Line", "Net Earnings", "Profit for the Period"
            ],
            category="profit",
            priority=10
        ),
        FieldDefinition(
            name="Gross Margin %",
            aliases=[
                "Gross Margin", "Gross Margin %", "GM%", "Contribution %"
            ],
            type="percentage",
            category="profit",
            priority=7
        ),
        FieldDefinition(
            name="EBITDA %",
            aliases=[
                "EBITDA %", "EBITDA Margin", "Operating Margin %"
            ],
            type="percentage",
            category="profit",
            priority=7
        ),
        
        # Expense Fields
        FieldDefinition(
            name="Total Expenses",
            aliases=[
                "Total Expenses", "Operating Costs", "Total Operating Costs",
                "Operating Expenses", "Total Costs", "Expenses"
            ],
            category="expense",
            priority=8
        ),
        FieldDefinition(
            name="Direct Expenses",
            aliases=[
                "Direct Expenses", "Direct Costs", "COGS", 
                "Cost of Goods Sold", "Cost of Sales", "Variable Costs"
            ],
            category="expense",
            priority=7
        ),
        FieldDefinition(
            name="Employee Cost",
            aliases=[
                "Employee Cost", "Salary", "Salaries", "Staff Cost",
                "Payroll", "Personnel Expenses", "Wages"
            ],
            category="expense",
            priority=6
        ),
        FieldDefinition(
            name="Marketing Expenses",
            aliases=[
                "Marketing", "Marketing Expenses", "Advertising",
                "Promotion", "Marketing & Sales", "Digital Marketing"
            ],
            category="expense",
            priority=6
        ),
        FieldDefinition(
            name="Rent",
            aliases=[
                "Rent", "Rental", "Lease", "Rent Expense",
                "Lease Expense", "Property Rent"
            ],
            category="expense",
            priority=5
        ),
        
        # Cash Flow Fields
        FieldDefinition(
            name="Cash Flow from Operations",
            aliases=[
                "Cash Flow from Operating", "Operating Cash Flow",
                "Net Cash from Operations", "Cash from Operations",
                "Net cash flows used in operating activities",
                "Cash Flow from Operating Activities"
            ],
            category="cashflow",
            priority=9
        ),
        FieldDefinition(
            name="Cash Flow from Investing",
            aliases=[
                "Cash Flow from Investing", "Investing Cash Flow",
                "Net Cash from Investing", "Investment Activities"
            ],
            category="cashflow",
            priority=7
        ),
        FieldDefinition(
            name="Cash Flow from Financing",
            aliases=[
                "Cash Flow from Financing", "Financing Cash Flow",
                "Net Cash from Financing", "Financing Activities"
            ],
            category="cashflow",
            priority=7
        ),
        FieldDefinition(
            name="Net Cash Flow",
            aliases=[
                "Net Cash Flow", "Net Change in Cash",
                "Net increase/decrease in cash", "Total Cash Flow"
            ],
            category="cashflow",
            priority=8
        ),
        
        # Balance Sheet - Assets
        FieldDefinition(
            name="Total Assets",
            aliases=[
                "Total Assets", "Assets", "Total Asset"
            ],
            category="asset",
            priority=8
        ),
        FieldDefinition(
            name="Current Assets",
            aliases=[
                "Current Assets", "Total Current Assets",
                "Short Term Assets"
            ],
            category="asset",
            priority=7
        ),
        FieldDefinition(
            name="Cash & Equivalents",
            aliases=[
                "Cash", "Cash and Cash Equivalents", "Cash & Bank",
                "Bank Balance", "Cash Balance", "Liquid Assets"
            ],
            category="asset",
            priority=8
        ),
        FieldDefinition(
            name="Inventory",
            aliases=[
                "Inventory", "Stock", "Inventories", "Stock in Hand",
                "Goods in Stock"
            ],
            category="asset",
            priority=7
        ),
        FieldDefinition(
            name="Trade Receivables",
            aliases=[
                "Trade Receivables", "Accounts Receivable", "Receivables",
                "Debtors", "AR"
            ],
            category="asset",
            priority=7
        ),
        
        # Balance Sheet - Liabilities
        FieldDefinition(
            name="Total Liabilities",
            aliases=[
                "Total Liabilities", "Liabilities", "Total Liability"
            ],
            category="liability",
            priority=8
        ),
        FieldDefinition(
            name="Current Liabilities",
            aliases=[
                "Current Liabilities", "Total Current Liabilities",
                "Short Term Liabilities"
            ],
            category="liability",
            priority=7
        ),
        FieldDefinition(
            name="Trade Payables",
            aliases=[
                "Trade Payables", "Accounts Payable", "Payables",
                "Creditors", "AP"
            ],
            category="liability",
            priority=7
        ),
        FieldDefinition(
            name="Debt",
            aliases=[
                "Debt", "Total Debt", "Borrowings", "Loans",
                "Long Term Debt", "Short Term Borrowings"
            ],
            category="liability",
            priority=8
        ),
    ],
    time_granularity=["monthly", "quarterly", "yearly"]
)


def get_default_schema() -> FieldSchema:
    """Return the default field schema."""
    return DEFAULT_FIELD_SCHEMA


def get_field_by_name(name: str) -> Optional[FieldDefinition]:
    """Get a field definition by its canonical name."""
    for field in DEFAULT_FIELD_SCHEMA.fields:
        if field.name.lower() == name.lower():
            return field
    return None


def get_all_aliases_map() -> Dict[str, str]:
    """
    Create a map of all aliases to their canonical field names.
    Useful for quick lookup during extraction.
    """
    alias_map = {}
    for field in DEFAULT_FIELD_SCHEMA.fields:
        for alias in field.aliases:
            alias_map[alias.lower().strip()] = field.name
    return alias_map


def match_field_name(text: str, threshold: float = 0.8) -> Optional[str]:
    """
    Try to match a text against known field aliases.
    Returns the canonical field name if matched, None otherwise.
    
    Uses fuzzy matching for better detection.
    """
    text_lower = text.lower().strip()
    alias_map = get_all_aliases_map()
    
    # Exact match
    if text_lower in alias_map:
        return alias_map[text_lower]
    
    # Partial match - check if alias is contained in text
    for alias, canonical_name in alias_map.items():
        if alias in text_lower:
            return canonical_name
    
    # Check if text contains any alias
    for alias, canonical_name in alias_map.items():
        if text_lower in alias:
            return canonical_name
    
    return None


def get_fields_by_category(category: str) -> List[FieldDefinition]:
    """Get all fields in a specific category."""
    return [f for f in DEFAULT_FIELD_SCHEMA.fields if f.category == category]


if __name__ == "__main__":
    # Test the schema
    print("Default MIS Field Schema")
    print("=" * 50)
    
    schema = get_default_schema()
    print(f"Total fields: {len(schema.fields)}")
    print(f"Time granularities: {schema.time_granularity}")
    
    print("\nFields by category:")
    for cat in ["income", "profit", "expense", "cashflow", "asset", "liability"]:
        fields = get_fields_by_category(cat)
        print(f"  {cat}: {len(fields)} fields")
        for f in fields:
            print(f"    - {f.name} ({len(f.aliases)} aliases)")
    
    print("\nTesting field matching:")
    test_texts = [
        "Revenue from Operations",
        "Gross Profit",
        "EBITDA",
        "Cash Flow from Operating Activities",
        "Total Assets",
        "Some Random Text"
    ]
    for text in test_texts:
        match = match_field_name(text)
        print(f"  '{text}' -> {match}")
