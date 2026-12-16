"""The launcher with doubles for the outside world (UT-L-01 to UT-L-10).

No test starts a process, binds a port of the product, sends a request to a service, waits
real time, or reads the real ``.env``. A guard makes a real process start fail the test.
"""

from __future__ import annotations

import ast
import importlib
import io
import os
import socket
import subprocess
import sys
import tomllib
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import httpx
import pytest

from reporttrace import launcher
from reporttrace.settings import Settings, SettingsError
from tests.conftest import TEST_KEY, make_settings

REPO_ROOT = Path(__file__).resolve().parents[2]
PAGE_SCRIPT = Path(launcher.__file__).resolve().parent / "ui" / "app.py"
HEALTH_URL = "http://127.0.0.1:8000/api/health"
SECRET_NAMES = {"OPENAI_API_KEY", "OPENAI_BASE_URL", "SEC_USER_AGENT"}
SCRIPTS = {
    "reporttrace": "reporttrace.launcher:main",
    "reporttrace-ingest": "reporttrace.ingestion.cli:main",
    "reporttrace-eval": "reporttrace.evaluation.cli:main",
}

OK_HEALTH: dict[str, object] = {
    "status": "ok",
    "questions_enabled": True,
    "companies": 2,
    "reports": 6,
    "problems": [],
}
PROBLEM = {
    "code": "LIBRARY_MISSING",
    "message": "The report library was not found.",
    "recovery": "Build it with the ingest command, then start ReportTrace again.",
}
DEGRADED_HEALTH: dict[str, object] = {
    "status": "degraded",
    "questions_enabled": False,
    "companies": 0,
    "reports": 0,
    "problems": [PROBLEM],
}


class Clock:
    """A clock that moves only when a double moves it."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeProcess:
    """A process double. It ends when it is asked to, unless it is ``stubborn``."""

    def __init__(
        self,
        exit_code: int | None = None,
        *,
        stubborn: bool = False,
        on_timeout: Callable[[float], None] | None = None,
    ) -> None:
        self.exit_code = exit_code
        self.stubborn = stubborn
        self.on_timeout = on_timeout
        self.calls: list[str] = []
        self.wait_timeouts: list[float | None] = []

    def end(self, exit_code: int) -> None:
        """The process ends by itself."""
        self.exit_code = exit_code

    def poll(self) -> int | None:
        return self.exit_code

    def terminate(self) -> None:
        self.calls.append("terminate")
        if not self.stubborn and self.exit_code is None:
            self.exit_code = 1

    def kill(self) -> None:
        self.calls.append("kill")
        self.exit_code = -9

    def wait(self, timeout: float | None = None) -> int:
        self.calls.append("wait")
        self.wait_timeouts.append(timeout)
        if self.exit_code is None:
            if self.on_timeout is not None:
                self.on_timeout(timeout or 0.0)
            raise subprocess.TimeoutExpired("double", timeout or 0.0)
        return self.exit_code


class World:
    """Doubles for everything outside the launcher: ports, processes, health, and time.

    ``health`` holds the answers of the health request in order; the last one repeats.
    Unless a test sets ``on_sleep``, Ctrl+C is pressed at the first wait after the page
    started, so that a run ends.
    """

    def __init__(
        self,
        *,
        health: Sequence[Mapping[str, object] | None] = (OK_HEALTH,),
        taken_ports: Sequence[int] = (),
        backend: FakeProcess | None = None,
        page: FakeProcess | None = None,
        cannot_start: str | None = None,
    ) -> None:
        self.health = list(health)
        self.taken_ports = set(taken_ports)
        self.processes = {"backend": backend or FakeProcess(), "page": page or FakeProcess()}
        self.cannot_start = cannot_start
        self.clock = Clock()
        self.events: list[str] = []
        self.sleeps: list[float] = []
        self.health_urls: list[str] = []
        self.commands: dict[str, list[str]] = {}
        self.environments: dict[str, Mapping[str, str] | None] = {}
        self.on_sleep: Callable[[], None] = self.press_ctrl_c_when_running
        self.out = io.StringIO()

    @property
    def backend(self) -> FakeProcess:
        return self.processes["backend"]

    @property
    def page(self) -> FakeProcess:
        return self.processes["page"]

    @property
    def text(self) -> str:
        return self.out.getvalue()

    def press_ctrl_c(self) -> None:
        raise KeyboardInterrupt

    def press_ctrl_c_when_running(self) -> None:
        if "start page" in self.events:
            raise KeyboardInterrupt

    def port_is_free(self, port: int) -> bool:
        self.events.append(f"port {port}")
        return port not in self.taken_ports

    def popen(self, command: Sequence[str], env: Mapping[str, str] | None) -> FakeProcess:
        name = "backend" if "uvicorn" in command else "page"
        assert name not in self.commands, f"the {name} was started twice"
        self.events.append(f"start {name}")
        if name == self.cannot_start:
            raise FileNotFoundError(2, "No such file", "/home/somebody/secret-folder/python")
        self.commands[name] = list(command)
        self.environments[name] = env
        return self.processes[name]

    def get_health(self, url: str) -> Mapping[str, object] | None:
        self.events.append("health")
        self.health_urls.append(url)
        return self.health.pop(0) if len(self.health) > 1 else self.health[0]

    def sleep(self, seconds: float) -> None:
        assert len(self.sleeps) < 1000, "the launcher never stopped waiting"
        self.events.append("sleep")
        self.sleeps.append(seconds)
        self.clock.advance(seconds)
        self.on_sleep()

    def run(self, settings: Settings, environ: Mapping[str, str] | None = None) -> int:
        return launcher.run(
            settings,
            environ={"PATH": "kept"} if environ is None else environ,
            popen=self.popen,
            port_is_free=self.port_is_free,
            get_health=self.get_health,
            sleep=self.sleep,
            clock=self.clock,
            out=self.out,
        )


@pytest.fixture(autouse=True)
def real_starts(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Make the start of a real process fail the test; return the attempts that were made."""
    attempts: list[object] = []

    def refuse(*args: object, **kwargs: object) -> None:
        attempts.append(args)
        raise AssertionError("a test tried to start a real process")

    monkeypatch.setattr(subprocess, "Popen", refuse)
    return attempts


