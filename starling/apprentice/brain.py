"""A skill's brain: eyes that report where things are -> GRU memory -> key, look and button heads.

Imitating a player mostly means knowing where small things are relative to each
other, so each vision channel is reduced to the point it responds to (a spatial
softmax) instead of being averaged over the screen.

It starts with random weights and learns by imitating you, then improves from
your corrections (the DAgger loop). `grow()` widens the memory when a skill
stops improving, without changing anything it already does.
"""

from __future__ import annotations

from pathlib import Path

import torch
from torch import nn

from starling.apprentice.space import KEYS, MOUSE_BINS

CHANNELS = 32
FEATURES = CHANNELS * 3  # an x, a y and a strength for each channel


def _block(inputs: int, outputs: int, kernel: int, stride: int) -> nn.Sequential:
    return nn.Sequential(
        nn.Conv2d(inputs, outputs, kernel, stride, kernel // 2), nn.GroupNorm(8, outputs), nn.LeakyReLU()
    )


class Eyes(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.see = nn.Sequential(
            _block(3, 32, 5, 2), _block(32, 64, 3, 2), _block(64, 64, 3, 1), nn.Conv2d(64, CHANNELS, 3, 1, 1)
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        seen = self.see(x)
        _, _, height, width = seen.shape
        focus = seen.flatten(2).softmax(-1).reshape(seen.shape)
        at_x = (focus.sum(2) * torch.linspace(-1, 1, width, device=x.device)).sum(-1)
        at_y = (focus.sum(3) * torch.linspace(-1, 1, height, device=x.device)).sum(-1)
        return torch.cat([at_x, at_y, seen.amax((2, 3)) / 10], 1)


class Brain(nn.Module):
    def __init__(self, hidden: int = 256) -> None:
        super().__init__()
        self.eyes = Eyes()  # looks at 3 x 72 x 128
        self._build(hidden)

    def _build(self, hidden: int) -> None:
        self.hidden = hidden
        self.memory = nn.GRU(FEATURES, hidden, batch_first=True)
        self.keys = nn.Linear(hidden, len(KEYS))  # which keys are held, any number at once
        self.mx = nn.Linear(hidden, len(MOUSE_BINS))  # look left or right
        self.my = nn.Linear(hidden, len(MOUSE_BINS))  # look up or down
        self.btn = nn.Linear(hidden, 2)  # left and right mouse button

    def forward(self, frames: torch.Tensor, state: torch.Tensor | None = None):
        """frames: batch, time, height, width, 3 as uint8."""
        batch, steps = frames.shape[:2]
        x = frames.float().div(255).permute(0, 1, 4, 2, 3).flatten(0, 1)
        out, state = self.memory(self.eyes(x).reshape(batch, steps, -1), state)
        return {name: getattr(self, name)(out) for name in ("keys", "mx", "my", "btn")}, state

    @torch.no_grad()
    def grow(self, new_hidden: int) -> Brain:
        """Add memory units. The old ones keep their weights and ignore the new
        ones until training says otherwise, so behavior is identical at first."""
        old, o = self.state_dict(), self.hidden
        if new_hidden <= o:
            raise ValueError(f"memory is already {o}; grow to something larger")
        self._build(new_hidden)
        gru = self.memory
        for gate in range(3):  # a GRU stacks its reset, update and new gates
            to = slice(gate * new_hidden, gate * new_hidden + o)
            at = slice(gate * o, gate * o + o)
            gru.weight_hh_l0[to] = 0
            gru.weight_hh_l0[to, :o] = old["memory.weight_hh_l0"][at]
            for name in ("weight_ih_l0", "bias_ih_l0", "bias_hh_l0"):
                getattr(gru, name)[to] = old[f"memory.{name}"][at]
        for name in ("keys", "mx", "my", "btn"):
            head = getattr(self, name)
            head.weight[:] = 0
            head.weight[:, :o] = old[f"{name}.weight"]
            head.bias[:] = old[f"{name}.bias"]
        return self


def save(brain: Brain, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"hidden": brain.hidden, "state": brain.state_dict()}, path)


def load(path: Path) -> Brain:
    saved = torch.load(path, map_location="cpu", weights_only=True)
    brain = Brain(saved["hidden"])
    brain.load_state_dict(saved["state"])
    return brain
