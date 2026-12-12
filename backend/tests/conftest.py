import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
# Tests use their own database, never backend/data/sth.db.
os.environ["STH_DB"] = str(Path(tempfile.mkdtemp()) / "test.db")


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from sqlmodel import SQLModel

    from db import engine
    from main import app

    SQLModel.metadata.drop_all(engine)
    with TestClient(app) as test_client:
        yield test_client