def _options(arguments: Sequence[str]) -> dict[str, str]:
    """The ``--name value`` pairs of a command as a mapping; every name stands once."""
    assert len(arguments) % 2 == 0
    names = list(arguments[0::2])
    assert all(name.startswith("--") for name in names)
    assert len(set(names)) == len(names)
    return dict(zip(names, arguments[1::2], strict=True))


def _scripts() -> dict[str, str]:
    with (REPO_ROOT / "pyproject.toml").open("rb") as file:
        scripts: dict[str, str] = tomllib.load(file)["project"]["scripts"]
    return scripts


# --- UT-L-01: the two commands ----------------------------------------------------------------


def test_ut_l_01_backend_command_is_uvicorn_with_the_factory(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, backend_port=8123)
    assert launcher.backend_command(settings) == [
        sys.executable,
        "-m",
        "uvicorn",
        "reporttrace.api.app:create_app",
        "--factory",
        "--host",
        "127.0.0.1",
        "--port",
        "8123",
    ]


def test_ut_l_01_page_command_is_streamlit_run_with_the_page_file(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, page_port=8456)
    command = launcher.page_command(settings)
    assert command[:5] == [sys.executable, "-m", "streamlit", "run", str(PAGE_SCRIPT)]
    options = _options(command[5:])
    assert options["--server.address"] == "127.0.0.1"
    assert options["--server.port"] == "8456"
    assert options["--browser.gatherUsageStats"] == "false"  # usage statistics off
    assert options["--client.toolbarMode"] == "minimal"
    assert "--server.headless" not in options


def test_ut_l_01_page_command_passes_the_theme(settings: Settings) -> None:
    assert launcher.THEME_OPTIONS == (
        ("theme.base", "light"),
        ("theme.primaryColor", "#2a54bb"),
        ("theme.backgroundColor", "#f3f6fa"),
        ("theme.secondaryBackgroundColor", "#ffffff"),
        ("theme.textColor", "#13243d"),
        ("theme.font", "sans serif"),
    )
    options = _options(launcher.page_command(settings)[5:])
    for name, value in launcher.THEME_OPTIONS:
        assert options[f"--{name}"] == value


