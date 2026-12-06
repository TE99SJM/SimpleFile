# Agent instructions

Use the CIDER workflow (Clarify, Inscribe, Divide, Execute, Review) for changes here. The current brief, spec, tickets and review are in `docs/cider/`; keep them accurate when behavior changes. Never claim a check passed unless it was run. Reusable commands go in `docs/cider/command-catalog.csv`.

- Rename and preview logic stays UI-free (`app/core.py`, `app/preview.py`) so it is testable without a display.
- SimpleFile must never overwrite, move, or delete a user's file; it only renames the item the user chose.
- Windows naming rules are enforced on every OS.
