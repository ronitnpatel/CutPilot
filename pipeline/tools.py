"""Allowlisted, job-local tools. The model selects IDs, never executable code or files."""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from threading import Lock
from time import perf_counter

from .multimodal import Evidence, Route
from .source import UserError

SEARCH = {
    "search_transcript": "transcript",
    "expand_transcript": "transcript",
    "search_visual_frames": "visual",
    "analyze_audio": "audio",
}


@dataclass(frozen=True)
class Call:
    name: str
    argument: str
    origin: str = "Router"

    def __post_init__(self):
        if not isinstance(self.argument, str):
            raise TypeError("Expected a string tool argument.")
        if self.name == "retrieve_dialogue":
            if self.argument not in ("before", "after"):
                raise ValueError("Expected a side of the proposed cut.")
        elif self.name in SEARCH:
            Route(SEARCH[self.name], self.argument)
        else:
            raise ValueError("Unknown tool.")


@dataclass
class Result:
    hits: list[Evidence] = field(default_factory=list)
    frames: int | None = None
    guided: int | None = None
    dialogue: str = ""
    error: str = ""

    def summary(self, name):
        if self.error:
            return self.error
        if name == "retrieve_dialogue":
            return self.dialogue or "No adjacent dialogue."
        prefix = ""
        if self.frames is not None:
            count = self.frames if self.guided is None else self.guided
            prefix = f"{count} frames · "
        return (
            prefix
            + f"{len(self.hits)} "
            + ("match" if len(self.hits) == 1 else "matches")
        )


class Tools:
    """Only invoke handlers bound to this request. Only the coordinator merges results."""

    def __init__(self, emit):
        self.emit = emit
        self.start = perf_counter()
        self.lock = Lock()
        self.calls = 0
        self.workers = (
            1
            if (os.getenv("CUTPILOT_WORKERS") == "1" or (os.cpu_count() or 1) < 4)
            else 2
        )

    def invoke(self, call, handlers, candidate=None):
        role = "Editor" if candidate is not None else "Scout"
        if call.name not in handlers or (call.name == "retrieve_dialogue") != (
            role == "Editor"
        ):
            raise ValueError("Tool unavailable for this step.")
        with self.lock:
            self.calls += 1
            trace = {
                "id": self.calls,
                "name": call.name,
                "argument": call.argument,
                "origin": call.origin,
                "startedMs": round((perf_counter() - self.start) * 1000, 2),
            }
            self.emit(
                "Orchestrator",
                role,
                f"{call.origin} selected {call.name}.",
                candidate,
                kind="tool_start",
                tool=trace,
            )
        try:
            result = handlers[call.name](call.argument)
        except (TimeoutError, subprocess.TimeoutExpired):
            result = Result(error="Timed out.")
        except UserError as exc:
            result = Result(error=str(exc))
        except Exception as exc:  # noqa: BLE001 - isolate native model and decoder errors
            # Isolate backend failures without leaking local paths into replay files.
            print(f"{call.name}: {exc!r}", file=sys.stderr)
            result = Result(error="Tool failed. Check the model and source media.")
        ended = round((perf_counter() - self.start) * 1000, 2)
        summary = result.summary(call.name)
        with self.lock:
            self.emit(
                "Orchestrator",
                role,
                f"{call.name} · {summary}",
                candidate,
                kind="tool_error" if result.error else "tool_end",
                tool={**trace, "endedMs": ended, "output": summary},
            )
        return result

    def batch(self, calls, handlers):
        if len({c.name for c in calls}) != len(calls):
            raise ValueError("Duplicate tool in a batch.")
        if self.workers == 1 or len(calls) < 2:
            return {c.name: self.invoke(c, handlers) for c in calls}
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            futures = {pool.submit(self.invoke, c, handlers): c.name for c in calls}
            return {futures[f]: f.result() for f in as_completed(futures)}