def test_ut_l_01_page_command_asks_for_no_email_address(settings: Settings) -> None:
    """UT-L-01, an option beside the design: the first start must not stop at a question."""
    options = _options(launcher.page_command(settings)[5:])
    assert options["--server.showEmailPrompt"] == "false"


def test_ut_l_01_run_starts_the_two_commands_with_the_ports_of_the_settings(
    settings: Settings,
) -> None:
    world = World()
    world.run(settings)
    assert world.commands == {
        "backend": launcher.backend_command(settings),
        "page": launcher.page_command(settings),
    }
    assert world.commands["backend"][-2:] == ["--port", "8000"]
    assert _options(world.commands["page"][5:])["--server.port"] == "8501"
    assert world.environments["backend"] is None  # the backend inherits the environment


@pytest.mark.parametrize(
    ("environ", "headless"),
    [
        ({}, False),
        ({"REPORTTRACE_NO_BROWSER": "1"}, True),
        ({"REPORTTRACE_NO_BROWSER": "0"}, False),
        ({"REPORTTRACE_NO_BROWSER": "true"}, False),
    ],
)
def test_ut_l_01_the_browser_opens_unless_no_browser_is_1(
    settings: Settings, environ: dict[str, str], headless: bool
) -> None:
    world = World()
    world.run(settings, environ)
    options = _options(world.commands["page"][5:])
    assert options.get("--server.headless") == ("true" if headless else None)
    assert launcher.page_command(settings, headless=True)[-2:] == ["--server.headless", "true"]


