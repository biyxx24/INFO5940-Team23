"""Static checks on the source of U4: UT-A-59 to UT-A-63.

They read the source files and import none of them, so they hold for a module however it is
reached. Every check runs on all files of U4 that exist: ``api``, ``evaluation``, ``ui``,
``runtime.py``, and ``launcher.py``.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

import reporttrace

PACKAGE = Path(reporttrace.__file__).resolve().parent
U4_FOLDERS = ("api", "evaluation", "ui")
U4_FILES = ("runtime.py", "launcher.py")
U4_MODULES = ("reporttrace.api", "reporttrace.evaluation", "reporttrace.ui") + (
    "reporttrace.runtime",
    "reporttrace.launcher",
)

# UT-A-61 names the five packages of the design. ``pydantic_core`` is the core of Pydantic
# and gives the error type of its validators.
THIRD_PARTY = {"fastapi", "starlette", "pydantic", "pydantic_core", "httpx", "streamlit"}
# The one noted exception: ``build_runtime`` takes a chat model and an embedding model, so
# ``runtime.py`` names their two types, for the type checker only.
TYPE_ONLY = {"runtime.py": {"langchain_core"}}


def _u4_files() -> list[Path]:
    files = [PACKAGE / name for name in U4_FILES]
    for folder in U4_FOLDERS:
        files += sorted((PACKAGE / folder).rglob("*.py"))
    return [path for path in files if path.is_file()]


def _other_files() -> list[Path]:
    own = set(_u4_files())
    return [path for path in sorted(PACKAGE.rglob("*.py")) if path not in own]


def _name(path: Path) -> str:
    return path.relative_to(PACKAGE).as_posix()


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _imports(tree: ast.AST) -> list[str]:
    """Every imported module name of a file, as it is written."""
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "U4 uses no relative import"
            module = node.module or ""
            names.append(module)
            names += [f"{module}.{alias.name}" for alias in node.names]
    return names


def _type_only_imports(tree: ast.Module) -> list[str]:
    """The imports that stand in an ``if TYPE_CHECKING:`` block."""
    names: list[str] = []
    for node in tree.body:
        if (
            isinstance(node, ast.If)
            and isinstance(node.test, ast.Name)
            and node.test.id == "TYPE_CHECKING"
        ):
            names += _imports(node)
    return names


U4 = _u4_files()
IDS = [_name(path) for path in U4]


def test_the_checks_see_the_files_of_u4() -> None:
    """The lists are not empty and hold what the unit must hold so far."""
    names = set(IDS)
    assert {"runtime.py", "launcher.py", "api/app.py", "api/routers/questions.py"} <= names
    assert len(_other_files()) > 20
    assert not set(_other_files()) & set(U4)


# --- UT-A-59 --------------------------------------------------------------------------------

_HELPER_MODULES = ("reporttrace.tools.numbers", "reporttrace.tools.formatting")
_AGENT_NAMES = {
    "create_agent",
    "create_react_agent",
    "AgentExecutor",
    "StructuredTool",
    "BaseTool",
    "SystemMessage",
    "ChatPromptTemplate",
    "bind_tools",
    "system_prompt",
    "SYSTEM_PROMPT",
}


@pytest.mark.parametrize("path", U4, ids=IDS)
def test_ut_a_59_u4_builds_no_agent_no_tool_and_no_system_prompt(path: Path) -> None:
    """UT-A-59: the one agent, its tools, and its prompt belong to U2 and U3."""
    tree = _tree(path)

    for module in _imports(tree):
        assert not module.startswith(("langchain.agents", "langgraph", "langchain.tools")), module
        assert not module.startswith("reporttrace.agent.prompts"), module
        # The number helpers of U2 are reused; the tools themselves are not (BR-U4-1).
        if module.startswith("reporttrace.tools"):
            assert module.startswith(_HELPER_MODULES), module
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            for decorator in node.decorator_list:
                assert "tool" not in ast.unparse(decorator).lower(), ast.unparse(decorator)
        if isinstance(node, ast.Name):
            assert node.id not in _AGENT_NAMES, node.id
        if isinstance(node, ast.Attribute):
            assert node.attr not in _AGENT_NAMES, node.attr
        if isinstance(node, ast.keyword):
            assert node.arg not in _AGENT_NAMES, node.arg


# --- UT-A-60 --------------------------------------------------------------------------------


@pytest.mark.parametrize("path", U4, ids=IDS)
def test_ut_a_60_only_the_page_imports_the_page(path: Path) -> None:
    """UT-A-60: ``api``, ``evaluation``, ``runtime``, and ``launcher`` import nothing of
    ``ui``; the page imports of the product only its own modules and the API schemas."""
    own = [module for module in _imports(_tree(path)) if module.startswith("reporttrace")]

    if _name(path).startswith("ui/"):
        for module in own:
            assert module == "reporttrace.ui" or module.startswith(
                ("reporttrace.ui.", "reporttrace.api.schemas")
            ), module
    else:
        assert not [module for module in own if module.startswith("reporttrace.ui")]
    if _name(path) == "launcher.py":
        # The launcher starts both processes and loads neither (BR-U4-6).
        assert not [m for m in own if m.startswith(("reporttrace.api", "reporttrace.agent"))]


@pytest.mark.parametrize("path", _other_files(), ids=[_name(p) for p in _other_files()])
def test_ut_a_60_nothing_of_u0_to_u3_imports_u4(path: Path) -> None:
    """UT-A-60, second half."""
    for module in _imports(_tree(path)):
        assert not module.startswith(U4_MODULES), f"{_name(path)} imports {module}"


# --- UT-A-61 --------------------------------------------------------------------------------

_FORBIDDEN_NAMES = ("st.pdf", "EdgarClient", "reporttrace.ingestion")
_FORBIDDEN_PACKAGES = {
    "pypdf",
    "PyPDF2",
    "pdfplumber",
    "pdfminer",
    "fitz",
    "pymupdf",
    "reportlab",
    "weasyprint",
    "pdfkit",
    "requests",
    "aiohttp",
    "urllib",
    "urllib3",
    "pandas",
    "selenium",
    "playwright",
    "gradio",
    "chainlit",
    "flask",
    "django",
}


@pytest.mark.parametrize("path", U4, ids=IDS)
def test_ut_a_61_the_third_party_imports_are_the_approved_ones(path: Path) -> None:
    """UT-A-61: fastapi, starlette, pydantic, httpx, and streamlit; no PDF library, no
    ``st.pdf``, no ``EdgarClient``, and no ``requests``."""
    tree = _tree(path)
    type_only = {name.split(".")[0] for name in _type_only_imports(tree)}
    allowed_here = TYPE_ONLY.get(_name(path), set())

    for module in _imports(tree):
        top = module.split(".")[0]
        if top in sys.stdlib_module_names or top == "reporttrace" or top in THIRD_PARTY:
            continue
        assert top in allowed_here and top in type_only, f"{_name(path)} imports {module}"
    # A type-only name is imported nowhere else in the file.
    outside = [n for n in ast.iter_child_nodes(tree) if isinstance(n, ast.Import | ast.ImportFrom)]
    for node in outside:
        for module in _imports(node):
            assert module.split(".")[0] not in allowed_here, module

    code = "\n".join(
        ast.unparse(node)
        for node in ast.walk(tree)
        if isinstance(node, ast.Import | ast.ImportFrom | ast.Attribute | ast.Name)
    )
    for word in _FORBIDDEN_NAMES:
        assert not re.search(rf"(?<![\w.]){re.escape(word)}(?!\w)", code), word
    assert not {module.split(".")[0] for module in _imports(tree)} & _FORBIDDEN_PACKAGES


def test_ut_a_61_the_page_alone_imports_streamlit_and_the_backend_alone_fastapi() -> None:
    """The layers stay apart: ``ui -> api`` goes over HTTP only."""
    for path in U4:
        tops = {module.split(".")[0] for module in _imports(_tree(path))}
        if _name(path).startswith("ui/"):
            assert not tops & {"fastapi", "starlette", "sqlite3"}, _name(path)
        else:
            assert "streamlit" not in tops, _name(path)
        if not _name(path).startswith("api/"):
            assert "fastapi" not in tops, _name(path)


# --- UT-A-62 --------------------------------------------------------------------------------

_BUILTIN_CALLS = {"eval", "exec", "compile", "__import__"}
_SQL_CALLS = {"execute", "executemany", "executescript"}


@pytest.mark.parametrize("path", U4, ids=IDS)
def test_ut_a_62_no_code_is_run_from_text_no_sql_is_written_and_nothing_is_async(
    path: Path,
) -> None:
    """UT-A-62: no ``eval(``, ``exec(``, ``compile(``, no ``pickle``, no ``.execute(``, and
    no ``async def``. ``re.compile`` builds a pattern and is not the built-in ``compile``."""
    tree = _tree(path)

    for module in _imports(tree):
        assert module.split(".")[0] not in {"pickle", "marshal", "shelve", "dill"}, module
    for node in ast.walk(tree):
        assert not isinstance(node, ast.AsyncFunctionDef | ast.Await | ast.AsyncFor), _name(path)
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id not in _BUILTIN_CALLS, node.func.id
            if isinstance(node.func, ast.Attribute):
                assert node.func.attr not in _SQL_CALLS, ast.unparse(node.func)
                if node.func.attr == "compile":
                    assert ast.unparse(node.func.value) == "re", ast.unparse(node.func)
            for keyword in node.keywords:
                assert not (
                    keyword.arg == "shell"
                    and isinstance(keyword.value, ast.Constant)
                    and keyword.value.value
                ), "a process is never started through a shell"


# --- UT-A-63 --------------------------------------------------------------------------------

# Test code may name them: the test library, the local library, and the ten of FR-1.2.
_TICKERS = ("AAPL", "MSFT", "NVDA", "AMZN", "WMT", "COST", "KO", "NKE", "TSLA", "PFE")
_COMPANY_NAMES = (
    "Sample Company",
    "Apple",
    "Microsoft",
    "NVIDIA",
    "Amazon",
    "Walmart",
    "Costco",
    "Coca-Cola",
    "Coca Cola",
    "Nike",
    "Tesla",
    "Pfizer",
)


@pytest.mark.parametrize("path", U4, ids=IDS)
def test_ut_a_63_no_source_file_names_a_company(path: Path) -> None:
    """UT-A-63: no name and no ticker, in code, in a text, or in a comment."""
    text = path.read_text(encoding="utf-8")

    for ticker in _TICKERS:
        assert not re.search(rf"(?<![A-Za-z0-9_]){ticker}(?![A-Za-z0-9_])", text), ticker
    for name in _COMPANY_NAMES:
        assert not re.search(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])", text, re.I), name
    assert not re.search(r"(?<!\d)(19|20)\d{2}-\d{2}-\d{2}(?!\d)", text), "a fixed date"
