"""Static checks on the page of U4 and its look: UT-P-15 to UT-P-17."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import reporttrace.ui
from reporttrace import launcher
from reporttrace.api.schemas import Span
from reporttrace.ui import texts, theme

UI = Path(reporttrace.ui.__file__).resolve().parent
FILES = sorted(UI.glob("*.py"))
VIEW_FILES = [UI / name for name in ("views.py", "app.py", "theme.py")]


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _imports(tree: ast.AST) -> list[str]:
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names.append(node.module or "")
            names += [f"{node.module}.{alias.name}" for alias in node.names]
    return names


def _without_docstrings(tree: ast.Module) -> ast.Module:
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.FunctionDef | ast.ClassDef) and (
            node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            node.body[0] = ast.Pass()
    return tree


def test_the_page_has_its_six_modules() -> None:
    assert {path.name for path in FILES} == {
        "__init__.py",
        "app.py",
        "client.py",
        "state.py",
        "texts.py",
        "theme.py",
        "views.py",
    }


@pytest.mark.parametrize("path", FILES, ids=[path.name for path in FILES])
def test_ut_p_15_the_page_imports_only_its_own_modules_and_the_api_schemas(path: Path) -> None:
    """UT-P-15: nothing of ``reporttrace`` except ``reporttrace.api.schemas`` and ``ui``;
    no settings, no agent, no storage (BR-U4-6, BR-U4-99)."""
    tree = _tree(path)

    for module in _imports(tree):
        if module.split(".")[0] == "reporttrace":
            assert module == "reporttrace.ui" or module.startswith(
                ("reporttrace.ui.", "reporttrace.api.schemas")
            ), module
        assert module.split(".")[0] not in {"dotenv", "pydantic_settings", "sqlite3", "chromadb"}
    # Only the client reads the environment, and only through its two named variables.
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    names |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    names |= {node.arg for node in ast.walk(tree) if isinstance(node, ast.keyword) and node.arg}
    if path.name != "client.py":
        assert not names & {"environ", "getenv", "os"}
    assert not names & {"load_settings", "Settings", "load_dotenv", "dotenv_values"}
    assert not names & {"unsafe_allow_html", "unsafe_allow_javascript", "components", "pdf"}
    code = ast.unparse(_without_docstrings(tree))
    assert "<script" not in code.lower() and ".env" not in code.replace(".environ", "")


def test_ut_p_15_the_client_reads_two_variables_and_no_other() -> None:
    source = (UI / "client.py").read_text(encoding="utf-8")

    assert set(re.findall(r'"([A-Z][A-Z0-9_]{5,})"', source)) >= {
        "REPORTTRACE_BACKEND_URL",
        "REPORTTRACE_VIEWER_MODE",
    }
    read = re.findall(r"env\.get\((\w+)\)", source)
    assert sorted(read) == ["BACKEND_URL_VARIABLE", "VIEWER_MODE_VARIABLE"]
    assert "OPENAI" not in source and "SEC_USER_AGENT" not in source


_NUMBER_CALLS = {"float", "int", "Decimal", "round", "sum", "abs", "divmod", "pow", "complex"}


@pytest.mark.parametrize("path", VIEW_FILES, ids=[path.name for path in VIEW_FILES])
def test_ut_p_16_the_view_modules_never_turn_a_value_into_a_number(path: Path) -> None:
    """UT-P-16: no ``float(``, ``Decimal(``, ``round(``, and no arithmetic at all: the
    modules that draw hold no arithmetic operator and no augmented assignment, so no value
    of an answer or of a card can be computed with (BR-U4-60, BR-U4-88)."""
    tree = _tree(path)

    for module in _imports(tree):
        assert module.split(".")[0] not in {"decimal", "math", "statistics", "fractions"}
    for node in ast.walk(tree):
        assert not isinstance(node, ast.AugAssign), f"{path.name}:{node.lineno}"
        if isinstance(node, ast.BinOp):
            # ``A | B`` between two types is the one operator that these modules write.
            assert isinstance(node.op, ast.BitOr), (
                f"{path.name}:{node.lineno} holds an arithmetic operator"
            )
        if isinstance(node, ast.UnaryOp):
            assert isinstance(node.op, ast.Not), f"{path.name}:{node.lineno}"
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in _NUMBER_CALLS, f"{path.name}:{node.lineno} {node.func.id}"
        if isinstance(node, ast.Attribute):
            assert node.attr not in {"pdf", "format_map", "eval"}, node.attr


def _fixed_texts() -> dict[str, str]:
    found: dict[str, str] = {}
    for name, value in vars(texts).items():
        if not name.isupper():
            continue
        if isinstance(value, str):
            found[name] = value
        else:
            assert isinstance(value, tuple) and all(isinstance(item, str) for item in value), name
            found.update({f"{name}[{number}]": item for number, item in enumerate(value)})
    return found


def test_ut_p_17_every_fixed_text_is_english_text_in_plain_characters() -> None:
    """UT-P-17: plain printable characters, no emoji, and no text of another language."""
    found = _fixed_texts()

    assert len(found) > 150
    for name, value in found.items():
        assert value and (value == value.strip() or name == "YEARS_JOIN"), name
        assert value.isascii() and value.isprintable(), name
        assert "\t" not in value and "  " not in value, name
    assert texts.APP_NAME == "ReportTrace"
    assert texts.TAGLINE == "AI-Powered Financial Research Workspace"
    assert texts.LIBRARY_TOGGLE == "Report library"
    assert (texts.PART_ANSWER, texts.PART_FIGURES, texts.PART_QUOTES, texts.PART_GAPS) == (
        "Answer",
        "Figures",
        "What the company says",
        "Not found in the reports",
    )
    assert texts.EMPTY_GAPS == "Nothing is missing."
    assert texts.EVIDENCE_NOT_FOUND == "Evidence not found"
    assert texts.CELL_NOTHING == "Nothing found for this year."
    assert texts.MONTHS[0] == "Jan" and len(texts.MONTHS) == 12
    assert "uv run reporttrace" in texts.BACKEND_DOWN


def test_ut_p_17_the_words_in_braces_of_a_text_are_names() -> None:
    for name, value in _fixed_texts().items():
        for field in re.findall(r"\{([^}]*)\}", value):
            assert field.isidentifier(), (name, field)


@pytest.mark.parametrize("path", VIEW_FILES, ids=[path.name for path in VIEW_FILES])
def test_ut_p_17_the_drawing_modules_hold_no_sentence_of_their_own(path: Path) -> None:
    """Every text that the page shows comes from ``texts.py`` (BR-U4-79): a string of the
    drawing code is a key, a style name, markup, or a format, never a sentence."""
    if path.name == "theme.py":
        return  # markup and style rules only; its words are checked by the tests below
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue  # a docstring
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            words = re.findall(r"[A-Za-z]{3,}", node.value)
            if len(words) >= 4 and " " in node.value.strip():
                docstrings = {
                    ast.get_docstring(owner)
                    for owner in ast.walk(_tree(path))
                    if isinstance(owner, ast.FunctionDef | ast.ClassDef | ast.Module)
                }
                cleaned = " ".join(node.value.split())
                assert any(
                    text is not None and cleaned == " ".join(text.split()) for text in docstrings
                ), f"{path.name}:{node.lineno} {node.value!r}"


# --- The look -------------------------------------------------------------------------------


def test_the_launcher_passes_the_theme_of_the_page() -> None:
    """The launcher cannot import the page, so it holds the same options by itself."""
    assert tuple(launcher.THEME_OPTIONS) == theme.THEME_OPTIONS
    assert dict(theme.THEME_OPTIONS)["theme.base"] == "light"


def test_the_style_block_holds_styles_only_and_loads_nothing() -> None:
    style = theme.STYLE

    assert style.startswith("<style>") and style.endswith("</style>")
    for word in ("<script", "@import", "url(", "http://", "https://", "javascript:", "expression("):
        assert word not in style.lower()
    assert not re.search(r"[^\x00-\x7f]", style + theme.BRAND_MARK)
    # st.html removes <svg> in a browser, so the mark is plain elements drawn by the style.
    assert "<svg" not in theme.BRAND_MARK and "href" not in theme.BRAND_MARK
    assert 'class="rt-mark"' in theme.BRAND_MARK and ".rt-mark {" in style
    for colour in (theme.PAGE_BACKGROUND, theme.EVIDENCE, theme.MARK, theme.ROW_LINE):
        assert colour in style
    mark_rule = style.split(".rt-mark {", 1)[1].split("}", 1)[0]
    assert theme.BLUE in mark_rule and theme.BLUE in dict(theme.THEME_OPTIONS).values()


def test_markup_is_built_from_escaped_text_only() -> None:
    bad = '<script>alert(1)</script> $x$ & "q"'

    for markup in (
        theme.block(bad),
        theme.brand(bad),
        theme.scope(bad, bad, [bad], bad),
        theme.status(bad, "ready"),
        theme.fields([(bad, bad)]),
        theme.marked_passage(bad, mark=Span(start=0, end=8)),
    ):
        assert "<script>" not in markup and "&lt;script&gt;" in markup
    assert theme.scope(None, None, [], "No report selected").count("<span") == 1
    assert theme.label("$5 *a* _b_ [c] <d> :e: `f` #g ~h |i \\j") == (
        "\\$5 \\*a\\* \\_b\\_ \\[c\\] \\<d\\> \\:e\\: \\`f\\` \\#g \\~h \\|i \\\\j"
    )
    assert theme.label("FY2030 (ended Dec 31, 2030)") == "FY2030 (ended Dec 31, 2030)"


def test_the_card_marks_exactly_the_validated_characters() -> None:
    text = "Total revenues 1,250 1,100\nNet <income> 300"

    def span(start: int, end: int) -> Span:
        return Span(start=start, end=end)

    whole = theme.marked_passage(text)
    assert "<mark>" not in whole and "rt-row" not in whole
    assert theme.marked_passage(text, mark=span(27, 30)).count("<mark>Net</mark>") == 1
    cell = theme.marked_passage(text, row=span(0, 26), cell=span(15, 20))
    assert '<span class="rt-row">Total revenues <mark>1,250</mark> 1,100</span>' in cell
    assert "rt-plain" in theme.marked_passage(text, plain=True)
    # Positions that do not fit the text mark nothing; a cell needs its row.
    for options in (
        {"mark": span(27, 300)},
        {"mark": span(9, 9)},
        {"cell": span(15, 20)},
        {"row": span(30, 500)},
    ):
        plain = theme.marked_passage(text, **options)
        assert "<mark>" not in plain and "rt-row" not in plain
    outside = theme.marked_passage(text, row=span(0, 26), mark=span(27, 30))
    assert "rt-row" in outside and "<mark>" not in outside
    # No character of the text is changed.
    import html

    stripped = re.sub(r"<[^>]+>", "", cell)
    assert html.unescape(stripped) == text
