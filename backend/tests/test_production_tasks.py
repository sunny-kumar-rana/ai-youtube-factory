from uuid import uuid4

from fastapi.testclient import TestClient


def create_test_episode(client: TestClient):
    project_response = client.post(
        "/api/v1/projects",
        json={"name": "Production Tasks Test Project"},
    )
    assert project_response.status_code == 201

    project_id = project_response.json()["id"]

    episode_response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "title": "Production Tasks Test Episode",
            "slug": f"production-tasks-{uuid4().hex[:12]}",
            "target_duration_seconds": 420,
        },
    )
    assert episode_response.status_code == 201

    return episode_response.json()["id"]


def create_test_task(client: TestClient, episode_id: str, **overrides):
    payload = {
        "title": "Prepare documentary research",
        "description": "Collect and verify research sources",
        "task_type": "research",
        "priority": "high",
    }
    payload.update(overrides)

    return client.post(
        f"/api/v1/episodes/{episode_id}/production-tasks",
        json=payload,
    )


def test_production_task_lifecycle(client):
    episode_id = create_test_episode(client)

    response = create_test_task(
        client,
        episode_id,
        assigned_to="Editor",
    )

    assert response.status_code == 201

    task = response.json()
    task_id = task["id"]

    assert task["title"] == "Prepare documentary research"
    assert task["task_type"] == "research"
    assert task["status"] == "pending"
    assert task["priority"] == "high"
    assert task["assigned_to"] == "Editor"
    assert task["started_at"] is None
    assert task["completed_at"] is None

    get_response = client.get(f"/api/v1/production-tasks/{task_id}")
    assert get_response.status_code == 200
    assert get_response.json()["id"] == task_id

    update_response = client.patch(
        f"/api/v1/production-tasks/{task_id}",
        json={
            "title": "Research underwater cables",
            "priority": "urgent",
            "assigned_to": "Researcher",
        },
    )

    assert update_response.status_code == 200
    assert update_response.json()["title"] == "Research underwater cables"
    assert update_response.json()["priority"] == "urgent"
    assert update_response.json()["assigned_to"] == "Researcher"


def test_task_list_filters_and_pagination(client):
    episode_id = create_test_episode(client)

    create_test_task(
        client,
        episode_id,
        title="Research task",
        task_type="research",
        priority="high",
    )
    create_test_task(
        client,
        episode_id,
        title="Editing task",
        task_type="editing",
        priority="normal",
    )
    create_test_task(
        client,
        episode_id,
        title="Narration task",
        task_type="narration",
        priority="high",
    )

    response = client.get(
        f"/api/v1/episodes/{episode_id}/production-tasks",
        params={"task_type": "research"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["title"] == "Research task"

    response = client.get(
        f"/api/v1/episodes/{episode_id}/production-tasks",
        params={"priority": "high"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 2

    response = client.get(
        f"/api/v1/episodes/{episode_id}/production-tasks",
        params={"skip": 1, "limit": 1},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_task_assignment_and_deadline(client):
    episode_id = create_test_episode(client)

    due_at = "2027-01-15T12:00:00Z"

    response = create_test_task(
        client,
        episode_id,
        assigned_to="Narration Editor",
        due_at=due_at,
    )

    assert response.status_code == 201

    task = response.json()
    assert task["assigned_to"] == "Narration Editor"
    assert task["due_at"] is not None

    update_response = client.patch(
        f"/api/v1/production-tasks/{task['id']}",
        json={
            "assigned_to": "Video Editor",
            "due_at": None,
        },
    )

    assert update_response.status_code == 200
    assert update_response.json()["assigned_to"] == "Video Editor"
    assert update_response.json()["due_at"] is None


def test_task_status_lifecycle_and_timestamps(client):
    episode_id = create_test_episode(client)

    create_response = create_test_task(client, episode_id)
    task_id = create_response.json()["id"]

    start_response = client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "in_progress"},
    )

    assert start_response.status_code == 200

    task = start_response.json()
    assert task["started_at"] is not None
    assert task["completed_at"] is None

    original_started_at = task["started_at"]

    blocked_response = client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "blocked"},
    )
    assert blocked_response.status_code == 200

    resume_response = client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "in_progress"},
    )

    assert resume_response.status_code == 200
    assert resume_response.json()["started_at"] == original_started_at

    complete_response = client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "completed"},
    )

    assert complete_response.status_code == 200
    assert complete_response.json()["completed_at"] is not None


