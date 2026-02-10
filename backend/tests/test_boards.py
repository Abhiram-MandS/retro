import pytest


@pytest.mark.asyncio
async def test_health(client):
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_create_board_defaults(client):
    resp = await client.post("/api/boards", json={"name": "Sprint 42 Retro"})
    assert resp.status_code == 200
    data = resp.json()
    assert "master_token" in data
    assert data["board"]["name"] == "Sprint 42 Retro"
    assert data["board"]["phase"] == "WRITING"
    assert len(data["board"]["columns"]) == 4
    col_names = [c["name"] for c in data["board"]["columns"]]
    assert col_names == ["Loved", "Learned", "Lacked", "Longed For"]


@pytest.mark.asyncio
async def test_create_board_custom_columns(client):
    resp = await client.post("/api/boards", json={
        "name": "Custom Retro",
        "columns": [
            {"name": "Start", "position": 0},
            {"name": "Stop", "position": 1},
            {"name": "Continue", "position": 2},
        ],
    })
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["board"]["columns"]) == 3
    assert data["board"]["columns"][0]["name"] == "Start"


@pytest.mark.asyncio
async def test_get_board_by_slug(client):
    create_resp = await client.post("/api/boards", json={"name": "Test Board"})
    slug = create_resp.json()["board"]["slug"]

    resp = await client.get(f"/api/boards/{slug}")
    assert resp.status_code == 200
    assert resp.json()["slug"] == slug
    assert resp.json()["name"] == "Test Board"


@pytest.mark.asyncio
async def test_get_board_not_found(client):
    resp = await client.get("/api/boards/nonexistent")
    assert resp.status_code == 404
