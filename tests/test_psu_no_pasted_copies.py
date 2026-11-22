"""The supply driver once held a pasted block: ten methods written twice, the second copy
replacing the first without a word. The second ``is_connected`` was a guarded method, so
``if psu.is_connected:`` was true even when nothing was connected."""
from __future__ import annotations

import ast
import inspect

from labscpi import psu_scpi


def test_no_class_of_the_supply_driver_defines_a_method_twice():
    twice = []
    for cls in ast.walk(ast.parse(inspect.getsource(psu_scpi))):
        if isinstance(cls, ast.ClassDef):
            names = [node.name for node in cls.body if isinstance(node, ast.FunctionDef)]
            twice += [f"{cls.name}.{name}" for name in sorted(set(names)) if names.count(name) > 1]
    assert twice == []


def test_a_supply_says_whether_it_is_connected():
    psu = psu_scpi.PowerSupply("X", rm=psu_scpi.MockResourceManager())
    assert psu.is_connected is False        # nothing opened yet
    psu.connect()
    assert psu.is_connected is True
    psu.close()
    assert psu.is_connected is False
