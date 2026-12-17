import random

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from pynput import keyboard  # noqa: E402

from starling.apprentice import recorder, space  # noqa: E402
from starling.apprentice.brain import Brain, load, save  # noqa: E402
from starling.apprentice.play import decide  # noqa: E402
from starling.apprentice.train import SEQ, clips, train  # noqa: E402


def spot(key):
    """A bright square on the right when the answer is D, on the left when it is A."""
    picture = np.zeros((space.FRAME_H, space.FRAME_W, 3), np.uint8)
    left = 96 if key == "d" else 16
    picture[28:44, left : left + 16] = 230
    return picture


def session(name, frames, tag="human", key="d"):
    held = np.array([k == key for k in space.KEYS], dtype=np.uint8)
    picture = spot(key)
    return recorder.save_session(name, [picture] * frames, [(held, 4, 4, 0, 0)] * frames, tag)


def test_growing_changes_nothing_he_does():
    torch.manual_seed(1)
    brain = Brain(16).eval()
    frames = torch.randint(0, 255, (1, 6, space.FRAME_H, space.FRAME_W, 3), dtype=torch.uint8)
    before, _ = brain(frames)
    after, _ = brain.grow(40)(frames)
    for name in before:
        assert torch.allclose(before[name], after[name], atol=1e-5), name
    with pytest.raises(ValueError):
        brain.grow(40)


def test_a_brain_survives_saving(tmp_path):
    brain = Brain(16)
    save(brain, tmp_path / "b.pt")
    same = load(tmp_path / "b.pt")
    assert all(torch.equal(a, b) for a, b in zip(brain.parameters(), same.parameters(), strict=True))


def test_clips_cover_short_sessions_and_weigh_corrections():
    session("clips", SEQ)
    session("clips", SEQ * 2, tag="fix")
    assert sorted(weight for weight, _ in clips(space.skill_dir("clips"))) == [1.0, 3.0, 3.0, 3.0]


def test_he_learns_which_key_goes_with_which_picture():
    torch.manual_seed(0)
    random.seed(0)
    session("lights", SEQ * 3, key="d")
    session("lights", SEQ * 3, key="a")
    first = train("lights", epochs=1, say=lambda _: None)
    last = train("lights", epochs=15, batch=2, say=lambda _: None)
    assert last < first
    assert "lights" in space.learned()
    brain = load(space.brain_file("lights")).eval()
    for key in ("d", "a"):
        picture = torch.as_tensor(np.stack([spot(key)] * 4))[None]
        assert decide(brain(picture)[0], temp=0)[0] == {key}


def test_skill_names_cannot_leave_the_skills_folder():
    for bad in ("../up", "a/b", "", "Mining"):
        with pytest.raises(SystemExit):
            space.skill_dir(bad)


def test_key_names_ignore_modifiers():
    code = keyboard.KeyCode.from_char
    assert recorder.key_name(code("W")) == "w"
    assert recorder.key_name(code("\x17")) == "w"  # Ctrl+W
    assert recorder.key_name(code("!")) == "1"  # Shift+1
    assert recorder.key_name(keyboard.Key.shift_r) == "shift"
    assert recorder.key_name(keyboard.Key.f8) == "f8"
