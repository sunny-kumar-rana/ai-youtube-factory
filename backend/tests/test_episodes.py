def create_test_project(client):
    response = client.post(
        "/api/v1/projects",
        json={"name": "Episode API Test Project"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_episode_lifecycle(client):
    project_id = create_test_project(client)

    # Create episode
    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "title": "Test Documentary",
            "slug": "test-documentary",
            "synopsis": "Testing the episode lifecycle",
            "target_duration_seconds": 420,
        },
    )

    assert response.status_code == 201

    episode = response.json()
    episode_id = episode["id"]

    assert episode["status"] == "idea"
    assert episode["project_id"] == project_id

    # Retrieve episode
    response = client.get(f"/api/v1/episodes/{episode_id}")
    assert response.status_code == 200
    assert response.json()["id"] == episode_id

    # List project episodes
    response = client.get(f"/api/v1/projects/{project_id}/episodes")
    assert response.status_code == 200
    assert len(response.json()) == 1

    # Filter episodes
    response = client.get(f"/api/v1/projects/{project_id}/episodes?status=idea")
    assert response.status_code == 200
    assert len(response.json()) == 1

    # Update episode
    response = client.patch(
        f"/api/v1/episodes/{episode_id}",
        json={
            "status": "research",
            "target_duration_seconds": 480,
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "research"
    assert response.json()["target_duration_seconds"] == 480

    # Archive episode
    response = client.delete(f"/api/v1/episodes/{episode_id}")
    assert response.status_code == 204

    # Verify archived episode still exists
    response = client.get(f"/api/v1/episodes/{episode_id}")
    assert response.status_code == 200
    assert response.json()["status"] == "archived"


def test_episode_duplicate_slug(client):
    project_id = create_test_project(client)

    payload = {
        "title": "First Documentary",
        "slug": "duplicate-test",
    }

    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json=payload,
    )
    assert response.status_code == 201

    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "title": "Second Documentary",
            "slug": "duplicate-test",
        },
    )

    assert response.status_code == 409


def test_episode_invalid_status(client):
    project_id = create_test_project(client)

    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "title": "Invalid Status Test",
            "slug": "invalid-status-test",
        },
    )

    episode_id = response.json()["id"]

    response = client.patch(
        f"/api/v1/episodes/{episode_id}",
        json={"status": "published"},
    )

    assert response.status_code == 422


def test_episode_under_archived_project(client):
    project_id = create_test_project(client)

    response = client.delete(f"/api/v1/projects/{project_id}")
    assert response.status_code == 204

    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "title": "Blocked Episode",
            "slug": "blocked-episode",
        },
    )

    assert response.status_code == 409
