from app.models.asset import Asset


def create_test_episode(client, title="Approval Test Episode"):
    project_response = client.post(
        "/api/v1/projects",
        json={"name": "Approval Test Project"},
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


def create_test_script(client, episode_id):
    response = client.post(
        f"/api/v1/episodes/{episode_id}/scripts",
        json={
            "title": "Approval Test Script",
            "content": "Test documentary script content.",
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def create_test_asset(db, episode_id):
    asset = Asset(
        episode_id=episode_id,
        name="Final Documentary Render",
        asset_type="video",
        storage_path="renders/test-documentary.mp4",
        source_url=None,
        license_type=None,
        status="ready",
    )
    db.add(asset)
    db.flush()
    return asset.id


def test_research_approval_lifecycle(client):
    episode_id = create_test_episode(client)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={"stage": "research"},
    )

    assert response.status_code == 201
    approval = response.json()

    assert approval["stage"] == "research"
    assert approval["decision"] == "pending"
    assert approval["script_id"] is None
    assert approval["asset_id"] is None

    approval_id = approval["id"]

    # Retrieve approval
    response = client.get(f"/api/v1/approvals/{approval_id}")
    assert response.status_code == 200

    # Approve research
    response = client.patch(
        f"/api/v1/approvals/{approval_id}/decision",
        json={
            "decision": "approved",
            "reviewer": "Channel Owner",
            "comments": "Research verified and ready.",
        },
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "approved"
    assert response.json()["reviewer"] == "Channel Owner"
    assert response.json()["decided_at"] is not None

    # A decision cannot be changed
    response = client.patch(
        f"/api/v1/approvals/{approval_id}/decision",
        json={
            "decision": "rejected",
            "reviewer": "Channel Owner",
        },
    )

    assert response.status_code == 409


def test_script_approval(client):
    episode_id = create_test_episode(client)
    script_id = create_test_script(client, episode_id)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={
            "stage": "script",
            "script_id": script_id,
        },
    )

    assert response.status_code == 201
    assert response.json()["script_id"] == script_id
    assert response.json()["stage"] == "script"


def test_final_video_approval(client, db):
    episode_id = create_test_episode(client)
    asset_id = create_test_asset(db, episode_id)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={
            "stage": "final_video",
            "asset_id": str(asset_id),
        },
    )

    assert response.status_code == 201
    assert response.json()["asset_id"] == str(asset_id)
    assert response.json()["stage"] == "final_video"


def test_publishing_approval(client):
    episode_id = create_test_episode(client)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={"stage": "publishing"},
    )

    assert response.status_code == 201
    assert response.json()["stage"] == "publishing"
    assert response.json()["decision"] == "pending"


def test_duplicate_pending_approval(client):
    episode_id = create_test_episode(client)

    payload = {"stage": "research"}

    first_response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json=payload,
    )
    assert first_response.status_code == 201

    second_response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json=payload,
    )

    assert second_response.status_code == 409


def test_script_approval_requires_script_id(client):
    episode_id = create_test_episode(client)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={"stage": "script"},
    )

    assert response.status_code == 422


def test_final_video_approval_requires_asset_id(client):
    episode_id = create_test_episode(client)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={"stage": "final_video"},
    )

    assert response.status_code == 422


def test_rejects_wrong_stage_reference(client):
    episode_id = create_test_episode(client)
    script_id = create_test_script(client, episode_id)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={
            "stage": "research",
            "script_id": script_id,
        },
    )

    assert response.status_code == 422


def test_rejects_script_from_another_episode(client):
    first_episode_id = create_test_episode(client, "First Episode")
    second_episode_id = create_test_episode(client, "Second Episode")

    script_id = create_test_script(client, first_episode_id)

    response = client.post(
        f"/api/v1/episodes/{second_episode_id}/approvals",
        json={
            "stage": "script",
            "script_id": script_id,
        },
    )

    assert response.status_code == 400


def test_rejects_asset_from_another_episode(client, db):
    first_episode_id = create_test_episode(client, "First Asset Episode")
    second_episode_id = create_test_episode(client, "Second Asset Episode")

    asset_id = create_test_asset(db, first_episode_id)

    response = client.post(
        f"/api/v1/episodes/{second_episode_id}/approvals",
        json={
            "stage": "final_video",
            "asset_id": str(asset_id),
        },
    )

    assert response.status_code == 400


def test_approval_missing_episode(client):
    response = client.post(
        "/api/v1/episodes/00000000-0000-0000-0000-000000000000/approvals",
        json={"stage": "research"},
    )

    assert response.status_code == 404


def test_approval_missing_script(client):
    episode_id = create_test_episode(client)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={
            "stage": "script",
            "script_id": "00000000-0000-0000-0000-000000000000",
        },
    )

    assert response.status_code == 404


def test_approval_missing_asset(client):
    episode_id = create_test_episode(client)

    response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={
            "stage": "final_video",
            "asset_id": "00000000-0000-0000-0000-000000000000",
        },
    )

    assert response.status_code == 404


def test_approval_not_found(client):
    response = client.get("/api/v1/approvals/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404


def test_approval_list_and_filters(client):
    episode_id = create_test_episode(client)

    client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={"stage": "research"},
    )

    client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={"stage": "publishing"},
    )

    response = client.get(f"/api/v1/episodes/{episode_id}/approvals")

    assert response.status_code == 200
    assert len(response.json()) == 2

    response = client.get(f"/api/v1/episodes/{episode_id}/approvals?stage=research")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["stage"] == "research"

    response = client.get(f"/api/v1/episodes/{episode_id}/approvals?decision=pending")

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_archived_episode_rejects_approval(client):
    episode_id = create_test_episode(client)

    response = client.delete(f"/api/v1/episodes/{episode_id}")
    assert response.status_code == 204

    response = client.post(
        f"/api/v1/episodes/{episode_id}/approvals",
        json={"stage": "research"},
    )

    assert response.status_code == 409
