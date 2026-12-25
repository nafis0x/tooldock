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


@dataclass(frozen=True)
class Tool:
    """One tool: its name, instructions for the AI, inputs and code."""

    name: str
    description: str
    arguments: type[Arguments]
    run: Callable

    def schema(self) -> dict:
        """Describe the inputs, leaving out titles to save tokens."""
        return _without_titles(self.arguments.model_json_schema())


def _without_titles(schema):
    if isinstance(schema, dict):
        return {
            key: _without_titles(value)
            for key, value in schema.items()
            if not (key == "title" and isinstance(value, str))
        }
    if isinstance(schema, list):
        return [_without_titles(item) for item in schema]
    return schema