def test_ut_l_01_a_process_is_started_without_a_shell(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    class Recorder:
        def __init__(self, *args: object, **kwargs: object) -> None:
            calls.append((args, kwargs))

    monkeypatch.setattr(subprocess, "Popen", Recorder)
    process = launcher.start_process(("python", "-V"), {"NAME": "value"})
    launcher.start_process(["python", "-V"])
    assert isinstance(process, Recorder)
    # A list of arguments and the environment, and nothing else: no shell keyword.
    assert calls[0] == ((["python", "-V"],), {"env": {"NAME": "value"}})
    assert calls[1] == ((["python", "-V"],), {"env": None})  # inherits the environment


def test_ut_l_01_the_module_never_asks_for_a_shell() -> None:
    tree = ast.parse(Path(launcher.__file__).read_text(encoding="utf-8"))
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    called = {ast.unparse(call.func) for call in calls}
    assert "shell" not in {keyword.arg for call in calls for keyword in call.keywords}
    assert {name for name in called if name.startswith("subprocess.")} == {"subprocess.Popen"}
    assert not called & {"os.system", "os.popen", "os.startfile"}


# --- UT-L-02: the environment of the page -----------------------------------------------------


def test_ut_l_02_page_environment_has_the_backend_address_and_no_secret(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, backend_port=8123)
    environ = {
        "PATH": "kept",
        "OPENAI_API_KEY": TEST_KEY,
        "OPENAI_BASE_URL": "https://api.example.test",
        "SEC_USER_AGENT": "ReportTrace tests test@example.test",
        "REPORTTRACE_VIEWER_MODE": "text",
        "REPORTTRACE_BACKEND_URL": "http://stale.example.test",
    }
    before = dict(environ)
    assert launcher.page_environment(environ, settings) == {
        "PATH": "kept",
        "REPORTTRACE_VIEWER_MODE": "text",
        "REPORTTRACE_BACKEND_URL": "http://127.0.0.1:8123",
    }
    assert environ == before  # a copy: the environment of the launcher is not changed


def test_ut_l_02_secret_names_are_matched_without_regard_to_case(settings: Settings) -> None:
    environ = {
        "openai_api_key": TEST_KEY,
        "OpenAI_Base_Url": "https://api.example.test",
        "Sec_User_Agent": "ReportTrace tests test@example.test",
        "reporttrace_backend_url": "http://stale.example.test",
        "Path": "kept",
    }
    assert launcher.page_environment(environ, settings) == {
        "Path": "kept",
        "REPORTTRACE_BACKEND_URL": "http://127.0.0.1:8000",
    }


def test_ut_l_02_run_gives_the_page_its_environment_and_prints_none_of_it(
    settings: Settings,
) -> None:
    environ = {
        "OPENAI_API_KEY": TEST_KEY,
        "OPENAI_BASE_URL": "https://api.example.test",
        "SEC_USER_AGENT": "ReportTrace tests test@example.test",
        "REPORTTRACE_VIEWER_MODE": "text",
        "MARKER": "marker-value-123",
    }
    world = World()
    world.run(settings, environ)
    assert world.environments["page"] == {
        "REPORTTRACE_VIEWER_MODE": "text",
        "MARKER": "marker-value-123",
        "REPORTTRACE_BACKEND_URL": "http://127.0.0.1:8000",
    }
    for value in environ.values():
        assert value not in world.text


def test_ut_l_02_without_an_environment_run_copies_the_one_of_the_launcher(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", TEST_KEY)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.example.test")
    monkeypatch.setenv("SEC_USER_AGENT", "ReportTrace tests test@example.test")
    monkeypatch.setenv("REPORTTRACE_VIEWER_MODE", "text")
    world = World()
    launcher.run(
        settings,
        popen=world.popen,
        port_is_free=world.port_is_free,
        get_health=world.get_health,
        sleep=world.sleep,
        clock=world.clock,
        out=world.out,
    )
    page_env = world.environments["page"]
    assert page_env is not None
    # Only names are compared, so that a failure never shows the real environment.
    assert sorted(name for name in page_env if name.upper() in SECRET_NAMES) == []
    assert page_env.get("REPORTTRACE_BACKEND_URL") == "http://127.0.0.1:8000"
    assert page_env.get("REPORTTRACE_VIEWER_MODE") == "text"
    expected = {name for name in os.environ if name.upper() not in SECRET_NAMES}
    assert set(page_env) == expected | {"REPORTTRACE_BACKEND_URL"}
    assert "OPENAI_API_KEY" in os.environ  # the environment of the launcher is not changed


# --- UT-L-03: wrong settings ------------------------------------------------------------------


def test_ut_l_03_wrong_settings_are_named_and_nothing_starts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, real_starts: list[object]
) -> None:
    monkeypatch.chdir(tmp_path)  # no .env file here: the real one is never read
    for name in SECRET_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", TEST_KEY)
    monkeypatch.setenv("BACKEND_PORT", "not-a-number")
    runs: list[object] = []
    monkeypatch.setattr(launcher, "run", lambda *args, **kwargs: runs.append(args))
    out = io.StringIO()

    assert launcher.main([], out=out) == 1

    text = out.getvalue()
    assert "OPENAI_BASE_URL is missing" in text
    assert "SEC_USER_AGENT is missing" in text
    assert "BACKEND_PORT" in text
    assert TEST_KEY not in text and "not-a-number" not in text  # names, never values
    assert runs == [] and real_starts == []


def test_ut_l_03_the_message_of_the_settings_is_printed_as_it_is(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    message = "Invalid settings: OPENAI_API_KEY is missing. Copy .env.example to .env."

    def loader() -> Settings:
        raise SettingsError(message)

    runs: list[object] = []
    monkeypatch.setattr(launcher, "run", lambda *args, **kwargs: runs.append(args))
    out = io.StringIO()
    assert launcher.main([], settings_loader=loader, out=out) == 1
    assert out.getvalue() == message + "\n"
    assert runs == []


# --- UT-L-04: a taken port --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("taken", "named", "not_named"),
    [
        ((8000,), ["Port 8000 (BACKEND_PORT)"], ["8501"]),
        ((8501,), ["Port 8501 (PAGE_PORT)"], ["8000"]),
        ((8000, 8501), ["Port 8000 (BACKEND_PORT)", "Port 8501 (PAGE_PORT)"], []),
    ],
)
def test_ut_l_04_a_taken_port_is_named_and_nothing_starts(
    settings: Settings, taken: tuple[int, ...], named: list[str], not_named: list[str]
) -> None:
    world = World(taken_ports=taken)
    assert world.run(settings) == 1
    for text in named:
        assert text in world.text
    for text in not_named:
        assert text not in world.text
    assert world.events == ["port 8000", "port 8501"]  # no process, no health request
    assert world.commands == {}


