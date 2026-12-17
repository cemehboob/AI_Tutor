"""Service-level authorization & ownership enforcement."""

from __future__ import annotations

from dataclasses import dataclass

from database.repository import AuthorizationError


@dataclass(frozen=True)
class Actor:
    user_id: str | None
    role: str  # 'guest', 'student', 'admin'

    @property
    def is_authenticated(self) -> bool:
        return self.user_id is not None and self.role in ("student", "admin")

    @property
    def is_admin(self) -> bool:
        return self.role == "admin" and self.user_id is not None


class AuthorizationService:
    """Enforces server-side RBAC and owner-scoped access before DB calls."""

    @staticmethod
    def require_authenticated(actor: Actor) -> str:
        if not actor.is_authenticated or not actor.user_id:
            raise AuthorizationError("Authentication is required for this action.")
        return actor.user_id

    @staticmethod
    def require_owner(actor: Actor, resource_owner_id: str) -> str:
        uid = AuthorizationService.require_authenticated(actor)
        if uid != resource_owner_id:
            raise AuthorizationError("You are not authorized to access another learner's private records.")
        return uid

    @staticmethod
    def require_admin(actor: Actor) -> str:
        uid = AuthorizationService.require_authenticated(actor)
        if not actor.is_admin:
            raise AuthorizationError("Administrator privileges are required for this action.")
        return uid

    @staticmethod
    def reject_role_escalation(update_payload: dict) -> None:
        if "role" in update_payload:
            raise AuthorizationError("Users cannot assign or update their own role.")
