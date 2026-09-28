from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, WorkflowDefinition
from app.routers.auth import require_current_user
from app.schemas import WorkflowDefinitionResponse, WorkflowDefinitionUpsert
from app.services.workflow_builder import WorkflowValidationError, validate_workflow


router = APIRouter(prefix="/api/workflows", tags=["workflow-builder"])
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(require_current_user)]


def _owned(workflow_id: UUID, user: User, db: Session) -> WorkflowDefinition:
    workflow = db.scalar(select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id, WorkflowDefinition.user_id == user.id))
    if workflow is None:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    return workflow


def _validate(payload: WorkflowDefinitionUpsert) -> tuple[list[dict], list[dict]]:
    nodes = [node.model_dump() for node in payload.nodes]
    edges = [edge.model_dump() for edge in payload.edges]
    try:
        validate_workflow(nodes, edges)
    except WorkflowValidationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return nodes, edges


@router.get("", response_model=list[WorkflowDefinitionResponse])
def list_workflows(user: CurrentUser, db: DbSession, workflow_status: str | None = Query(default=None, alias="status")):
    query = select(WorkflowDefinition).where(WorkflowDefinition.user_id == user.id)
    if workflow_status is not None:
        if workflow_status not in {"draft", "published"}:
            raise HTTPException(status_code=422, detail="Invalid workflow status filter.")
        query = query.where(WorkflowDefinition.status == workflow_status)
    return list(db.scalars(query.order_by(WorkflowDefinition.updated_at.desc())))


@router.post("", response_model=WorkflowDefinitionResponse, status_code=status.HTTP_201_CREATED)
def create_workflow(payload: WorkflowDefinitionUpsert, user: CurrentUser, db: DbSession):
    nodes, edges = _validate(payload)
    workflow = WorkflowDefinition(user_id=user.id, name=payload.name.strip(), description=payload.description.strip(), nodes=nodes, edges=edges, status=payload.status)
    db.add(workflow)
    db.commit()
    db.refresh(workflow)
    return workflow


@router.get("/{workflow_id}", response_model=WorkflowDefinitionResponse)
def get_workflow(workflow_id: UUID, user: CurrentUser, db: DbSession):
    return _owned(workflow_id, user, db)


@router.put("/{workflow_id}", response_model=WorkflowDefinitionResponse)
def update_workflow(workflow_id: UUID, payload: WorkflowDefinitionUpsert, user: CurrentUser, db: DbSession):
    workflow = _owned(workflow_id, user, db)
    nodes, edges = _validate(payload)
    workflow.name = payload.name.strip()
    workflow.description = payload.description.strip()
    workflow.nodes = nodes
    workflow.edges = edges
    workflow.status = payload.status
    workflow.version += 1
    db.commit()
    db.refresh(workflow)
    return workflow


@router.delete("/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workflow(workflow_id: UUID, user: CurrentUser, db: DbSession):
    workflow = _owned(workflow_id, user, db)
    db.delete(workflow)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
