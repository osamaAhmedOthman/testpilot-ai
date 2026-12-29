"""The fixed set of actions the model may choose from."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["tap", "type", "scroll_down", "scroll_up", "back", "done"]
    index: int | None = Field(
        default=None,
        description="Element index for tap or optional focused EditText for type",
    )
    text: str | None = Field(
        default=None,
        max_length=100,
        description="Printable ASCII, only for type",
    )

    @model_validator(mode="after")
    def check_fields(self) -> "Action":
        if self.action == "tap" and self.index is None:
            raise ValueError("index is required for tap")
        if self.action not in ("tap", "type") and self.index is not None:
            raise ValueError("index is only allowed for tap or type")
        if (self.action == "type") != bool(self.text):
            raise ValueError("text is required for type and forbidden otherwise")
        if self.text is not None and not all(" " <= char <= "~" for char in self.text):
            raise ValueError("text must be printable ASCII")
        if self.text is not None and "%s" in self.text:
            raise ValueError("text cannot contain '%s'")
        return self
