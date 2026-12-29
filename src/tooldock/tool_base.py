"""The building blocks shared by all tools."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Workspace = Annotated[str, Field(description="Folder ID from workspace_list")]


class Arguments(BaseModel):
    """The inputs of a tool. Unknown inputs are refused."""

    model_config = ConfigDict(extra="forbid")


@dataclass
class Result:
    """What a tool returns, plus the full size of its source for the savings estimate."""

    data: dict
    source: tuple[str, int] | None = None
    run_id: str | None = None  # The run this is about, so Activity can show what it cost.


@dataclass(frozen=True)
class Tool:
    """One tool: its name, instructions for the AI, inputs and code."""

    name: str
    description: str
    arguments: type[Arguments]
    run: Callable
    # AI apps use these four hints to decide when to ask the user, so they must be right.
    # Codex, for example, checks each call that is not read-only, which takes seconds.
    read_only: bool = False
    can_destroy: bool = False  # Such as deleting or changing a file, or ending a program.
    same_when_repeated: bool = False  # Calling it twice does no more than calling it once.
    reaches_outside: bool = False  # Such as the internet or files outside the allowed folder.

    def schema(self) -> dict:
        """Describe the inputs in few tokens. ToolDock checks the limits itself."""
        schema = _shorten(self.arguments.model_json_schema())
        schema.pop("additionalProperties", None)
        return schema


LEFT_OUT = {"minLength", "maxLength", "minItems", "maxItems", "minimum", "maximum"}


def _shorten(schema):
    if isinstance(schema, list):
        return [_shorten(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    options = schema.get("anyOf", [])
    if {"type": "null"} in options and len(options) == 2:  # An input that may be left out.
        schema = {**next(item for item in options if item != {"type": "null"}), **schema}
        del schema["anyOf"]
    return {
        key: _shorten(value)
        for key, value in schema.items()
        if key not in LEFT_OUT
        and not (key == "title" and isinstance(value, str))
        and not (key == "default" and not value)
    }
