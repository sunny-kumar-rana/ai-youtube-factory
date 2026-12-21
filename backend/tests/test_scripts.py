def create_test_episode(client):
    project_response = client.post(
        "/api/v1/projects",
        json={"name": "Script API Test Project"},
    )
    assert project_response.status_code == 201

    project_id = project_response.json()["id"]

    episode_response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "title": "Script Test Documentary",
            "slug": "script-test-documentary",
            "target_duration_seconds": 420,
        },
    )
    assert episode_response.status_code == 201

    return episode_response.json()["id"]


def test_script_lifecycle_and_versioning(client):
    episode_id = create_test_episode(client)

    # Create first script version
    response = client.post(
        f"/api/v1/episodes/{episode_id}/scripts",
        json={
            "title": "Underwater Internet - Draft",
            "content": "This is the first documentary script.",
        },
    )

    assert response.status_code == 201
    script_v1 = response.json()

    assert script_v1["version"] == 1
    assert script_v1["status"] == "draft"

    script_id = script_v1["id"]

    # Retrieve script
    response = client.get(f"/api/v1/scripts/{script_id}")
    assert response.status_code == 200
    assert response.json()["id"] == script_id

    # Update draft
    response = client.patch(
        f"/api/v1/scripts/{script_id}",
        json={
            "title": "Underwater Internet - Revised",
            "content": "The revised documentary script.",
        },
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Underwater Internet - Revised"

    # Create second version
    response = client.post(
        f"/api/v1/scripts/{script_id}/new-version",
        json={
            "title": "Underwater Internet - Version 2",
            "content": "This is the second script version.",
        },
    )

    assert response.status_code == 201
    script_v2 = response.json()

    assert script_v2["version"] == 2
    assert script_v2["status"] == "draft"
    assert script_v2["episode_id"] == episode_id

    # Verify previous version remains unchanged
    response = client.get(f"/api/v1/scripts/{script_id}")
    assert response.status_code == 200
    assert response.json()["version"] == 1
    assert response.json()["title"] == "Underwater Internet - Revised"

    # List versions in descending order
    response = client.get(f"/api/v1/episodes/{episode_id}/scripts")

    assert response.status_code == 200

    versions = response.json()
    assert len(versions) == 2
    assert versions[0]["version"] == 2
    assert versions[1]["version"] == 1


def test_script_missing_episode(client):
    response = client.post(
        "/api/v1/episodes/00000000-0000-0000-0000-000000000000/scripts",
        json={
            "title": "Missing Episode Script",
            "content": "Test content.",
        },
    )

    assert response.status_code == 404


def test_script_not_found(client):
    response = client.get("/api/v1/scripts/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404


def test_script_empty_update(client):
    episode_id = create_test_episode(client)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/scripts",
        json={
            "title": "Empty Update Test",
            "content": "Test content.",
        },
    )

    assert response.status_code == 201
    script_id = response.json()["id"]

    response = client.patch(
        f"/api/v1/scripts/{script_id}",
        json={},
    )

    assert response.status_code == 400


def test_script_under_archived_episode(client):
    episode_id = create_test_episode(client)

    response = client.delete(f"/api/v1/episodes/{episode_id}")
    assert response.status_code == 204

    # Creating a script under an archived episode must fail
    response = client.post(
        f"/api/v1/episodes/{episode_id}/scripts",
        json={
            "title": "Blocked Script",
            "content": "This should not be created.",
        },
    )

    assert response.status_code == 409

    # Creating another version must also fail
    response = client.post(
        f"/api/v1/episodes/{episode_id}/scripts",
        json={
            "title": "Initial Script",
            "content": "Test content.",
        },
    )
    assert response.status_code == 409
