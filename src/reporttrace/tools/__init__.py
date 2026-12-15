"""The four read-only tools of the agent (C5, U2)."""

from __future__ import annotations

from langchain_core.tools import BaseTool

from reporttrace.tools.calculate import calculate
from reporttrace.tools.errors import ToolError
from reporttrace.tools.find_financial_data import find_financial_data
from reporttrace.tools.read_section import read_section
from reporttrace.tools.search_report import search_report

ALL_TOOLS: list[BaseTool] = [search_report, read_section, find_financial_data, calculate]

__all__ = ["ALL_TOOLS", "ToolError"]
