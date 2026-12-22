from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.models.media_job import MediaJob


def create_test_episode(client):
    project_response = client.post(
        "/api/v1/projects",
        json={"name": f"Media Jobs Project {uuid4().hex[:8]}"},
    )
    assert project_response.status_code == 201

    project_id = project_response.json()["id"]

    episode_response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "title": "Media Jobs Test Episode",
            "slug": f"media-jobs-{uuid4().hex[:12]}",
            "target_duration_seconds": 420,
        },
    )
    assert episode_response.status_code == 201

    return episode_response.json()["id"]


def create_test_asset(client, episode_id, storage_path: str | None = "footage/test.mp4"):
    response = client.post(
        f"/api/v1/episodes/{episode_id}/assets",
        json={
            "name": "Media Jobs Test Asset",
            "asset_type": "footage",
            "storage_path": storage_path,
        },
    )

    assert response.status_code == 201
    return response.json()


def create_test_job(client, episode_id, asset_id, **overrides):
    payload = {
        "asset_id": asset_id,
        "job_type": "metadata_extraction",
        "priority": "normal",
    }
    payload.update(overrides)

    return client.post(
        f"/api/v1/episodes/{episode_id}/media-jobs",
        json=payload,
    )


def mark_job_failed(db, job_id, retry_count=0, max_retries=3):
    job = db.get(MediaJob, UUID(job_id))
    job.status = "failed"
    job.progress = 45
    job.error_message = "Simulated processing failure"
    job.retry_count = retry_count
    job.max_retries = max_retries
    job.started_at = datetime.now(UTC)
    job.completed_at = datetime.now(UTC)
    job.input_path = "footage/test.mp4"
    job.output_path = "renders/test.mp4"
    job.result_metadata = {"partial": True}
    db.flush()

    return job


def test_media_job_lifecycle(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="metadata_extraction",
        priority="high",
        config={"extract_video": True},
    )

    assert response.status_code == 201

    job = response.json()
    job_id = job["id"]

    assert job["episode_id"] == episode_id
    assert job["asset_id"] == asset["id"]
    assert job["job_type"] == "metadata_extraction"
    assert job["status"] == "queued"
    assert job["priority"] == "high"
    assert job["progress"] == 0
    assert job["retry_count"] == 0
    assert job["max_retries"] == 3
    assert job["config"] == {"extract_video": True, "extract_audio": True}
    assert job["started_at"] is None
    assert job["completed_at"] is None

    # Internal filesystem paths must not be exposed.
    assert "input_path" not in job
    assert "output_path" not in job

    get_response = client.get(f"/api/v1/media-jobs/{job_id}")

    assert get_response.status_code == 200
    assert get_response.json()["id"] == job_id