def test_ut_l_04_the_two_ports_must_differ(tmp_path: Path) -> None:
    """UT-L-04, a case beside the design: one port for both could never work."""
    world = World()
    assert world.run(make_settings(tmp_path, backend_port=8100, page_port=8100)) == 1
    assert "BACKEND_PORT and PAGE_PORT are both 8100" in world.text
    assert world.events == []


def test_ut_l_04_the_port_check_binds_a_socket_for_a_moment() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as holder:
        holder.bind(("127.0.0.1", 0))
        holder.listen(1)
        port = holder.getsockname()[1]
        assert launcher.local_port_is_free(port) is False
    assert launcher.local_port_is_free(port) is True
    assert launcher.local_port_is_free(port) is True  # the check itself left nothing bound


# --- UT-L-05: the health wait -----------------------------------------------------------------


def test_ut_l_05_the_page_starts_only_after_the_health_request_answers(
    settings: Settings,
) -> None:
    world = World(health=[None, None, OK_HEALTH])
    world.run(settings)
    assert world.events[:9] == [
        "port 8000",
        "port 8501",
        "start backend",
        "health",
        "sleep",
        "health",
        "sleep",
        "health",
        "start page",
    ]
    assert world.sleeps[:2] == [0.5, 0.5]
    assert set(world.health_urls) == {HEALTH_URL}


def test_ut_l_05_when_the_time_limit_passes_the_backend_is_stopped(settings: Settings) -> None:
    world = World(health=[None])
    assert world.run(settings) == 1
    assert world.sleeps == [0.5] * 120  # one request every 0.5 seconds for 60 seconds
    assert world.clock.now == 60.0
    assert "The backend did not answer the health check within 60 seconds." in world.text
    assert "start page" not in world.events
    assert world.backend.calls == ["terminate", "wait"] and world.backend.poll() is not None


def test_ut_l_05_when_the_backend_ends_first_the_start_fails(settings: Settings) -> None:
    world = World(health=[None])

    def end_at_the_second_wait() -> None:
        if len(world.sleeps) == 2:
            world.backend.end(3)

    world.on_sleep = end_at_the_second_wait
    assert world.run(settings) == 1
    assert "The backend ended before it was ready (exit code 3)." in world.text
    assert world.events.count("health") == 2 and "start page" not in world.events
    assert world.backend.calls == []  # it had ended: nothing was left to stop


@pytest.mark.parametrize(
    ("failing", "backend_calls"), [("backend", []), ("page", ["terminate", "wait"])]
)
def test_ut_l_05_a_process_that_cannot_be_started_fails_the_start(
    settings: Settings, failing: str, backend_calls: list[str]
) -> None:
    """UT-L-05, the same rule (BR-U4-116): a failed start leaves nothing running."""
    world = World(cannot_start=failing)
    assert world.run(settings) == 1
    assert f"The {failing} process could not be started (FileNotFoundError)." in world.text
    assert "secret-folder" not in world.text  # no path of the laptop is shown
    assert "page" not in world.commands
    assert world.backend.calls == backend_calls


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (httpx.Response(200, json=OK_HEALTH), OK_HEALTH),
        (httpx.Response(503, json=OK_HEALTH), None),
        (httpx.Response(200, text="not json"), None),
        (httpx.Response(200, json=["ok"]), None),
    ],
)
def test_ut_l_05_one_health_request_gives_the_answer_or_none(
    response: httpx.Response, expected: dict[str, object] | None
) -> None:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, str(request.url)))
        return response

    transport = httpx.MockTransport(handler)
    assert launcher.fetch_health(HEALTH_URL, transport=transport) == expected
    assert seen == [("GET", HEALTH_URL)]


def test_ut_l_05_a_backend_that_is_not_up_yet_gives_none() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    assert launcher.fetch_health(HEALTH_URL, transport=httpx.MockTransport(handler)) is None


