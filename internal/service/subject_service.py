from internal.domain import Actor, ErrInvalidInput, Subject
from internal.repository.repository import SubjectRepository
from internal.service.access import ensure_owner_or_admin, owner_scope


class SubjectService:
    """Бизнес-операции над учебными предметами.

    Обычный пользователь работает только со своими предметами, администратор — со всеми.
    """

    def __init__(self, subjects: SubjectRepository) -> None:
        self._subjects = subjects

    async def create(self, subject: Subject, *, actor: Actor) -> Subject:
        ensure_owner_or_admin(actor, subject.user_id)
        subject.name = subject.name.strip()
        if not subject.name:
            raise ErrInvalidInput("subject name must not be empty")
        if subject.time_studied_minutes < 0:
            raise ErrInvalidInput("time_studied_minutes must be >= 0")
        return await self._subjects.create(subject)

    async def get(self, subject_id: int, *, actor: Actor) -> Subject:
        subject = await self._subjects.get_by_id(subject_id)
        ensure_owner_or_admin(actor, subject.user_id)
        return subject

    async def list(self, limit: int = 20, offset: int = 0, *, actor: Actor) -> list[Subject]:
        return await self._subjects.list(
            max(1, min(limit, 100)), max(0, offset), owner_scope(actor)
        )

    async def update(self, subject_id: int, subject: Subject, *, actor: Actor) -> Subject:
        existing = await self.get(subject_id, actor=actor)
        # Владельца предмета нельзя сменить: user_id в теле должен совпадать с текущим
        # пользователем (для администратора — любой допустимый).
        ensure_owner_or_admin(actor, subject.user_id)
        subject.name = subject.name.strip()
        if not subject.name:
            raise ErrInvalidInput("subject name must not be empty")
        if subject.time_studied_minutes < 0:
            raise ErrInvalidInput("time_studied_minutes must be >= 0")
        subject.id = subject_id
        subject.user_id = existing.user_id
        await self._subjects.update(subject)
        return await self._subjects.get_by_id(subject_id)

    async def delete(self, subject_id: int, *, actor: Actor) -> None:
        await self.get(subject_id, actor=actor)
        await self._subjects.delete(subject_id)
