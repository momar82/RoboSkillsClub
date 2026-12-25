"""RoboSkills Studio V0.2 — Python Robotics SDK.

Unified public namespace wrapping the battle-tested AMR Platform (Kit 70211 Compatible) SDK (`rdms_api`).
Both `from roboskills_api import StudicaRobot` and `from rdms_api import StudicaRobot`
are fully supported for 100% backward compatibility.
"""
from __future__ import annotations

from rdms_api import *  # noqa: F401,F403

__version__ = "0.2.0"
