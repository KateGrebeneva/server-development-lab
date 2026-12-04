from dataclasses import dataclass

ADMIN_ROLE = "admin"


@dataclass(frozen=True)
class Actor:
    user_id: int
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == ADMIN_ROLE
