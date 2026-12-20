"""Request bodies. Shape is checked here; limits are checked in validation.py."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Empty(Strict):
    pass


class MoveRequest(Strict):
    joints: dict[str, float] | None = None
    xyz: tuple[float, float, float] | None = None
    speed: float | None = None

    @model_validator(mode="after")
    def exactly_one_target(self):
        if (self.joints is None) == (self.xyz is None):
            raise ValueError("give exactly one of 'joints' or 'xyz'")
        return self


class GripperRequest(Strict):
    state: Literal["open", "closed"]
