"""Train a skill on every recording of it. Your corrections count three times."""

from __future__ import annotations

import random
from collections.abc import Callable
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from starling import config, resources
from starling.apprentice.brain import Brain, load, save
from starling.apprentice.space import brain_file, skill_dir

SEQ = 32  # frames per training clip, about 1.6 seconds
CORRECTION_WEIGHT = 3.0
FIELDS = ("frames", "keys", "mx", "my", "lmb", "rmb")


def clips(folder: Path):
    """(weight, clip) pairs: half-overlapping windows over each recording."""
    for path in sorted(folder.glob("*.npz")):
        with np.load(path) as file:
            session = {name: file[name] for name in FIELDS}
        weight = CORRECTION_WEIGHT if path.name.startswith("fix") else 1.0
        for start in range(0, len(session["frames"]) - SEQ + 1, SEQ // 2):
            yield weight, {name: values[start : start + SEQ] for name, values in session.items()}


def loss_for(brain: Brain, batch: list, device: str) -> torch.Tensor:
    def stack(name: str, dtype=torch.long) -> torch.Tensor:
        return torch.as_tensor(np.stack([clip[name] for _, clip in batch])).to(device, dtype)

    weights = torch.tensor([weight for weight, _ in batch], device=device)
    out, _ = brain(stack("frames", torch.uint8))
    buttons = torch.stack([stack("lmb", torch.float), stack("rmb", torch.float)], -1)
    each = (
        F.binary_cross_entropy_with_logits(out["keys"], stack("keys", torch.float), reduction="none").mean((1, 2))
        + F.cross_entropy(out["mx"].transpose(1, 2), stack("mx"), reduction="none").mean(1)
        + F.cross_entropy(out["my"].transpose(1, 2), stack("my"), reduction="none").mean(1)
        + F.binary_cross_entropy_with_logits(out["btn"], buttons, reduction="none").mean((1, 2))
    )
    return (each * weights).sum() / weights.sum()


def train(name: str, epochs: int = 30, grow: int = 0, batch: int = 8, say: Callable[[str], None] = print) -> float:
    """Returns the last epoch's average loss."""
    data = list(clips(skill_dir(name)))
    if not data:
        raise SystemExit(f"Nothing to learn from yet. Show him first: starling teach {name}")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu":
        torch.set_num_threads(resources.plan(config.load()).threads)
    path = brain_file(name)
    brain = load(path) if path.exists() else Brain()
    if grow:
        brain.grow(grow)
        say(f"memory grown to {grow}")
    brain.to(device).train()
    optimizer = torch.optim.AdamW(brain.parameters(), lr=3e-3)
    say(f"{len(data)} clips on {device}")
    average = 0.0
    for epoch in range(epochs):
        random.shuffle(data)
        total = 0.0
        for i in range(0, len(data), batch):
            part = data[i : i + batch]
            loss = loss_for(brain, part, device)
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(brain.parameters(), 1.0)
            optimizer.step()
            total += loss.item() * len(part)
        average = total / len(data)
        say(f"epoch {epoch + 1}/{epochs}: loss {average:.4f}")
    save(brain.cpu(), path)
    return average
