def create_test_episode(client):
    project_response = client.post(
        "/api/v1/projects",
        json={"name": "Research API Test Project"},
    )
    assert project_response.status_code == 201

    project_id = project_response.json()["id"]

    episode_response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "title": "Research Test Documentary",
            "slug": "research-test-documentary",
            "synopsis": "Testing research source management",
            "target_duration_seconds": 420,
        },
    )
    assert episode_response.status_code == 201

    return project_id, episode_response.json()["id"]


def test_research_source_lifecycle(client):
    _, episode_id = create_test_episode(client)

    # Create research source
    response = client.post(
        f"/api/v1/episodes/{episode_id}/research-sources",
        json={
            "title": "Test Research Source",
            "url": "https://example.com/research-test",
            "publisher": "Test Publisher",
            "research_notes": "Testing source creation and management.",
        },
    )

    assert response.status_code == 201

    source = response.json()
    source_id = source["id"]

    assert source["episode_id"] == episode_id
    assert source["verification_status"] == "unverified"
    assert source["title"] == "Test Research Source"

    # Retrieve research source
    response = client.get(f"/api/v1/research-sources/{source_id}")

    assert response.status_code == 200
    assert response.json()["id"] == source_id

    # List research sources
    response = client.get(f"/api/v1/episodes/{episode_id}/research-sources")

    assert response.status_code == 200
    assert len(response.json()) == 1

    # Filter research sources
    response = client.get(
        f"/api/v1/episodes/{episode_id}/research-sources?status=unverified"
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    # Update research source
    response = client.patch(
        f"/api/v1/research-sources/{source_id}",
        json={
            "verification_status": "verified",
            "research_notes": "Source reviewed and verified.",
        },
    )

    assert response.status_code == 200
    assert response.json()["verification_status"] == "verified"
    assert response.json()["research_notes"] == ("Source reviewed and verified.")

    # Verify updated filter
    response = client.get(
        f"/api/v1/episodes/{episode_id}/research-sources?status=verified"
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_research_source_invalid_verification_status(client):
    _, episode_id = create_test_episode(client)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/research-sources",
        json={
            "title": "Invalid Status Source",
            "url": "https://example.com/invalid-status",
        },
    )

    assert response.status_code == 201
    source_id = response.json()["id"]

    response = client.patch(
        f"/api/v1/research-sources/{source_id}",
        json={"verification_status": "approved"},
    )

    assert response.status_code == 422


def test_research_source_missing_episode(client):
    response = client.post(
        "/api/v1/episodes/00000000-0000-0000-0000-000000000000/research-sources",
        json={
            "title": "Missing Episode Source",
            "url": "https://example.com/missing-episode",
        },
    )

    assert response.status_code == 404


def test_research_source_not_found(client):
    response = client.get(
        "/api/v1/research-sources/00000000-0000-0000-0000-000000000000"
    )

    assert response.status_code == 404


def test_research_source_empty_update(client):
    _, episode_id = create_test_episode(client)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/research-sources",
        json={
            "title": "Empty Update Test",
            "url": "https://example.com/empty-update",
        },
    )

    assert response.status_code == 201
    source_id = response.json()["id"]

    response = client.patch(
        f"/api/v1/research-sources/{source_id}",
        json={},
    )

    assert response.status_code == 400


def test_research_source_under_archived_episode(client):
    _, episode_id = create_test_episode(client)

    response = client.delete(f"/api/v1/episodes/{episode_id}")
    assert response.status_code == 204

    response = client.post(
        f"/api/v1/episodes/{episode_id}/research-sources",
        json={
            "title": "Blocked Research Source",
            "url": "https://example.com/blocked-source",
        },
    )

    assert response.status_code == 409
