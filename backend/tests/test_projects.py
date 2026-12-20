def test_project_lifecycle(client):
    # Create project
    response = client.post(
        "/api/v1/projects",
        json={
            "name": "Test Documentary",
            "description": "Testing project lifecycle",
            "channel_name": "Test Channel",
        },
    )

    assert response.status_code == 201

    project = response.json()
    project_id = project["id"]

    assert project["name"] == "Test Documentary"
    assert project["status"] == "active"

    # Retrieve project
    response = client.get(f"/api/v1/projects/{project_id}")

    assert response.status_code == 200
    assert response.json()["id"] == project_id

    # Update project
    response = client.patch(
        f"/api/v1/projects/{project_id}",
        json={"description": "Updated test description"},
    )

    assert response.status_code == 200
    assert response.json()["description"] == "Updated test description"

    # List projects
    response = client.get("/api/v1/projects")

    assert response.status_code == 200
    assert any(item["id"] == project_id for item in response.json())

    # Archive project
    response = client.delete(f"/api/v1/projects/{project_id}")

    assert response.status_code == 204

    # Verify archived status
    response = client.get(f"/api/v1/projects/{project_id}")

    assert response.status_code == 200
    assert response.json()["status"] == "archived"


def test_project_not_found(client):
    response = client.get("/api/v1/projects/00000000-0000-0000-0000-000000000001")

    assert response.status_code == 404


def test_project_validation(client):
    response = client.post(
        "/api/v1/projects",
        json={"name": ""},
    )

    assert response.status_code == 422
