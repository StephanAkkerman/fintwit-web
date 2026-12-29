# Documentation Index

Use these files to track migration progress and integration status.

- `docs/configuration.md`: every environment variable, its default, and what it controls.
- `docs/migration-status.md`: what is implemented now, what is partially wired, and what is still missing.
- `docs/api-frontend-coverage.md`: backend API inventory, data source, payload summary, and frontend connection status.
- `docs/frontend-integration-map.md`: frontend component and hook map, including mounted vs unmounted features.
- `docs/dataset-export.md`: exporting public tweets (subscriber posts excluded) to JSONL / Hugging Face.
- `docs/failed-strategies.md`: trading ideas that were tested and did not work, with the numbers and why.

## Update Policy

When any API, service, hook, or UI feature changes, update these docs in the same change.
When a strategy or signal test fails, add it to `docs/failed-strategies.md`.
