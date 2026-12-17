import os
import tempfile

# Before anything imports starling: never touch the real ~/.starling from a test.
os.environ["STARLING_HOME"] = tempfile.mkdtemp(prefix="starling-test-")

import pytest

from starling import halt


@pytest.fixture(autouse=True)
def fresh_stop_signal():
    halt.clear()
    yield
    halt.clear()
