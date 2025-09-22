from datetime import date

from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.main import app


def _auth_headers() -> dict[str, str]:
    token = create_access_token(subject=1)
    return {"Authorization": f"Bearer {token}"}


client = TestClient(app)


class TestScheduleAdmin:
    def test_list_templates(self):
        response = client.get("/api/v1/admin/schedule/templates", headers=_auth_headers())
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_upsert_template(self):
        payload = {
            "slot_minutes": 45,
            "intervals": [
                {"start": "10:00", "end": "12:00"},
            ],
            "is_active": True,
        }
        response = client.put(
            "/api/v1/admin/schedule/templates/3", headers=_auth_headers(), json=payload
        )
        assert response.status_code == 200
        data = response.json()
        assert data["weekday"] == 3
        assert data["slot_minutes"] == 45
        assert data["intervals"][0]["start"] == "10:00"

    def test_create_override(self):
        target_date = date(2025, 9, 17)
        payload = {
            "date": target_date.isoformat(),
            "is_closed": True,
            "reason": "Special event",
        }
        response = client.post(
            "/api/v1/admin/schedule/overrides",
            headers=_auth_headers(),
            json=payload,
        )
        assert response.status_code in {200, 201}
        data = response.json()
        assert data["date"] == target_date.isoformat()
        assert data["is_closed"] is True
        assert data["reason"] == "Special event"
