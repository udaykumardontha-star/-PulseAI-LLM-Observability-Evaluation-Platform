from __future__ import annotations

import atexit
import contextvars
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import wraps
import inspect
import os
from queue import Empty, Queue
from threading import Event, Thread
import time
from typing import Any, Callable, ParamSpec, TypeVar
from uuid import uuid4

import httpx

P = ParamSpec("P")
R = TypeVar("R")

session_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "pulseai_session_id", default=None
)
user_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("pulseai_user_id", default=None)


@dataclass
class PulseConfig:
    endpoint: str = field(default_factory=lambda: os.getenv("PULSEAI_ENDPOINT", "http://localhost:8000"))
    api_key: str = field(default_factory=lambda: os.getenv("PULSEAI_API_KEY", "dev-key"))
    enabled: bool = field(default_factory=lambda: os.getenv("PULSEAI_DISABLED", "0") != "1")
    timeout: float = 4.0
    max_queue: int = 10_000


_config = PulseConfig()
_queue: Queue[dict[str, Any]] = Queue(maxsize=_config.max_queue)
_stop = Event()
_worker: Thread | None = None


def configure(
    *,
    endpoint: str | None = None,
    api_key: str | None = None,
    enabled: bool | None = None,
    timeout: float | None = None,
) -> None:
    if endpoint is not None:
        _config.endpoint = endpoint.rstrip("/")
    if api_key is not None:
        _config.api_key = api_key
    if enabled is not None:
        _config.enabled = enabled
    if timeout is not None:
        _config.timeout = timeout
    _ensure_worker()


def set_context(*, session_id: str | None = None, user_id: str | None = None) -> None:
    if session_id is not None:
        session_id_var.set(session_id)
    if user_id is not None:
        user_id_var.set(user_id)


def flush(timeout: float = 5.0) -> None:
    deadline = time.time() + timeout
    while not _queue.empty() and time.time() < deadline:
        time.sleep(0.05)


