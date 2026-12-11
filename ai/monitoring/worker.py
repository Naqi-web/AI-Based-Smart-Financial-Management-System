"""One process-wide monitoring loop. It never calls Streamlit."""

from pathlib import Path
import threading

from database.errors import DatabaseError
from database.repositories._common import utc_now
from database.repositories.monitoring_repository import DEFAULT_INTERVAL_SECONDS
from database.services.monitoring_service import remember_failure, remember_success
from ai.monitoring.financial_monitor import run_check

WORKER_NAME = "sf-financial-monitor"
_LOCK = threading.Lock()
_STATE = {
    "thread": None,
    "stop": threading.Event(),
    "interval": float(DEFAULT_INTERVAL_SECONDS),
}


def ensure_started(interval: float = DEFAULT_INTERVAL_SECONDS) -> threading.Thread:
    """Start the monitoring loop once. Later calls return the same living thread."""
    if interval <= 0:
        raise ValueError("Monitoring interval must be greater than zero.")
    with _LOCK:
        living = _living_worker()
        if living is not None:
            return living
        stop = threading.Event()
        thread = threading.Thread(
            target=_loop,
            name=WORKER_NAME,
            args=(stop, interval),
            daemon=True,
        )
        _STATE["stop"] = stop
        _STATE["thread"] = thread
        _STATE["interval"] = float(interval)
        thread.start()
        return thread


def is_running() -> bool:
    """Return whether this process has a living monitoring thread."""
    with _LOCK:
        return _living_worker() is not None


def current_interval() -> float:
    """Return the interval used by the living worker, or the default."""
    with _LOCK:
        if _living_worker() is None:
            return float(DEFAULT_INTERVAL_SECONDS)
        return float(_STATE["interval"])


def stop_worker(timeout: float = 2) -> None:
    """Stop the loop. The application relies on process exit; tests call this."""
    with _LOCK:
        _STATE["stop"].set()
        thread = _STATE["thread"]
    if thread is not None and thread.is_alive():
        thread.join(timeout)
    with _LOCK:
        if _STATE["thread"] is thread:
            _STATE["thread"] = None


def execute_check(
    *,
    as_of=None,
    db_path: Path | None = None,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
) -> dict:
    """Run one check and record whether it finished. Exceptions stay inside this call."""
    path = _database_path(db_path)
    try:
        result = run_check(as_of=as_of, db_path=path)
    except DatabaseError as exc:
        _remember_problem(path, str(exc))
        return {"ok": False, "error": str(exc)}
    except Exception:
        message = "The monitoring check could not be completed."
        _remember_problem(path, message)
        return {"ok": False, "error": message}
    try:
        remember_success(result["checked_at"], interval_seconds=interval_seconds, db_path=path)
    except Exception:
        return {
            "ok": False,
            "error": "The monitoring check finished, but its status could not be saved.",
        }
    return {"ok": True, "result": result}


def _loop(stop: threading.Event, interval: float) -> None:
    while not stop.is_set():
        try:
            execute_check(interval_seconds=DEFAULT_INTERVAL_SECONDS)
        except Exception:
            pass
        if stop.wait(interval):
            return


def _living_worker() -> threading.Thread | None:
    thread = _STATE["thread"]
    if isinstance(thread, threading.Thread) and thread.is_alive():
        return thread
    for candidate in threading.enumerate():
        if candidate.name == WORKER_NAME and candidate.is_alive():
            return candidate
    return None


def _database_path(db_path: Path | None) -> Path:
    if db_path is not None:
        return Path(db_path)
    from config import settings

    return Path(settings.DATABASE_PATH)


def _remember_problem(db_path: Path, message: str) -> None:
    try:
        remember_failure(message, utc_now(), db_path=db_path)
    except Exception:
        return
