"""Tool registry. Each tool is a name + a description for the model + a JSON schema + a handler.

A new tool is added by decorating a function with @register(...). The pipeline, GET /tools
and the argument validator all read from this one table, so they can never disagree.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .auth import Caller
from .data_store import Dataset, Store


@dataclass(frozen=True)
class Context:
    """What a handler gets: the store (for actions) and the already-authenticated caller."""
    store: Store
    caller: Caller

    @property
    def ds(self) -> Dataset:
        return self.store.data  # read at call time: /reset swaps the dataset object


Handler = Callable[[Context, dict], dict]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: dict
    handler: Handler


TOOLS: dict[str, Tool] = {}


def register(name: str, description: str, schema: dict) -> Callable[[Handler], Handler]:
    def decorator(fn: Handler) -> Handler:
        if name in TOOLS:
            raise ValueError(f"tool {name!r} registered twice")
        TOOLS[name] = Tool(name, description, schema, fn)
        return fn
    return decorator