def trace(
    *,
    project: str,
    tags: list[str] | None = None,
    name: str | None = None,
    model: str | None = None,
    provider: str | None = None,
    session_id: str | None = None,
    user_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        if inspect.iscoroutinefunction(func):

            @wraps(func)
            async def async_wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                started_at = _now()
                start = time.perf_counter()
                prompt = _extract_prompt(func, args, kwargs)
                try:
                    result = await func(*args, **kwargs)
                    _enqueue_success(
                        result,
                        project,
                        name or func.__name__,
                        prompt,
                        model,
                        provider,
                        tags,
                        metadata,
                        session_id,
                        user_id,
                        started_at,
                        start,
                    )
                    return result
                except Exception as exc:
                    _enqueue_error(
                        exc,
                        project,
                        name or func.__name__,
                        prompt,
                        model,
                        provider,
                        tags,
                        metadata,
                        session_id,
                        user_id,
                        started_at,
                        start,
                    )
                    raise

            return async_wrapper

        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            started_at = _now()
            start = time.perf_counter()
            prompt = _extract_prompt(func, args, kwargs)
            try:
                result = func(*args, **kwargs)
                _enqueue_success(
                    result,
                    project,
                    name or func.__name__,
                    prompt,
                    model,
                    provider,
                    tags,
                    metadata,
                    session_id,
                    user_id,
                    started_at,
                    start,
                )
                return result
            except Exception as exc:
                _enqueue_error(
                    exc,
                    project,
                    name or func.__name__,
                    prompt,
                    model,
                    provider,
                    tags,
                    metadata,
                    session_id,
                    user_id,
                    started_at,
                    start,
                )
                raise

        return wrapper

    return decorator


def _enqueue_success(
    result: Any,
    project: str,
    name: str,
    prompt: str,
    model: str | None,
    provider: str | None,
    tags: list[str] | None,
    metadata: dict[str, Any] | None,
    session_id: str | None,
    user_id: str | None,
    started_at: str,
    start: float,
) -> None:
    usage = _extract_usage(result)
    response_text = _extract_response(result)
    model_name = model or _get_attr(result, "model") or "unknown"
    event = {
        "id": str(uuid4()),
        "project": project,
        "name": name,
        "prompt": prompt,
        "response": response_text,
        "model": model_name,
        "provider": provider or _infer_provider(model_name),
        "input_tokens": usage["input_tokens"],
        "output_tokens": usage["output_tokens"],
        "total_tokens": usage["total_tokens"],
        "cost_usd": _estimate_cost(model_name, usage["input_tokens"], usage["output_tokens"]),
        "latency_ms": round((time.perf_counter() - start) * 1000, 2),
        "status": "success",
        "session_id": session_id or session_id_var.get(),
        "user_id": user_id or user_id_var.get(),
        "tags": tags or [],
        "metadata": metadata or {},
        "started_at": started_at,
    }
    _enqueue(event)


def _enqueue_error(
    exc: Exception,
    project: str,
    name: str,
    prompt: str,
    model: str | None,
    provider: str | None,
    tags: list[str] | None,
    metadata: dict[str, Any] | None,
    session_id: str | None,
    user_id: str | None,
    started_at: str,
    start: float,
) -> None:
    model_name = model or "unknown"
    _enqueue(
        {
            "id": str(uuid4()),
            "project": project,
            "name": name,
            "prompt": prompt,
            "response": None,
            "model": model_name,
            "provider": provider or _infer_provider(model_name),
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "cost_usd": 0,
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "session_id": session_id or session_id_var.get(),
            "user_id": user_id or user_id_var.get(),
            "tags": tags or [],
            "metadata": metadata or {},
            "started_at": started_at,
        }
    )


def _enqueue(event: dict[str, Any]) -> None:
    if not _config.enabled:
        return
    _ensure_worker()
    try:
        _queue.put_nowait(event)
    except Exception:
        pass


def _ensure_worker() -> None:
    global _worker
    if _worker and _worker.is_alive():
        return
    _worker = Thread(target=_sender_loop, name="pulseai-sender", daemon=True)
    _worker.start()


def _sender_loop() -> None:
    with httpx.Client(timeout=_config.timeout) as client:
        while not _stop.is_set():
            try:
                event = _queue.get(timeout=0.25)
            except Empty:
                continue
            try:
                client.post(
                    f"{_config.endpoint.rstrip('/')}/api/traces",
                    json=event,
                    headers={"X-PulseAI-Key": _config.api_key},
                )
            except Exception:
                pass
            finally:
                _queue.task_done()


def _extract_prompt(func: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    try:
        bound = inspect.signature(func).bind_partial(*args, **kwargs)
        for key in ("prompt", "messages", "input", "query"):
            if key in bound.arguments:
                return _stringify_prompt(bound.arguments[key])
    except Exception:
        pass
    return _stringify_prompt(args[0]) if args else ""


def _stringify_prompt(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(str(item.get("content", item)) if isinstance(item, dict) else str(item) for item in value)
    return str(value)


def _extract_usage(result: Any) -> dict[str, int]:
    usage = _get_attr(result, "usage") or {}
    input_tokens = _get_attr(usage, "prompt_tokens") or _get_attr(usage, "input_tokens") or 0
    output_tokens = _get_attr(usage, "completion_tokens") or _get_attr(usage, "output_tokens") or 0
    total_tokens = _get_attr(usage, "total_tokens") or 0
    total_tokens = total_tokens or input_tokens + output_tokens
    return {
        "input_tokens": int(input_tokens or 0),
        "output_tokens": int(output_tokens or 0),
        "total_tokens": int(total_tokens or 0),
    }


def _extract_response(result: Any) -> str:
    if isinstance(result, str):
        return result
    choices = _get_attr(result, "choices")
    if choices:
        message = _get_attr(choices[0], "message")
        content = _get_attr(message, "content") if message else None
        if content:
            return str(content)
    content = _get_attr(result, "content")
    if isinstance(content, list) and content:
        return str(_get_attr(content[0], "text") or content[0])
    return str(result)


def _get_attr(obj: Any, key: str) -> Any:
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def _infer_provider(model: str) -> str:
    if model.startswith("gpt"):
        return "openai"
    if model.startswith("claude"):
        return "anthropic"
    return "unknown"


def _estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    prices = {
        "gpt-4o": (0.005, 0.015),
        "gpt-4o-mini": (0.00015, 0.0006),
        "claude-3-5-sonnet": (0.003, 0.015),
        "claude-3-haiku": (0.00025, 0.00125),
    }
    input_price, output_price = prices.get(model, (0.001, 0.002))
    return round((input_tokens / 1000 * input_price) + (output_tokens / 1000 * output_price), 6)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _shutdown() -> None:
    flush(timeout=2)
    _stop.set()


_ensure_worker()
atexit.register(_shutdown)
