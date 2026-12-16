"""The one-command launcher: ``uv run reporttrace`` (C14).

The flow is Section 8 of the business logic model of U4 (BR-U4-116 to BR-U4-119):

1. load the settings;
2. check that the two ports are free on 127.0.0.1;
3. start the backend;
4. wait until ``GET /api/health`` answers;
5. print the status, and every problem of the library with its way to recover;
6. start the page;
7. wait until Ctrl+C or until one of the two processes ends;
8. stop what still runs.

Both processes are started with the running interpreter and without a shell, and both
listen on 127.0.0.1 only (BR-U4-14, BR-U4-117). The page process gets no secret (BR-U4-99).
The launcher prints plain sentences. It never prints a value of a secret setting and never
prints the environment.
"""

from __future__ import annotations

import contextlib
import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Protocol, TextIO

import httpx

from reporttrace.settings import Settings, SettingsError, load_settings

LOCAL_ADDRESS = "127.0.0.1"
BACKEND_APP = "reporttrace.api.app:create_app"
HEALTH_PATH = "/api/health"

HEALTH_WAIT_SECONDS = 60.0
HEALTH_INTERVAL_SECONDS = 0.5
HEALTH_CONNECT_TIMEOUT_SECONDS = 0.5
HEALTH_READ_TIMEOUT_SECONDS = 2.0
WATCH_INTERVAL_SECONDS = 0.5
FORCE_KILL_WAIT_SECONDS = 5.0

EXIT_STOPPED = 0  # after Ctrl+C
EXIT_START_FAILED = 1
EXIT_PROCESS_ENDED = 2  # the backend or the page ended by itself

BACKEND_URL_VARIABLE = "REPORTTRACE_BACKEND_URL"
NO_BROWSER_VARIABLE = "REPORTTRACE_NO_BROWSER"
SECRET_VARIABLES = ("OPENAI_API_KEY", "OPENAI_BASE_URL", "SEC_USER_AGENT")

# The colours of the page. ``ui/theme.py`` holds the same palette for its style block.
THEME_OPTIONS: tuple[tuple[str, str], ...] = (
    ("theme.base", "light"),
    ("theme.primaryColor", "#2a54bb"),
    ("theme.backgroundColor", "#f3f6fa"),
    ("theme.secondaryBackgroundColor", "#ffffff"),
    ("theme.textColor", "#13243d"),
    ("theme.font", "sans serif"),
)
# No usage statistics (BR-U4-104), no developer menu, and no question for an e-mail address
# in the terminal, which would hold up the first start on a laptop.
PAGE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("browser.gatherUsageStats", "false"),
    ("client.toolbarMode", "minimal"),
    ("server.showEmailPrompt", "false"),
)

USAGE = (
    "Usage: uv run reporttrace\n"
    "It starts the backend and the page of ReportTrace on this laptop and takes no argument. "
    "The settings come from .env. Press Ctrl+C to stop it."
)
HIDDEN = "[hidden]"


class ChildProcess(Protocol):
    """What the launcher needs of a started process. ``subprocess.Popen`` has it."""

    def poll(self) -> int | None: ...

    def wait(self, timeout: float | None = None) -> int: ...

    def terminate(self) -> None: ...

    def kill(self) -> None: ...


StartProcess = Callable[[Sequence[str], Mapping[str, str] | None], ChildProcess]
GetHealth = Callable[[str], Mapping[str, object] | None]


class StartFailed(RuntimeError):
    """The start cannot go on. The message says why and holds no value of a setting."""


# --- Addresses, commands, and the environment of the page -------------------------------------


def backend_url(settings: Settings) -> str:
    """The address of the backend, which the page gets as ``REPORTTRACE_BACKEND_URL``."""
    return f"http://{LOCAL_ADDRESS}:{settings.backend_port}"


def page_url(settings: Settings) -> str:
    """The address of the page, which the launcher prints."""
    return f"http://{LOCAL_ADDRESS}:{settings.page_port}"


def page_script() -> Path:
    """The file of the page. It is only named here, never imported (BR-U4-6)."""
    return Path(__file__).resolve().parent / "ui" / "app.py"


def backend_command(settings: Settings) -> list[str]:
    """The command of the backend: uvicorn with the app factory (BR-U4-117)."""
    return [
        sys.executable,
        "-m",
        "uvicorn",
        BACKEND_APP,
        "--factory",
        "--host",
        LOCAL_ADDRESS,
        "--port",
        str(settings.backend_port),
    ]


def page_command(settings: Settings, *, headless: bool = False) -> list[str]:
    """The command of the page: Streamlit with its start options (BR-U4-117).

    With ``headless`` Streamlit does not open the browser.
    """
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(page_script()),
        "--server.address",
        LOCAL_ADDRESS,
        "--server.port",
        str(settings.page_port),
    ]
    for name, value in (*PAGE_OPTIONS, *THEME_OPTIONS):
        command += [f"--{name}", value]
    if headless:
        command += ["--server.headless", "true"]
    return command


