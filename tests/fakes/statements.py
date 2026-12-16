"""An invented income statement, written as a report passage keeps a table (U3 tests).

The company and every number are invented. The lines have the form of real statements: a
heading with the scale and the fiscal years, rows with a label and one cell for each year,
a row whose cells stand on the line after its label, a row of percentages, and a row with
an empty cell.
"""

from __future__ import annotations

from reporttrace.domain import Passage

TICKER = "ACME"
INCOME_ID = "ACME-FY2025-ITEM8-0000"
BALANCE_ID = "ACME-FY2025-ITEM8-0001"
PRIOR_INCOME_ID = "ACME-FY2024-ITEM8-0000"

# The four cells of the acceptance cases: a metric and a year each.
TOTAL_REVENUES_2025 = "4,882"
TOTAL_REVENUES_2024 = "4,565"
NET_SALES_2025 = "4,820"
COST_OF_SALES_2025 = "3,610"

INCOME_STATEMENT = """Acme Corp.

Consolidated Statements of Income

Fiscal Years Ended December 31,

(Amounts in millions, except per share data) 2025 2024 2023

Revenues:

Net sales $ 4,820 $ 4,510 $ 4,105

Percentage change from comparable period 6.9 % 9.9 % 4.2 %

Membership and other income 62 55 51

Total revenues

4,882 4,565 4,156

Costs and expenses:

Cost of sales 3,610 3,402 3,120

Restructuring charges — — 37

Operating income 498 455 401

Interest income (12) (9) (7)

Net income per common share:

Diluted net income per common share(1) $ 2.41 $ 2.10 $ 1.85

See accompanying notes."""

PRIOR_INCOME_STATEMENT = """Acme Corp.

Consolidated Statements of Income

(Amounts in millions, except per share data) 2024 2023 2022

Net sales $ 4,510 $ 4,105 $ 3,940

Total revenues 4,565 4,156 3,988

Cost of sales 3,402 3,120 3,015"""

# The second part of a balance sheet: its heading stands in the passage before it.
BALANCE_SHEET_PART = """Accounts payable 1,208 1,115

Accrued liabilities 644 590

Total current liabilities 1,852 1,705"""


def statement_passage(evidence_id: str, fiscal_year: int, text: str) -> Passage:
    """One passage of Item 8 of an invented report."""
    return Passage(
        evidence_id=evidence_id,
        ticker=TICKER,
        fiscal_year=fiscal_year,
        section="Item 8",
        position=int(evidence_id[-4:]),
        text=text,
        filing_url=f"https://www.sec.gov/{TICKER}/{fiscal_year}",
    )


def statement_passages() -> list[Passage]:
    """The passages of the invented statements, for FY2024 and FY2025."""
    return [
        statement_passage(INCOME_ID, 2025, INCOME_STATEMENT),
        statement_passage(BALANCE_ID, 2025, BALANCE_SHEET_PART),
        statement_passage(PRIOR_INCOME_ID, 2024, PRIOR_INCOME_STATEMENT),
    ]
