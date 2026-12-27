# Backend architecture areas

Planned modules: `db`, `models`, `schemas`, `repositories`, `services`, `agent`, `integrations`, and `workers`.

Database models, migrations, login endpoints, and persistence are intentionally not part of the initial scaffold. When implemented, private records will be tenant-scoped to the authenticated farmer, with farm-level relationships and source tracking for facts learned from chats or documents.
