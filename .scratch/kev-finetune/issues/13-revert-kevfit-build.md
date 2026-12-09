# Revert the kevfit build

Type: task
Status: resolved
Assignee: aditya
Blocked by: none

## Question

Training and fine-tuning are dropped (user, 2026-12-08). Remove everything the build map (`.scratch/kev-finetune-build/`) added to `main`, keeping it recoverable, and leave `predict` exactly as on `origin/main`.

## Answer

Done 2026-12-08.

- Archived all build work as one commit `643fde1` on local branch `archive/kevfit-build` (not pushed): `src/kevfit/`, `tests/kevfit/`, `experiments/*.toml`, `vendor/kev/`, `docs/superpowers/specs/2026-12-08-kev-finetune.md`, and the edits to `GLOSSARY.md` (Match Features terms), `pyproject.toml` (extras, `kevfit` script), `aliases.toml` (QPR), `tests/test_backtest.py`, `uv.lock`.
- `main` working tree now matches `origin/main` (only untracked: `.scratch/`, `.claude/`, `TODO.md`, the research doc). `uv sync` re-run.
- `uv run pytest`: 560 passed, 1 failed (`test_missing_token_is_a_clear_error`), pre-existing: it reads the real `~/.predict/.env`; passes with an empty `HOME`.
- Left alone (ask before deleting): `~/.predict/kevfit/` (1.0 GB raw Understat/couk files, features, runs, kev source), research branches `research/*`, stale worktree `.claude/worktrees/agent-a67c3a094f68b5bd3`, branches `worktree-agent-*`.
- Restore with `git checkout archive/kevfit-build -- .` or `git merge archive/kevfit-build`.
