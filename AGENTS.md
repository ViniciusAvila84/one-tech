# OneTech development rules

- Every OneTech-owned model must use a UUID primary key (`UUIDField` with `uuid.uuid4`) instead of a sequential ID whenever the database supports it.
- Keep Django framework-managed tables and their primary keys under Django's defaults.
- Use the shared `Status` model for lifecycle states on OneTech entities; do not add separate free-text status fields.
- Add initial reference/catalog records through versioned data migrations, using stable codes rather than hardcoded labels in business logic.
- Record every successful platform mutation in `SystemLog`. Use `core.audit.record_system_log` for a specific action and object ID; include an optional user-provided reason when it adds business context. The mutation middleware is a fallback for HTTP writes, not a replacement for meaningful events; background/system work must record `actor_id="System"`.
- Treat system logs as immutable audit data: do not add application/admin actions to edit or delete them. The log model is the explicit exception to the UUID primary-key rule because it requires a sequential numeric ID.
- Every non-Super-Admin user must be linked to a company. User onboarding screens may create only Administrator or Analyst accounts; newly issued or reset temporary passwords must set `must_change_password` and block application access until the first-login password change succeeds.
- Super Admin alone may access **Configurações** (companies, statuses, and system logs) and Django Admin. Company Administrators may manage users only within their own company; enforce this in view querysets and form validation, not only in navigation.
- Profile editing is reached from the account-name **Editar** action, not the sidebar. A company Administrator may demote their own role to Analyst, but company Administrators cannot promote existing Analysts to Administrator; new accounts may still be created with either company role. Application forms must never grant Super Admin.
- Keep each domain model in `core/models/` and organize forms and request handlers in feature modules under `core/forms/` and `core/views/`. Django views own controller responsibilities; do not introduce a parallel controller layer for the same request flow. Keep package exports needed by Django and historical migrations intact.
