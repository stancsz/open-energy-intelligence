# Contributing

OpenEnergy Intelligence is a clean-room, local-first project. Contributions should add general energy workflow capabilities without using Enverus source code, private product data, restricted account access, or datasets whose use and redistribution terms are unclear.

## Before adding a dataset or adapter

- Cite the authoritative source, file version/date, terms page and field guide.
- Keep downloaded source data and user uploads out of Git unless redistribution rights are explicit and documented.
- Preserve source identifiers, coordinate datum, reliability fields and row-level rejection reasons.
- Keep synthetic fixtures visibly synthetic and do not use them to claim operational accuracy.
- Label uncertain product status and distinguish public descriptions from tested software behavior.

## Local checks

```powershell
.\.venv\Scripts\python -m pytest backend/tests -q
cd web
npm ci
npm audit
npm run build
```

For a full local runtime check, run `docker compose up --build` and follow the acceptance protocol in `docs/research/benchmark-protocol.md`. Keep runtime evidence, source correctness and pilot task results separate in any change description.
