
import pytest
from app.core.config import settings
from app.services.storage_paths import (
    resolve_input_path,
    resolve_output_path,
)


@pytest.fixture
def storage_root(tmp_path, monkeypatch):
    root = tmp_path / "storage"
    root.mkdir()

    monkeypatch.setattr(settings, "STORAGE_ROOT", root)

    return root


def test_resolve_existing_input(storage_root):
    file_path = storage_root / "audio" / "voice.wav"
    file_path.parent.mkdir()
    file_path.write_bytes(b"audio")

    resolved = resolve_input_path("audio/voice.wav")

    assert resolved == file_path.resolve()


def test_reject_missing_input(storage_root):
    with pytest.raises(FileNotFoundError):
        resolve_input_path("audio/missing.wav")


def test_reject_absolute_input(storage_root):
    with pytest.raises(ValueError):
        resolve_input_path("/etc/passwd")


def test_reject_parent_traversal(storage_root):
    with pytest.raises(ValueError):
        resolve_input_path("../outside.txt")


def test_reject_empty_path(storage_root):
    with pytest.raises(ValueError):
        resolve_input_path("")


def test_resolve_output_path(storage_root):
    output = resolve_output_path("renders/episode-001/final.mp4")

    assert output == storage_root / "renders/episode-001/final.mp4"


def test_missing_storage_root_is_created(tmp_path, monkeypatch):
    root = tmp_path / "new-storage"
    monkeypatch.setattr(settings, "STORAGE_ROOT", root)

    output = resolve_output_path("media_jobs/render.mp4")

    assert root.is_dir()
    assert output == root / "media_jobs/render.mp4"
    assert output.parent.is_dir()


def test_reject_output_symlink(storage_root, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()

    link = storage_root / "escape"
    link.symlink_to(outside, target_is_directory=True)

    with pytest.raises(ValueError):
        resolve_output_path("escape/output.mp4")


def test_reject_input_symlink(storage_root, tmp_path):
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("not inside storage")

    link = storage_root / "outside.txt"
    link.symlink_to(outside_file)

    with pytest.raises(ValueError):
        resolve_input_path("outside.txt")
