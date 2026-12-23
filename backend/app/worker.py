import logging
import shutil
import threading
import time
from pathlib import Path
from uuid import UUID

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.media_processor import process_media_job
from app.services.media_queue import (
    claim_next_job,
    complete_job,
    complete_job_with_output,
    fail_job,
    heartbeat_job,
    recover_expired_jobs,
)
from app.services.storage_paths import resolve_input_path

logger = logging.getLogger("ayf.worker")


def validate_runtime() -> None:
    """Fail fast when the worker cannot execute or store media jobs."""
    missing_tools = [
        tool for tool in ("ffmpeg", "ffprobe") if shutil.which(tool) is None
    ]
    if missing_tools:
        raise RuntimeError(
            "Missing required media tools: " + ", ".join(missing_tools)
        )

    settings.STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    storage_root = settings.STORAGE_ROOT.resolve()
    if not storage_root.is_dir():
        raise RuntimeError(
            f"Storage root does not exist or is not a directory: {storage_root}"
        )

    logger.info(
        "Worker runtime ready: worker_id=%s ffmpeg=%s ffprobe=%s storage_root=%s",
        settings.WORKER_ID,
        shutil.which("ffmpeg"),
        shutil.which("ffprobe"),
        storage_root,
    )


def _heartbeat_loop(
    job_id: UUID,
    worker_id: str,
    lease_token: UUID,
    stop_event: threading.Event,
    lease_lost: threading.Event,
) -> None:
    interval = max(1, settings.WORKER_HEARTBEAT_INTERVAL)

    while not stop_event.wait(interval):
        try:
            with SessionLocal() as db:
                renewed = heartbeat_job(
                    db,
                    job_id,
                    worker_id,
                    lease_token,
                )

            if not renewed:
                logger.warning("Lease lost for job %s", job_id)
                lease_lost.set()
                return

        except Exception:
            logger.exception("Heartbeat failed for job %s", job_id)
            lease_lost.set()
            return


def _unique_output_path(
    output_path: str | None,
    lease_token: UUID,
) -> str | None:
    if output_path is None:
        return None

    path = Path(output_path)

    return str(
        path.with_name(
            f"{path.stem}.{lease_token.hex}{path.suffix}"
        )
    )


def process_claimed_job(
    job_id: UUID,
    worker_id: str,
    lease_token: UUID,
    job_type: str,
    input_path: str,
    output_path: str | None,
    config: dict,
) -> None:
    stop_event = threading.Event()
    lease_lost = threading.Event()
    temporary_output_path = None

    heartbeat_thread = threading.Thread(
        target=_heartbeat_loop,
        args=(
            job_id,
            worker_id,
            lease_token,
            stop_event,
            lease_lost,
        ),
        daemon=True,
    )

    heartbeat_thread.start()

    try:
        produces_output = job_type in {
            "audio_processing",
            "video_processing",
            "thumbnail_generation",
            "video_render",
            "timeline_render",
        }

        temporary_output_path = (
            _unique_output_path(output_path, lease_token)
            if produces_output
            else None
        )

        result_metadata = process_media_job(
            job_type=job_type,
            input_path=input_path,
            output_path=temporary_output_path,
            config=config,
        )

        if lease_lost.is_set():
            logger.warning("Discarding stale result for job %s", job_id)
            return

        with SessionLocal() as db:
            if temporary_output_path and output_path:
                completed = complete_job_with_output(
                    db,
                    job_id,
                    worker_id,
                    lease_token,
                    temporary_output_path,
                    output_path,
                    result_metadata,
                )
            else:
                completed = complete_job(
                    db,
                    job_id,
                    worker_id,
                    lease_token,
                    result_metadata=result_metadata,
                )

        if completed:
            logger.info("Completed media job %s", job_id)
        else:
            logger.warning("Job %s lost its lease before completion", job_id)

    except Exception as exc:
        logger.exception("Media job failed: %s", job_id)

        try:
            with SessionLocal() as db:
                failed = fail_job(
                    db,
                    job_id,
                    worker_id,
                    lease_token,
                    str(exc)[:4000],
                )

            if not failed:
                logger.warning("Could not mark job %s failed: lease lost", job_id)

        except Exception:
            logger.exception("Could not update failed job %s", job_id)

    finally:
        stop_event.set()
        heartbeat_thread.join(timeout=5)
        _cleanup_temporary_output(temporary_output_path)


def run_worker() -> None:
    validate_runtime()
    worker_id = settings.WORKER_ID

    logger.info("Starting worker: %s", worker_id)

    while True:
        try:
            with SessionLocal() as db:
                recovered = recover_expired_jobs(db)

            if recovered:
                logger.warning(
                    "Recovered %s expired media jobs",
                    recovered,
                )

            with SessionLocal() as db:
                job = claim_next_job(db, worker_id)

                if job is None:
                    job_data = None
                else:
                    job_data = {
                        "id": job.id,
                        "lease_token": job.lease_token,
                        "job_type": job.job_type,
                        "input_path": job.input_path,
                        "output_path": job.output_path,
                        "config": job.config or {},
                    }

            if job_data is None:
                time.sleep(settings.WORKER_POLL_INTERVAL)
                continue

            logger.info(
                "Claimed job %s (%s)",
                job_data["id"],
                job_data["job_type"],
            )

            process_claimed_job(
                job_id=job_data["id"],
                worker_id=worker_id,
                lease_token=job_data["lease_token"],
                job_type=job_data["job_type"],
                input_path=job_data["input_path"],
                output_path=job_data["output_path"],
                config=job_data["config"],
            )

        except KeyboardInterrupt:
            logger.info("Worker shutdown requested")
            break

        except Exception:
            logger.exception("Worker loop error")
            time.sleep(settings.WORKER_POLL_INTERVAL)


def _cleanup_temporary_output(path: str | None) -> None:
    if not path:
        return

    try:
        resolve_input_path(path).unlink()
    except FileNotFoundError:
        pass
    except Exception:
        logger.exception("Could not clean temporary output: %s", path)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    run_worker()


if __name__ == "__main__":
    main()