def test_ut_l_05_the_health_request_stays_on_the_laptop(monkeypatch: pytest.MonkeyPatch) -> None:
    """UT-L-05: the proxy settings of the system are not used for the request."""
    options: dict[str, object] = {}
    real_client = httpx.Client

    def client(**kwargs: Any) -> httpx.Client:
        options.update(kwargs)
        return real_client(**kwargs)

    monkeypatch.setattr(httpx, "Client", client)
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=OK_HEALTH))
    assert launcher.fetch_health(HEALTH_URL, transport=transport) == OK_HEALTH
    assert options["trust_env"] is False


# --- UT-L-06: a problem of the library --------------------------------------------------------


def test_ut_l_06_a_problem_is_printed_with_its_way_to_recover_and_the_page_starts(
    settings: Settings,
) -> None:
    world = World(health=[DEGRADED_HEALTH])
    assert world.run(settings) == 0  # the page ran until the Ctrl+C of the double
    assert "Status: degraded. Companies: 0. Reports: 0. Questions: disabled." in world.text
    assert "Problem: The report library was not found." in world.text
    assert (
        "To recover: Build it with the ingest command, then start ReportTrace again." in world.text
    )
    assert "start page" in world.events
    assert world.text.index("To recover:") < world.text.index("http://127.0.0.1:8501")


def test_ut_l_06_the_status_of_a_ready_backend_is_printed(settings: Settings) -> None:
    world = World()
    world.run(settings)
    assert "Status: ok. Companies: 2. Reports: 6. Questions: enabled." in world.text
    assert "Problem:" not in world.text and "To recover:" not in world.text


@pytest.mark.parametrize(
    "health",
    [
        {},
        {
            "status": 7,
            "companies": "many",
            "reports": True,
            "questions_enabled": "yes",
            "problems": "none",
        },
        {"problems": [None, "text", {"message": 5, "recovery": None}, {"message": "  "}]},
    ],
)
def test_ut_l_06_an_answer_of_another_shape_is_read_without_an_error(
    settings: Settings, health: dict[str, object]
) -> None:
    world = World(health=[health])
    assert world.run(settings) == 0
    expected = "Status: unknown. Companies: unknown. Reports: unknown. Questions: unknown."
    assert expected in world.text
    assert "Problem:" not in world.text and "To recover:" not in world.text
    assert "start page" in world.events


def test_ut_l_06_a_secret_in_a_problem_text_is_not_printed(settings: Settings) -> None:
    problem = {
        "message": f"The key {TEST_KEY} was refused.",
        "recovery": "Ask https://api.example.test\nfor a new one.",
    }
    world = World(health=[{"status": "degraded", "problems": [problem]}])
    world.run(settings)
    assert TEST_KEY not in world.text and "https://api.example.test" not in world.text
    assert "Problem: The key [hidden] was refused." in world.text
    assert "To recover: Ask [hidden] for a new one." in world.text


# --- UT-L-07: Ctrl+C --------------------------------------------------------------------------


def test_ut_l_07_ctrl_c_stops_both_processes_and_returns_0(settings: Settings) -> None:
    world = World()
    assert world.run(settings) == 0
    assert "http://127.0.0.1:8501" in world.text  # the address of the page was printed
    for process in world.processes.values():
        assert process.calls == ["terminate", "wait"]  # asked to end, and it ended
        assert process.poll() is not None


def test_ut_l_07_ctrl_c_during_the_health_wait_stops_the_backend_and_returns_0(
    settings: Settings,
) -> None:
    world = World(health=[None])
    world.on_sleep = world.press_ctrl_c
    assert world.run(settings) == 0
    assert world.backend.calls == ["terminate", "wait"]
    assert "start page" not in world.events


# --- UT-L-08: a process ends by itself --------------------------------------------------------


@pytest.mark.parametrize(
    ("ended", "other", "exit_code"), [("backend", "page", 3), ("page", "backend", 0)]
)
def test_ut_l_08_when_one_process_ends_by_itself_the_other_is_stopped(
    settings: Settings, ended: str, other: str, exit_code: int
) -> None:
    world = World()
    world.on_sleep = lambda: world.processes[ended].end(exit_code)
    assert world.run(settings) == 2
    assert f"The {ended} ended by itself (exit code {exit_code})." in world.text
    assert world.processes[ended].calls == []
    assert world.processes[other].calls == ["terminate", "wait"]
    assert world.processes[other].poll() is not None


