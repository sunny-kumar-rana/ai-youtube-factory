# ruff: noqa: B008
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.episode import Episode
from app.models.production_task import ProductionTask
from app.schemas.production_task import (
    ProductionProgressResponse,
    ProductionTaskCreate,
    ProductionTaskResponse,
    ProductionTaskStatusUpdate,
    ProductionTaskUpdate,
    TaskPriority,
    TaskStatus,
    TaskType,
)

router = APIRouter(tags=["Production Tasks"])


STATUS_TRANSITIONS = {
    "pending": {"in_progress", "cancelled"},
    "in_progress": {"blocked", "completed", "cancelled"},
    "blocked": {"in_progress", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


def get_task_or_404(db: Session, task_id: UUID) -> ProductionTask:
    task = db.get(ProductionTask, task_id)

    if task is None:
        raise HTTPException(status_code=404, detail="Production task not found")

    return task


@router.post(
    "/episodes/{episode_id}/production-tasks",
    response_model=ProductionTaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_production_task(
    episode_id: UUID,
    task_data: ProductionTaskCreate,
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    if episode.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Cannot create tasks under an archived episode",
        )

    task = ProductionTask(
        episode_id=episode_id,
        **task_data.model_dump(),
    )

    db.add(task)
    db.commit()
    db.refresh(task)

    return task


@router.get(
    "/episodes/{episode_id}/production-tasks",
    response_model=list[ProductionTaskResponse],
)
def list_production_tasks(
    episode_id: UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    task_type: TaskType | None = Query(default=None),
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    assigned_to: str | None = Query(default=None, min_length=1),
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    query = select(ProductionTask).where(ProductionTask.episode_id == episode_id)

    if task_type:
        query = query.where(ProductionTask.task_type == task_type)

    if task_status:
        query = query.where(ProductionTask.status == task_status)

    if priority:
        query = query.where(ProductionTask.priority == priority)

    if assigned_to:
        query = query.where(ProductionTask.assigned_to == assigned_to)

    query = query.order_by(
        ProductionTask.created_at.desc(),
        ProductionTask.id,
    )
    query = query.offset(skip).limit(limit)

    return db.scalars(query).all()


@router.get(
    "/production-tasks/{task_id}",
    response_model=ProductionTaskResponse,
)
def get_production_task(
    task_id: UUID,
    db: Session = Depends(get_db),
):
    return get_task_or_404(db, task_id)


@router.patch(
    "/production-tasks/{task_id}",
    response_model=ProductionTaskResponse,
)
def update_production_task(
    task_id: UUID,
    task_data: ProductionTaskUpdate,
    db: Session = Depends(get_db),
):
    task = get_task_or_404(db, task_id)

    if task.status in {"completed", "cancelled"}:
        raise HTTPException(
            status_code=409,
            detail="Completed or cancelled tasks cannot be updated",
        )

    updates = task_data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No update fields provided",
        )

    for field, value in updates.items():
        setattr(task, field, value)

    db.commit()
    db.refresh(task)

    return task


@router.patch(
    "/production-tasks/{task_id}/status",
    response_model=ProductionTaskResponse,
)
def update_production_task_status(
    task_id: UUID,
    status_data: ProductionTaskStatusUpdate,
    db: Session = Depends(get_db),
):
    task = get_task_or_404(db, task_id)

    new_status = status_data.status

    if new_status == task.status:
        raise HTTPException(
            status_code=409,
            detail="Task already has this status",
        )

    allowed_transitions = STATUS_TRANSITIONS[task.status]

    if new_status not in allowed_transitions:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Cannot change task status from '{task.status}' to '{new_status}'"
            ),
        )

    now = datetime.now(UTC)

    task.status = new_status

    if new_status == "in_progress" and task.started_at is None:
        task.started_at = now

    if new_status == "completed":
        task.completed_at = now

    db.commit()
    db.refresh(task)

    return task


@router.get(
    "/episodes/{episode_id}/production-progress",
    response_model=ProductionProgressResponse,
)
def get_production_progress(
    episode_id: UUID,
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    counts_query = select(
        func.count(ProductionTask.id).label("total_tasks"),
        func.count(case((ProductionTask.status == "pending", 1))).label("pending"),
        func.count(case((ProductionTask.status == "in_progress", 1))).label(
            "in_progress"
        ),
        func.count(case((ProductionTask.status == "blocked", 1))).label("blocked"),
        func.count(case((ProductionTask.status == "completed", 1))).label("completed"),
        func.count(case((ProductionTask.status == "cancelled", 1))).label("cancelled"),
    ).where(ProductionTask.episode_id == episode_id)

    counts = db.execute(counts_query).one()

    total = counts.total_tasks
    completed = counts.completed

    active_total = total - counts.cancelled

    completion_percentage = (
        round((completed / active_total) * 100, 2) if active_total else 0.0
    )

    return ProductionProgressResponse(
        episode_id=episode_id,
        total_tasks=total,
        pending=counts.pending,
        in_progress=counts.in_progress,
        blocked=counts.blocked,
        completed=completed,
        cancelled=counts.cancelled,
        completion_percentage=completion_percentage,
    )