def page_environment(environ: Mapping[str, str], settings: Settings) -> dict[str, str]:
    """The environment of the page process: a copy without the secrets (BR-U4-99).

    The names are compared without regard to case, because Windows does so and because the
    settings are read that way. Every other variable is passed on, ``REPORTTRACE_VIEWER_MODE``
    among them.
    """
    replaced = {*SECRET_VARIABLES, BACKEND_URL_VARIABLE}
    env = {name: value for name, value in environ.items() if name.upper() not in replaced}
    env[BACKEND_URL_VARIABLE] = backend_url(settings)
    return env


# --- The outside world: ports, the health request, processes ----------------------------------


def local_port_is_free(port: int) -> bool:
    """Whether the port can be bound on 127.0.0.1 now. The socket is closed at once."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if sys.platform == "win32":
            # Windows lets a second socket bind a port in use unless this option is set.
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            # Without it a port that was closed a moment ago still counts as taken.
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((LOCAL_ADDRESS, port))
        except OSError:
            return False
    return True


def fetch_health(
    url: str, *, transport: httpx.BaseTransport | None = None
) -> dict[str, object] | None:
    """Ask the backend for its health once. ``None`` means that it did not answer yet.

    The proxy settings of the system are not used: this request must stay on the laptop.
    ``transport`` exists for tests.
    """
    timeout = httpx.Timeout(HEALTH_READ_TIMEOUT_SECONDS, connect=HEALTH_CONNECT_TIMEOUT_SECONDS)
    try:
        with httpx.Client(timeout=timeout, trust_env=False, transport=transport) as client:
            response = client.get(url)
            if response.status_code != httpx.codes.OK:
                return None
            answer = response.json()
    except (httpx.HTTPError, ValueError):
        return None
    return answer if isinstance(answer, dict) else None


def start_process(command: Sequence[str], env: Mapping[str, str] | None = None) -> ChildProcess:
    """Start one process without a shell. Without ``env`` it inherits the environment."""
    # The command is a list built in this module from constants and from the two port
    # numbers of the settings, and no shell reads it.
    return subprocess.Popen(list(command), env=None if env is None else dict(env))  # noqa: S603


def stop_processes(
    processes: Iterable[ChildProcess],
    *,
    wait_seconds: float = FORCE_KILL_WAIT_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    """Stop every process that still runs (BR-U4-118).

    Each one is asked to end; after ``wait_seconds`` in all, what still runs is ended by
    force. A second Ctrl+C during the wait ends it by force at once.
    """
    running = [process for process in processes if process.poll() is None]
    with contextlib.suppress(KeyboardInterrupt):
        for process in running:
            with contextlib.suppress(OSError):
                process.terminate()
        deadline = clock() + wait_seconds
        for process in running:
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=max(0.0, deadline - clock()))
    for process in running:
        if process.poll() is None:
            with contextlib.suppress(OSError):
                process.kill()
            with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                process.wait(timeout=wait_seconds)


# --- The steps of the flow --------------------------------------------------------------------


def port_problems(settings: Settings, port_is_free: Callable[[int], bool]) -> list[str]:
    """One sentence for each reason why the two ports cannot be used (BR-U4-116)."""
    if settings.backend_port == settings.page_port:
        return [
            f"BACKEND_PORT and PAGE_PORT are both {settings.backend_port}. Give the backend "
            "and the page two different ports, then start ReportTrace again."
        ]
    ports = (("BACKEND_PORT", settings.backend_port), ("PAGE_PORT", settings.page_port))
    return [
        f"Port {port} ({name}) is already in use on {LOCAL_ADDRESS}. Stop the program that "
        f"uses it, or set {name} to a free port, then start ReportTrace again."
        for name, port in ports
        if not port_is_free(port)
    ]


def wait_for_health(
    backend: ChildProcess,
    url: str,
    *,
    get_health: GetHealth,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
) -> Mapping[str, object]:
    """Ask the backend for its health until it answers (step 4).

    Raise ``StartFailed`` when the backend ends first or when the time limit passes.
    """
    deadline = clock() + HEALTH_WAIT_SECONDS
    while True:
        exit_code = backend.poll()
        if exit_code is not None:
            raise StartFailed(
                f"The backend ended before it was ready (exit code {exit_code}). "
                "Its own messages above say why."
            )
        health = get_health(url)
        if health is not None:
            return health
        if clock() >= deadline:
            raise StartFailed(
                "The backend did not answer the health check within "
                f"{HEALTH_WAIT_SECONDS:.0f} seconds."
            )
        sleep(HEALTH_INTERVAL_SECONDS)


def status_lines(health: Mapping[str, object], secrets: Sequence[str] = ()) -> list[str]:
    """What the launcher prints about the health answer (step 5, BR-U4-119).

    The answer is read as a plain mapping: every field may be missing or of another type.
    """
    status = health.get("status")
    shown = status if isinstance(status, str) and status in ("ok", "degraded") else "unknown"
    lines = [
        f"The backend is ready. Status: {shown}. Companies: {_count(health.get('companies'))}. "
        f"Reports: {_count(health.get('reports'))}. "
        f"Questions: {_switch(health.get('questions_enabled'))}."
    ]
    problems = health.get("problems")
    problem_lines: list[str] = []
    for problem in problems if isinstance(problems, list) else []:
        if not isinstance(problem, Mapping):
            continue
        for label, key in (("Problem", "message"), ("To recover", "recovery")):
            text = problem.get(key)
            if isinstance(text, str) and text.strip():
                problem_lines.append(f"{label}: {_printable(text, secrets)}")
    if problem_lines:
        problem_lines.append("The page starts all the same and shows the same message.")
    return lines + problem_lines


def wait_for_exit(
    processes: Sequence[tuple[str, ChildProcess]], *, sleep: Callable[[float], None]
) -> tuple[str, int]:
    """Wait until one of the processes ends; return its name and its exit code (step 7)."""
    while True:
        for name, process in processes:
            exit_code = process.poll()
            if exit_code is not None:
                return name, exit_code
        sleep(WATCH_INTERVAL_SECONDS)


def run(
    settings: Settings,
    *,
    environ: Mapping[str, str] | None = None,
    popen: StartProcess = start_process,
    port_is_free: Callable[[int], bool] = local_port_is_free,
    get_health: GetHealth = fetch_health,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    out: TextIO | None = None,
) -> int:
    """Steps 2 to 8 of the flow; return the exit code.

    The keyword arguments stand for the outside world. Tests pass doubles, so that no test
    starts a process, binds a port of the product, sends a request, or waits.
    """
    stream = out if out is not None else sys.stdout
    env = os.environ if environ is None else environ

    def say(text: str) -> None:
        print(text, file=stream, flush=True)

    problems = port_problems(settings, port_is_free)
    if problems:
        for problem in problems:
            say(f"ReportTrace cannot start. {problem}")
        return EXIT_START_FAILED

    started: list[ChildProcess] = []
    try:
        say(f"Starting the backend on {backend_url(settings)}.")
        backend = _start("backend", popen, backend_command(settings), None)
        started.append(backend)
        health = wait_for_health(
            backend,
            backend_url(settings) + HEALTH_PATH,
            get_health=get_health,
            sleep=sleep,
            clock=clock,
        )
        for line in status_lines(health, _secret_values(settings)):
            say(line)
        headless = env.get(NO_BROWSER_VARIABLE) == "1"
        page = _start(
            "page",
            popen,
            page_command(settings, headless=headless),
            page_environment(env, settings),
        )
        started.append(page)
        say(f"The page of ReportTrace is at {page_url(settings)}.")
        say("Press Ctrl+C here to stop ReportTrace.")
        name, exit_code = wait_for_exit((("backend", backend), ("page", page)), sleep=sleep)
        say(f"The {name} ended by itself (exit code {exit_code}).")
        result = EXIT_PROCESS_ENDED
    except StartFailed as error:
        say(f"ReportTrace cannot start. {error}")
        result = EXIT_START_FAILED
    except KeyboardInterrupt:
        say("Ctrl+C was pressed.")
        result = EXIT_STOPPED
    finally:
        # Whatever happened, an error of this code included, nothing is left running.
        stop_processes(started, clock=clock)
    say("ReportTrace has stopped.")
    return result


def main(
    argv: Sequence[str] | None = None,
    *,
    settings_loader: Callable[[], Settings] = load_settings,
    out: TextIO | None = None,
) -> int:
    """Entry point of ``uv run reporttrace``.

    Exit code 0 after Ctrl+C, 1 when the start failed, 2 when the backend or the page ended
    by itself (BR-U4-118).
    """
    stream = out if out is not None else sys.stdout
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments:
        print(USAGE, file=stream)
        return EXIT_STOPPED if arguments[0] in ("-h", "--help") else EXIT_START_FAILED
    try:
        settings = settings_loader()
    except SettingsError as error:
        # The message of U0 names the variables and never a value (BR-U4-13).
        print(error, file=stream)
        return EXIT_START_FAILED
    return run(settings, out=stream)


# --- Helpers ----------------------------------------------------------------------------------


def _start(
    name: str, popen: StartProcess, command: Sequence[str], env: Mapping[str, str] | None
) -> ChildProcess:
    try:
        return popen(command, env)
    except OSError as error:
        # The text of the error can hold a path of the laptop, so only its kind is shown.
        raise StartFailed(
            f"The {name} process could not be started ({type(error).__name__})."
        ) from None


def _secret_values(settings: Settings) -> tuple[str, ...]:
    return (
        settings.openai_api_key.get_secret_value(),
        settings.openai_base_url,
        settings.sec_user_agent,
    )


def _count(value: object) -> str:
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return "unknown"


def _switch(value: object) -> str:
    if isinstance(value, bool):
        return "enabled" if value else "disabled"
    return "unknown"


def _printable(text: str, secrets: Sequence[str]) -> str:
    """A text of the health answer as one ASCII line without the value of a secret setting."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, HIDDEN)
    return " ".join(text.split()).encode("ascii", "replace").decode("ascii")


if __name__ == "__main__":  # pragma: no cover - the command line
    sys.exit(main())