def test_ut_l_08_an_error_of_the_launcher_leaves_nothing_running(settings: Settings) -> None:
    """UT-L-08, the same rule: whatever ends the wait, both processes are stopped."""
    world = World()

    def fail() -> None:
        raise RuntimeError("an error of the launcher")

    world.on_sleep = fail
    with pytest.raises(RuntimeError):
        world.run(settings)
    for process in world.processes.values():
        assert process.calls == ["terminate", "wait"]


# --- UT-L-09: the stop by force ---------------------------------------------------------------


def test_ut_l_09_a_process_that_does_not_end_is_ended_by_force_after_the_wait(
    settings: Settings,
) -> None:
    world = World(page=FakeProcess(stubborn=True))
    assert world.run(settings) == 0
    assert world.page.calls == ["terminate", "wait", "kill", "wait"]
    assert world.page.wait_timeouts[0] == 5.0
    assert world.page.poll() is not None
    assert world.backend.calls == ["terminate", "wait"]  # it ended when asked: no force


def test_ut_l_09_the_wait_of_5_seconds_is_for_all_processes_together() -> None:
    clock = Clock()
    first = FakeProcess(stubborn=True, on_timeout=clock.advance)
    second = FakeProcess(stubborn=True, on_timeout=clock.advance)
    launcher.stop_processes([first, second], clock=clock)
    assert first.wait_timeouts[0] == 5.0 and second.wait_timeouts[0] == 0.0
    assert first.calls == second.calls == ["terminate", "wait", "kill", "wait"]


def test_ut_l_09_a_process_that_already_ended_is_left_alone() -> None:
    ended = FakeProcess(exit_code=0)
    launcher.stop_processes([ended], clock=Clock())
    assert ended.calls == []


def test_ut_l_09_a_second_ctrl_c_ends_the_wait_and_the_stop_is_by_force() -> None:
    def press_ctrl_c(seconds: float) -> None:
        raise KeyboardInterrupt

    first = FakeProcess(stubborn=True, on_timeout=press_ctrl_c)
    second = FakeProcess(stubborn=True)
    launcher.stop_processes([first, second], clock=Clock())
    assert first.calls == ["terminate", "wait", "kill", "wait"]
    assert second.calls == ["terminate", "kill", "wait"]  # no wait before the force


# --- UT-L-10: the commands of pyproject.toml --------------------------------------------------


def test_ut_l_10_pyproject_still_names_the_three_commands() -> None:
    assert _scripts() == SCRIPTS


@pytest.mark.parametrize("command", ["reporttrace", "reporttrace-eval"])
def test_ut_l_10_the_command_points_to_a_function_that_exists(command: str) -> None:
    module_name, _, function_name = _scripts()[command].partition(":")
    function = getattr(importlib.import_module(module_name), function_name)
    assert callable(function)
    if command == "reporttrace":
        assert function is launcher.main


def test_ut_l_10_main_returns_the_exit_code_of_the_run(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UT-L-10: the command ends with the code that ``run`` gives."""
    runs: list[tuple[Settings, dict[str, object]]] = []

    def fake_run(given: Settings, **kwargs: object) -> int:
        runs.append((given, kwargs))
        return 2

    monkeypatch.setattr(launcher, "run", fake_run)
    monkeypatch.setattr(sys, "argv", ["reporttrace"])
    out = io.StringIO()
    assert launcher.main(settings_loader=lambda: settings, out=out) == 2
    assert runs == [(settings, {"out": out})]
    assert out.getvalue() == ""


@pytest.mark.parametrize(
    ("argv", "exit_code"), [(["--help"], 0), (["-h"], 0), (["--port", "9000"], 1)]
)
def test_ut_l_10_an_argument_prints_the_usage_and_starts_nothing(
    argv: list[str], exit_code: int
) -> None:
    """UT-L-10, a case beside the design: the command takes no argument."""

    def loader() -> Settings:
        raise AssertionError("the settings were loaded")

    out = io.StringIO()
    assert launcher.main(argv, settings_loader=loader, out=out) == exit_code
    assert out.getvalue().startswith("Usage: uv run reporttrace")
