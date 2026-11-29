# Лабораторная работа №8 — валидация и обработка ошибок (Studly)

## Правила валидации по сущностям

| Таблица / DTO | Основные правила DTO | Соответствующие ограничения БД |
|---|---|---|
| users | email 3–255 и формат email; password 8–255; name 1–255; role из student/parent/teacher/admin; theme из light/dark/system; avatar_url до 500 | NOT NULL, UNIQUE(email), длины VARCHAR, CHECK role/theme |
| subjects | user_id > 0; name 1–255; color `#RRGGBB`; category до 50; time_studied_minutes ≥ 0 | FK users, NOT NULL, VARCHAR, CHECK color и minutes |
| tasks | subject_id > 0; title 1–500; priority low/medium/high; description nullable; due_date datetime | FK subjects, NOT NULL, VARCHAR, CHECK priority |
| goals | user_id > 0; title 1–500; type daily/weekly/monthly; target_value > 0; current_value ≥ 0; color `#RRGGBB`; period_end ≥ period_start | FK users, NOT NULL, CHECK type/values/color/period |
| achievements | code 1–100; title 1–255; icon_name до 100; color `#RRGGBB` или null | UNIQUE(code), NOT NULL, VARCHAR, CHECK color |
| study_sessions | user_id > 0; subject_id > 0 или null; goal 1–500; work_interval > 0; breaks ≥ 0; intervals_count > 0; duration_minutes > 0; status из допустимого списка | FK users/subjects, NOT NULL, CHECK чисел и status |
| pomodoro_intervals | session_id > 0; index_in_session > 0; type work/short_break/long_break; planned_minutes > 0; actual_minutes ≥ 0 или null; finished_at не раньше started_at | FK sessions, UNIQUE(session_id,index), CHECK type/чисел |
| study_time_logs | user_id > 0; subject_id/session_id > 0 или null; minutes_studied/tasks_completed ≥ 0 | FK, UNIQUE(user_id,date), CHECK чисел |
| activity_zones | user_id > 0; time_slot 1–20; score ≥ 0; time_end позже time_start | FK users, NOT NULL, CHECK score и time_end > time_start |
| invitations | code 1–100; type parent/student; email валидного формата или null; created_by_user_id > 0; target_user_id > 0 или null; status pending/accepted/expired | UNIQUE(code), FK, CHECK type/status |
| parent_children | parent_id и child_id > 0 и различны | FK users, UNIQUE(parent_id,child_id), CHECK parent_id <> child_id |
| user_achievements | user_id/achievement_id > 0; progress 0–100; unlocked_at nullable | FK, PK(user_id,achievement_id), CHECK progress |
| user_invite_codes | user_id > 0; code 1–20; expires_at nullable | FK users, UNIQUE(code), NOT NULL |

## Централизованный формат ошибок

Все ошибки возвращаются в общем формате:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "request validation failed",
    "details": [{"field": "name", "issue": "String should have at least 1 character"}],
    "requestId": "UUID",
    "timestamp": "2026-11-18T00:00:00Z"
  }
}
```

Коды: `VALIDATION_ERROR` (400), `MALFORMED_JSON` (400), `INVALID_INPUT` (400), `NOT_FOUND` (404), `CONFLICT` (409), `INTERNAL_ERROR` (500). Для неизвестных полей, неверного JSON и неверных типов возвращается `MALFORMED_JSON`. Для 500 клиент получает только `internal server error`; полное исключение записывается в журнал с `requestId`.

Каждому запросу middleware присваивает UUID. Он передаётся в заголовке `X-Request-ID` и в теле ошибки.

## Проверки и запуск

```bash
pip install -r requirements-dev.txt
pytest -q
```

HTTP-тесты находятся в `tests/http/test_error_contract.py`: ошибки валидации, 404, скрытие внутренней ошибки 500, неизвестное поле и диапазон `limit`.

## Проверки вручную

```bash
API=http://localhost:8080/api/v1

# Несколько ошибочных полей
curl -i -X POST "$API/subjects" -H "Content-Type: application/json" \
  -d '{"user_id":1,"name":"","color":"red","time_studied_minutes":-1}'

# Неизвестное поле
curl -i -X POST "$API/subjects" -H "Content-Type: application/json" \
  -d '{"user_id":1,"name":"Math","role":"admin"}'

# Неверный limit
curl -i "$API/subjects?limit=1000"
```