def test_pending_task_cannot_be_completed_directly(client):
    episode_id = create_test_episode(client)

    task_id = create_test_task(client, episode_id).json()["id"]

    response = client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "completed"},
    )

    assert response.status_code == 409


def test_completed_task_cannot_be_reopened(client):
    episode_id = create_test_episode(client)

    task_id = create_test_task(client, episode_id).json()["id"]

    client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "in_progress"},
    )

    client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "completed"},
    )

    response = client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "pending"},
    )

    assert response.status_code == 409


def test_cancelled_task_cannot_be_reopened(client):
    episode_id = create_test_episode(client)

    task_id = create_test_task(client, episode_id).json()["id"]

    cancel_response = client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "cancelled"},
    )

    assert cancel_response.status_code == 200

    response = client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "pending"},
    )

    assert response.status_code == 409


def test_completed_task_cannot_be_updated(client):
    episode_id = create_test_episode(client)

    task_id = create_test_task(client, episode_id).json()["id"]

    client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "in_progress"},
    )

    client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "completed"},
    )

    response = client.patch(
        f"/api/v1/production-tasks/{task_id}",
        json={"title": "Changed title"},
    )

    assert response.status_code == 409


def test_duplicate_status_change_rejected(client):
    episode_id = create_test_episode(client)

    task_id = create_test_task(client, episode_id).json()["id"]

    response = client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "pending"},
    )

    assert response.status_code == 409


def test_production_progress_calculation(client):
    episode_id = create_test_episode(client)

    completed_id = create_test_task(client, episode_id).json()["id"]
    cancelled_id = create_test_task(client, episode_id).json()["id"]

    client.patch(
        f"/api/v1/production-tasks/{completed_id}/status",
        json={"status": "in_progress"},
    )
    client.patch(
        f"/api/v1/production-tasks/{completed_id}/status",
        json={"status": "completed"},
    )
    client.patch(
        f"/api/v1/production-tasks/{cancelled_id}/status",
        json={"status": "cancelled"},
    )

    create_test_task(client, episode_id)

    response = client.get(f"/api/v1/episodes/{episode_id}/production-progress")

    assert response.status_code == 200

    progress = response.json()

    assert progress["total_tasks"] == 3
    assert progress["completed"] == 1
    assert progress["cancelled"] == 1
    assert progress["pending"] == 1
    assert progress["completion_percentage"] == 50.0


def test_empty_production_progress(client):
    episode_id = create_test_episode(client)

    response = client.get(f"/api/v1/episodes/{episode_id}/production-progress")

    assert response.status_code == 200

    progress = response.json()

    assert progress["total_tasks"] == 0
    assert progress["completion_percentage"] == 0.0


def test_all_tasks_cancelled_progress_is_zero(client):
    episode_id = create_test_episode(client)

    task_id = create_test_task(client, episode_id).json()["id"]

    client.patch(
        f"/api/v1/production-tasks/{task_id}/status",
        json={"status": "cancelled"},
    )

    response = client.get(f"/api/v1/episodes/{episode_id}/production-progress")

    assert response.status_code == 200
    assert response.json()["completion_percentage"] == 0.0


def test_task_requires_existing_episode(client):
    response = create_test_task(
        client,
        str(uuid4()),
    )

    assert response.status_code == 404


def test_task_rejected_for_archived_episode(client):
    episode_id = create_test_episode(client)

    archive_response = client.delete(f"/api/v1/episodes/{episode_id}")

    assert archive_response.status_code == 204

    response = create_test_task(client, episode_id)

    assert response.status_code == 409


def test_invalid_task_type_rejected(client):
    episode_id = create_test_episode(client)

    response = create_test_task(
        client,
        episode_id,
        task_type="unrecognized_type",
    )

    assert response.status_code == 422


def test_empty_task_update_rejected(client):
    episode_id = create_test_episode(client)

    task_id = create_test_task(client, episode_id).json()["id"]

    response = client.patch(
        f"/api/v1/production-tasks/{task_id}",
        json={},
    )

    assert response.status_code == 400


def test_task_not_found(client):
    response = client.get(f"/api/v1/production-tasks/{uuid4()}")

    assert response.status_code == 404


def test_episode_progress_not_found(client):
    response = client.get(f"/api/v1/episodes/{uuid4()}/production-progress")

    assert response.status_code == 404