def test_media_job_list_filters_and_pagination(client):
    episode_id = create_test_episode(client)
    first_asset = create_test_asset(client, episode_id)
    second_asset = create_test_asset(
        client,
        episode_id,
        "audio/narration.mp3",
    )

    create_test_job(
        client,
        episode_id,
        first_asset["id"],
        job_type="metadata_extraction",
        priority="high",
    )

    create_test_job(
        client,
        episode_id,
        second_asset["id"],
        job_type="checksum",
        priority="normal",
    )

    response = client.get(
        f"/api/v1/episodes/{episode_id}/media-jobs",
    )

    assert response.status_code == 200
    assert len(response.json()) == 2

    response = client.get(
        f"/api/v1/episodes/{episode_id}/media-jobs",
        params={"job_type": "checksum"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["job_type"] == "checksum"

    response = client.get(
        f"/api/v1/episodes/{episode_id}/media-jobs",
        params={"priority": "high"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    response = client.get(
        f"/api/v1/episodes/{episode_id}/media-jobs",
        params={"skip": 1, "limit": 1},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_media_job_creation_requires_existing_episode(client):
    response = create_test_job(
        client,
        str(uuid4()),
        str(uuid4()),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Episode not found"


def test_media_job_creation_requires_existing_asset(client):
    episode_id = create_test_episode(client)

    response = create_test_job(
        client,
        episode_id,
        str(uuid4()),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Asset not found"


def test_media_job_rejects_asset_from_another_episode(client):
    first_episode = create_test_episode(client)
    second_episode = create_test_episode(client)

    asset = create_test_asset(client, first_episode)

    response = create_test_job(
        client,
        second_episode,
        asset["id"],
    )

    assert response.status_code == 409


def test_media_job_requires_asset_storage_path(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(
        client,
        episode_id,
        storage_path=None,
    )

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Asset does not have a storage path"


def test_media_job_rejected_for_archived_episode(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    archive_response = client.delete(
        f"/api/v1/episodes/{episode_id}",
    )

    assert archive_response.status_code == 204

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
    )

    assert response.status_code == 409


def test_media_job_rejects_archived_asset(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    archive_response = client.delete(
        f"/api/v1/assets/{asset['id']}",
    )

    assert archive_response.status_code == 204

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
    )

    assert response.status_code == 409


def test_media_job_rejects_invalid_job_type(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="unknown_operation",
    )

    assert response.status_code == 422


def test_media_job_rejects_invalid_priority(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
        priority="critical",
    )

    assert response.status_code == 422


def test_cancel_queued_media_job(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    job = create_test_job(
        client,
        episode_id,
        asset["id"],
    ).json()

    response = client.post(
        f"/api/v1/media-jobs/{job['id']}/cancel",
    )

    assert response.status_code == 200

    cancelled_job = response.json()

    assert cancelled_job["status"] == "cancelled"
    assert cancelled_job["completed_at"] is not None


def test_cancel_running_media_job_rejected(client, db):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    job = create_test_job(
        client,
        episode_id,
        asset["id"],
    ).json()

    database_job = db.get(MediaJob, UUID(job["id"]))
    database_job.status = "running"
    database_job.started_at = datetime.now(UTC)
    db.flush()

    response = client.post(
        f"/api/v1/media-jobs/{job['id']}/cancel",
    )

    assert response.status_code == 409


def test_cancel_completed_media_job_rejected(client, db):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    job = create_test_job(
        client,
        episode_id,
        asset["id"],
    ).json()

    database_job = db.get(MediaJob, UUID(job["id"]))
    database_job.status = "completed"
    database_job.progress = 100
    database_job.completed_at = datetime.now(UTC)
    db.flush()

    response = client.post(
        f"/api/v1/media-jobs/{job['id']}/cancel",
    )

    assert response.status_code == 409


def test_retry_failed_media_job(client, db):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    job = create_test_job(
        client,
        episode_id,
        asset["id"],
    ).json()

    failed_job = mark_job_failed(db, job["id"])

    response = client.post(
        f"/api/v1/media-jobs/{job['id']}/retry",
    )

    assert response.status_code == 200

    retried_job = response.json()

    assert retried_job["status"] == "queued"
    assert retried_job["progress"] == 0
    assert retried_job["retry_count"] == 1
    assert retried_job["max_retries"] == 3
    assert retried_job["error_message"] is None
    assert retried_job["started_at"] is None
    assert retried_job["completed_at"] is None
    assert retried_job["result_metadata"] is None

    assert failed_job.status == "queued"


def test_retry_limit_enforced(client, db):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    job = create_test_job(
        client,
        episode_id,
        asset["id"],
    ).json()

    mark_job_failed(
        db,
        job["id"],
        retry_count=3,
        max_retries=3,
    )

    response = client.post(
        f"/api/v1/media-jobs/{job['id']}/retry",
    )

    assert response.status_code == 409
    assert "maximum retry limit" in response.json()["detail"]


def test_retry_rejected_for_queued_job(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    job = create_test_job(
        client,
        episode_id,
        asset["id"],
    ).json()

    response = client.post(
        f"/api/v1/media-jobs/{job['id']}/retry",
    )

    assert response.status_code == 409


def test_retry_rejected_for_running_job(client, db):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    job = create_test_job(
        client,
        episode_id,
        asset["id"],
    ).json()

    database_job = db.get(MediaJob, UUID(job["id"]))
    database_job.status = "running"
    db.flush()

    response = client.post(
        f"/api/v1/media-jobs/{job['id']}/retry",
    )

    assert response.status_code == 409


def test_media_job_not_found(client):
    job_id = uuid4()

    response = client.get(
        f"/api/v1/media-jobs/{job_id}",
    )

    assert response.status_code == 404

    response = client.post(
        f"/api/v1/media-jobs/{job_id}/cancel",
    )

    assert response.status_code == 404

    response = client.post(
        f"/api/v1/media-jobs/{job_id}/retry",
    )

    assert response.status_code == 404


def test_media_job_list_requires_existing_episode(client):
    response = client.get(
        f"/api/v1/episodes/{uuid4()}/media-jobs",
    )

    assert response.status_code == 404


def test_metadata_extraction_config_is_accepted(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
        config={"extract_video": True},
    )

    assert response.status_code == 201
    assert response.json()["config"] == {
        "extract_video": True,
        "extract_audio": True,
    }


def test_metadata_extraction_rejects_unknown_config(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
        config={"arbitrary_command": "rm -rf /"},
    )

    assert response.status_code == 422


def test_checksum_rejects_unsupported_config(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="checksum",
        config={"algorithm": "md5"},
    )

    assert response.status_code == 422


def test_video_render_rejects_unsupported_codec(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="video_render",
        config={"codec": "arbitrary"},
    )

    assert response.status_code == 422


def test_thumbnail_rejects_out_of_range_dimensions(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="thumbnail_generation",
        config={"width": 99999},
    )

    assert response.status_code == 422


def test_output_job_gets_safe_generated_path_and_defaults(client, db):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="video_processing",
    )

    assert response.status_code == 201
    assert response.json()["config"] == {
        "operation": "convert",
        "output_format": "mp4",
        "resolution": "1080p",
    }

    job = db.get(MediaJob, UUID(response.json()["id"]))
    assert job.output_path == f"media_jobs/{job.id}.mp4"
    assert ".." not in job.output_path.split("/")


def test_output_path_traversal_is_rejected(client):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="video_processing",
        output_path="../escape.mp4",
    )

    assert response.status_code == 422


def test_media_job_creation_persists_asset_input_path(client, db):
    episode_id = create_test_episode(client)
    asset = create_test_asset(
        client, episode_id, storage_path="footage/persisted-source.mp4"
    )

    response = create_test_job(client, episode_id, asset["id"])
    assert response.status_code == 201

    db.expire_all()
    job = db.get(MediaJob, UUID(response.json()["id"]))

    assert job.input_path == "footage/persisted-source.mp4"


def test_retry_restores_asset_input_path(client, db):
    episode_id = create_test_episode(client)
    asset = create_test_asset(
        client, episode_id, storage_path="footage/retry-source.mp4"
    )

    response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="video_processing",
    )
    assert response.status_code == 201

    job_id = response.json()["id"]
    original_job = db.get(MediaJob, UUID(job_id))
    original_output_path = original_job.output_path
    mark_job_failed(db, job_id)

    retry_response = client.post(f"/api/v1/media-jobs/{job_id}/retry")
    assert retry_response.status_code == 200

    db.expire_all()
    job = db.get(MediaJob, UUID(job_id))

    assert job.status == "queued"
    assert job.input_path == "footage/retry-source.mp4"
    assert job.output_path.startswith("media_jobs/")
    assert job.output_path.endswith(".mp4")
    assert job.output_path != original_output_path
    assert job.output_path != "renders/test.mp4"
    assert ".." not in job.output_path.split("/")
    assert job.retry_count == 1
    assert job.lease_token is None
