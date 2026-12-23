from app.core.config import settings


def create_test_episode(client, title="Asset Test Episode"):
    project_response = client.post(
        "/api/v1/projects",
        json={"name": "Asset Test Project"},
    )
    assert project_response.status_code == 201

    project_id = project_response.json()["id"]

    episode_response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "title": title,
            "slug": title.lower().replace(" ", "-"),
            "target_duration_seconds": 420,
        },
    )
    assert episode_response.status_code == 201

    return episode_response.json()["id"]


def create_test_asset(client, episode_id, name="Test Footage"):
    response = client.post(
        f"/api/v1/episodes/{episode_id}/assets",
        json={
            "name": name,
            "asset_type": "footage",
            "storage_path": "footage/test.mp4",
            "source_url": "https://example.com/footage",
            "license_type": "CC BY 4.0",
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "attribution": "Test Creator",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_asset_lifecycle(client):
    episode_id = create_test_episode(client)

    asset = create_test_asset(client, episode_id)

    assert asset["name"] == "Test Footage"
    assert asset["asset_type"] == "footage"
    assert asset["status"] == "pending"
    assert asset["license_status"] == "unverified"

    asset_id = asset["id"]

    # Retrieve asset
    response = client.get(f"/api/v1/assets/{asset_id}")
    assert response.status_code == 200

    # Verify licence and mark asset ready
    response = client.patch(
        f"/api/v1/assets/{asset_id}",
        json={
            "license_status": "verified",
            "status": "ready",
        },
    )

    assert response.status_code == 200
    assert response.json()["license_status"] == "verified"
    assert response.json()["status"] == "ready"

    # Update asset metadata
    response = client.patch(
        f"/api/v1/assets/{asset_id}",
        json={"name": "Verified Documentary Footage"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Verified Documentary Footage"

    # Archive asset
    response = client.delete(f"/api/v1/assets/{asset_id}")
    assert response.status_code == 204

    # Archived assets cannot be updated
    response = client.patch(
        f"/api/v1/assets/{asset_id}",
        json={"name": "Updated Footage"},
    )
    assert response.status_code == 409

    # Cannot archive twice
    response = client.delete(f"/api/v1/assets/{asset_id}")
    assert response.status_code == 409


def test_asset_list_and_filters(client):
    episode_id = create_test_episode(client)

    first_asset = create_test_asset(client, episode_id, "Footage One")
    second_asset = create_test_asset(client, episode_id, "Footage Two")

    client.patch(
        f"/api/v1/assets/{second_asset['id']}",
        json={
            "license_status": "verified",
            "status": "ready",
        },
    )

    response = client.get(f"/api/v1/episodes/{episode_id}/assets")
    assert response.status_code == 200
    assert len(response.json()) == 2

    response = client.get(
        f"/api/v1/episodes/{episode_id}/assets",
        params={"status": "ready"},
    )
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == second_asset["id"]

    response = client.get(
        f"/api/v1/episodes/{episode_id}/assets",
        params={"license_status": "unverified"},
    )
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == first_asset["id"]

    response = client.get(
        f"/api/v1/episodes/{episode_id}/assets",
        params={"asset_type": "footage"},
    )
    assert response.status_code == 200
    assert len(response.json()) == 2


def test_asset_requires_existing_episode(client):
    import uuid

    response = client.post(
        f"/api/v1/episodes/{uuid.uuid4()}/assets",
        json={
            "name": "Missing Episode Asset",
            "asset_type": "footage",
        },
    )

    assert response.status_code == 404


def test_asset_rejected_for_archived_episode(client):
    episode_id = create_test_episode(client)

    response = client.delete(f"/api/v1/episodes/{episode_id}")
    assert response.status_code == 204

    response = client.post(
        f"/api/v1/episodes/{episode_id}/assets",
        json={
            "name": "Archived Episode Asset",
            "asset_type": "footage",
        },
    )

    assert response.status_code == 409


def test_asset_cannot_be_ready_without_verified_license(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = client.patch(
        f"/api/v1/assets/{asset['id']}",
        json={"status": "ready"},
    )

    assert response.status_code == 409


def test_verified_license_requires_license_type(client):
    episode_id = create_test_episode(client)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/assets",
        json={
            "name": "Unlicensed Footage",
            "asset_type": "footage",
        },
    )

    assert response.status_code == 201
    asset_id = response.json()["id"]

    response = client.patch(
        f"/api/v1/assets/{asset_id}",
        json={"license_status": "verified"},
    )

    assert response.status_code == 409


def test_uploaded_asset_requires_human_license_attestation(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "STORAGE_ROOT", tmp_path / "storage")
    episode_id = create_test_episode(client, "Uploaded Asset Episode")
    response = client.post(
        f"/api/v1/episodes/{episode_id}/assets/upload",
        params={
            "name": "Original scene plate",
            "asset_type": "image",
            "filename": "scene.png",
            "license_type": "Original work",
        },
        content=b"fake-image-for-storage-test",
        headers={"Content-Type": "image/png"},
    )

    assert response.status_code == 201
    asset = response.json()
    assert asset["status"] == "pending"
    assert asset["license_status"] == "unverified"
    assert (settings.STORAGE_ROOT / asset["storage_path"]).read_bytes() == b"fake-image-for-storage-test"

    blocked = client.post(
        f"/api/v1/assets/{asset['id']}/verify-license",
        json={"reviewer": "Reviewer", "confirmed": False},
    )
    assert blocked.status_code == 409

    verified = client.post(
        f"/api/v1/assets/{asset['id']}/verify-license",
        json={"reviewer": "Reviewer", "confirmed": True, "notes": "Original work"},
    )
    assert verified.status_code == 200
    assert verified.json()["status"] == "ready"
    assert verified.json()["license_status"] == "verified"


def test_asset_rejects_invalid_asset_type(client):
    episode_id = create_test_episode(client)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/assets",
        json={
            "name": "Invalid Asset",
            "asset_type": "unknown_type",
        },
    )

    assert response.status_code == 422


def test_asset_rejects_empty_update(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = client.patch(
        f"/api/v1/assets/{asset['id']}",
        json={},
    )

    assert response.status_code == 400


def test_asset_not_found(client):
    import uuid

    response = client.get(f"/api/v1/assets/{uuid.uuid4()}")
    assert response.status_code == 404

    response = client.patch(
        f"/api/v1/assets/{uuid.uuid4()}",
        json={"name": "Missing Asset"},
    )
    assert response.status_code == 404

    response = client.delete(f"/api/v1/assets/{uuid.uuid4()}")
    assert response.status_code == 404
