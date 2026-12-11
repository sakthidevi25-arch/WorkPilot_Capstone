from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.models.knowledge import (
    AuditLog,
    Project,
    ProjectMember,
    User,
)
from app.models.db import get_session_factory

ROLE_RANK = {"viewer": 1, "editor": 2, "owner": 3, "admin": 4}
VALID_PROJECT_ROLES = {"viewer", "editor", "owner"}
VALID_USER_ROLES = {"member", "admin"}


def unauthorized(message: str = "Authentication is required.") -> AppError:
    return AppError(message, status_code=401, code="unauthorized")


def forbidden(message: str = "You do not have permission to perform this action.") -> AppError:
    return AppError(message, status_code=403, code="forbidden")


def get_user_by_identifier(db: Session, identifier: str) -> User | None:
    cleaned = (identifier or "").strip()
    if not cleaned:
        return None
    statement = select(User).where(
        func.lower(User.email) == cleaned.lower(), User.is_active.is_(True)
    )
    user = db.execute(statement).scalar_one_or_none()
    if user is not None:
        return user
    return db.get(User, cleaned)


def get_default_user(db: Session) -> User:
    settings = get_settings()
    user = get_user_by_identifier(db, settings.default_admin_email)
    if user is None:
        user = db.execute(select(User).where(User.is_active.is_(True)).limit(1)).scalar_one_or_none()
    if user is None:
        raise unauthorized("No active WorkPilot user is configured.")
    return user


def project_role(db: Session, user: User, project_id: str) -> str | None:
    if user.role == "admin":
        return "admin"
    statement = select(ProjectMember.role).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user.id,
    )
    return db.execute(statement).scalar_one_or_none()


def require_project_access(
    db: Session,
    user: User,
    project_id: str,
    *,
    minimum: str = "viewer",
) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")
    role = project_role(db, user, project_id)
    if role is None:
        raise forbidden("You are not a member of this project.")
    if ROLE_RANK.get(role, 0) < ROLE_RANK.get(minimum, 1):
        raise forbidden("Your project role does not allow this action.")
    return project


def require_admin(user: User) -> None:
    if user.role != "admin":
        raise forbidden("Administrator access is required for GitHub integration.")


def accessible_projects(db: Session, user: User) -> list[Project]:
    if user.role == "admin":
        statement = select(Project).order_by(Project.name)
        return list(db.execute(statement).scalars().all())
    statement = (
        select(Project)
        .join(ProjectMember, ProjectMember.project_id == Project.id)
        .where(ProjectMember.user_id == user.id)
        .order_by(Project.name)
    )
    return list(db.execute(statement).scalars().all())


def resolve_project(
    db: Session,
    user: User,
    *,
    project_id: str | None = None,
    workspace: str | None = None,
) -> Project:
    settings = get_settings()
    if project_id:
        return require_project_access(db, user, project_id)

    accessible = accessible_projects(db, user)
    if not accessible:
        raise forbidden("You do not have access to any project.")

    if workspace:
        lowered = workspace.strip().lower()
        for project in accessible:
            if project.slug.lower() == lowered or project.name.lower() == lowered:
                return project

    for project in accessible:
        if project.slug == settings.default_project_slug:
            return project
    return accessible[0]


def project_counts(db: Session, project: Project) -> tuple[int, int]:
    from app.models.knowledge import KnowledgeDocument

    total = db.execute(
        select(func.count(KnowledgeDocument.id)).where(
            KnowledgeDocument.project_id == project.id
        )
    ).scalar_one()
    indexed = db.execute(
        select(func.count(KnowledgeDocument.id)).where(
            KnowledgeDocument.project_id == project.id,
            KnowledgeDocument.status == "indexed",
        )
    ).scalar_one()
    return int(total), int(indexed)


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return slug[:100] or "project"


def create_project(
    db: Session,
    *,
    user: User,
    name: str,
    description: str = "",
    slug: str | None = None,
) -> Project:
    cleaned_name = " ".join(name.strip().split())
    if not cleaned_name:
        raise AppError("Project name cannot be blank.", status_code=422, code="validation_error")
    candidate = slugify(slug or cleaned_name)
    base = candidate
    suffix = 2
    while db.execute(select(Project.id).where(Project.slug == candidate)).first():
        candidate = f"{base}-{suffix}"
        suffix += 1
    project = Project(
        name=cleaned_name,
        slug=candidate,
        description=description.strip(),
        created_by=user.id,
    )
    db.add(project)
    db.flush()
    db.add(ProjectMember(project_id=project.id, user_id=user.id, role="owner"))
    audit(
        db,
        user=user,
        project_id=project.id,
        action="project.created",
        resource_type="project",
        resource_id=project.id,
        detail=cleaned_name,
    )
    db.commit()
    db.refresh(project)
    return project


def audit(
    db: Session,
    *,
    user: User | None,
    project_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    detail: str = "",
) -> None:
    db.add(
        AuditLog(
            project_id=project_id,
            user_id=user.id if user else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            detail=detail[:2000],
        )
    )


def utcnow_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def seed_defaults() -> None:
    """Seed a local admin, a regular member, and the default projects."""
    settings = get_settings()
    factory = get_session_factory()
    with factory() as db:
        admin = get_user_by_identifier(db, settings.default_admin_email)
        if admin is None:
            admin = User(
                email=settings.default_admin_email,
                display_name="WorkPilot Admin",
                role="admin",
            )
            db.add(admin)
            db.flush()

        member = get_user_by_identifier(db, settings.default_member_email)
        if member is None:
            member = User(
                email=settings.default_member_email,
                display_name="Project Engineer",
                role="member",
            )
            db.add(member)
            db.flush()

        project_specs = [
            (
                "WorkPilot Capstone",
                "workpilot-capstone",
                "WorkPilot product architecture, runbooks and engineering knowledge.",
            ),
            (
                "Platform Sandbox",
                "platform-sandbox",
                "Shared platform experiments and integration notes.",
            ),
            (
                "Personal Scratchpad",
                "personal-scratchpad",
                "Private scratch documents and research notes.",
            ),
        ]
        projects: list[Project] = []
        for name, slug, description in project_specs:
            project = db.execute(select(Project).where(Project.slug == slug)).scalar_one_or_none()
            if project is None:
                project = Project(
                    name=name,
                    slug=slug,
                    description=description,
                    created_by=admin.id,
                )
                db.add(project)
                db.flush()
            projects.append(project)

        for project in projects:
            for user, role in ((admin, "owner"), (member, "viewer")):
                existing = db.execute(
                    select(ProjectMember).where(
                        ProjectMember.project_id == project.id,
                        ProjectMember.user_id == user.id,
                    )
                ).scalar_one_or_none()
                if existing is None:
                    db.add(
                        ProjectMember(
                            project_id=project.id,
                            user_id=user.id,
                            role=role,
                        )
                    )
        db.commit()


def project_with_relations(db: Session, project_id: str) -> Project | None:
    statement = (
        select(Project)
        .where(Project.id == project_id)
        .options(selectinload(Project.github_integration))
    )
    return db.execute(statement).scalar_one_or_none()
