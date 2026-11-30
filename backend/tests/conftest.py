import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp(prefix="aule-test-")
os.environ.update(
    DATABASE_URL=f"sqlite:///{_tmp}/test.db",
    SYNC_ENABLED="false",
    ADMIN_EMAIL="admin@example.org",
    SECRET_KEY="test",
    LOCK_FILE=f"{_tmp}/sync.lock",
    FRONTEND_DIST=f"{_tmp}/no-dist",
)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin(client):
    """Client autenticato come admin."""
    from app.auth import require_admin
    from app.main import app

    app.dependency_overrides[require_admin] = lambda: {"email": "admin@example.org"}
    yield client
    app.dependency_overrides.clear()


def fake_payload(day: str = "30-11-2026") -> dict:
    iso = "-".join(reversed(day.split("-")))
    return {
        "colori": ["#C5FFB1", "#FFE6BB", "#B9F4FF"],
        "all_rooms": {
            "E0705/AM": {"room_code": "E0705/AM", "room_name": "Aula Magna", "capacity": 140,
                         "area_code": "E0705", "area": "Dipartimento"},
            "E0705/A11 I": {"room_code": "E0705/A11 I", "room_name": "Aula 11", "capacity": 50,
                            "area_code": "E0705", "area": "Dipartimento"},
        },
        "events": [
            {"id": "1", "from": "08:30:00", "to": "10:30:00", "CodiceAula": "E0705/AM", "Giorno": iso,
             "name": "Analisi &amp; algebra", "type": "Lezione", "utenti": "MARIO ROSSI", "Annullato": "0"},
            {"id": "2", "from": "11:00:00", "to": "13:00:00", "CodiceAula": "E0705/AM", "Giorno": iso,
             "name": ' <i class="fa fa-asterisk"></i> Seminario', "type": "Istituzionale", "utenti": "",
             "Annullato": "0"},
            {"id": "3", "from": "09:00:00", "to": "12:00:00", "CodiceAula": "E0705/A11 I", "Giorno": iso,
             "name": "Annullato", "type": "Lezione", "utenti": "", "Annullato": "1"},
            {"id": "4", "from": "14:00:00", "to": "16:00:00", "CodiceAula": "E0705/A11 I", "Giorno": iso,
             "name": "Statistica", "type": "Lezione", "utenti": "ANNA BIANCHI, LUCA VERDI", "Annullato": "0"},
        ],
    }
