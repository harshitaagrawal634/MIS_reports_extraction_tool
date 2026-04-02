# MIS Data Extraction System

An intelligent system built to automatically extract financial metrics from unstructured and inconsistently formatted Excel MIS reports. Instead of manually searching for fields like Revenue, EBITDA, and Cash Flow across diverse Excel formats from various startups, the system reads the files, identifies the correct cells using fuzzy matching and heuristic algorithms, and extracts the data.

## Key Features

*   **Automated Excel Parsing:** Extracts financial data automatically based on trained mappings.
*   **Human-in-the-Loop Learning:** Continually gets better as analysts confirm or correct mappings. 
*   **Web Dashboard:** An intuitive frontend interface to drop Excel files and instantly verify extracted data.
*   **Stateless Extraction Engine:** Clean FastAPI backend interacting with Python's `openpyxl`.

## Documentation

For a more in-depth look at how this system operates under the hood, check out the documentation files included in this repository:

1. [**Project Overview**](PROJECT_OVERVIEW.md): A high-level explanation of the system's architecture, technologies used (FastAPI, Vanilla JS), and data flow.
2. [**Walkthrough**](WALKTHROUGH.md): A detailed, step-by-step breakdown of how the extraction logic works, code structure, and how it handles merged cells and data types.

## How to Run Locally

### Prerequisites
- Python 3.12+

### Setup
1. Clone the repository.
2. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the FastAPI application:
   ```bash
   python main.py
   ```
4. Navigate to `http://localhost:8000` in your web browser to use the extraction dashboard.
