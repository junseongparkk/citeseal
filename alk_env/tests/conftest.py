"""Shared fixtures for the claim desk tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from citeseal_alk import core  # noqa: E402

ENV_RELEASE = ROOT / "build" / "environment"
SUITE_RELEASE = ROOT / "build" / "suite"
ENV_WORLD = ENV_RELEASE / "world"


@pytest.fixture(scope="session")
def corpus():
    return core.load_corpus()


@pytest.fixture(scope="session")
def public_claims():
    return core.load_public_claims()


@pytest.fixture(scope="session")
def environment_release():
    assert ENV_RELEASE.exists(), "run build_release.py first"
    return ENV_RELEASE


@pytest.fixture(scope="session")
def suite_release():
    assert SUITE_RELEASE.exists(), "run build_release.py first"
    return SUITE_RELEASE
