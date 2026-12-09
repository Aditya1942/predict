# Local Kev replaces Jev, weights on the SSD

Type: task
Status: resolved
Assignee: aditya
Blocked by: 14

## Question

Replace hosted Jev (TypeSafe API) with kev-4b run locally (zero-shot, MLX), weights stored on the external SSD (`/Volumes/KINGSTON`), not the internal disk. (User, 2026-12-08: option 1 from the report.)

## Answer

- Code: `LocalKev` talks to `kev.serve` via `TypeSafeClient(base_url=KEV_URL)`; `TYPESAFE_API_KEY`/`JEV_MODEL` gone; `KEV_URL` (default `http://127.0.0.1:8009`, empty = off), `KEV_MODEL` (default `kev-4b`). Server down → stats-only with "Kev is not running at …; start it with scripts/kev-serve.sh". Jev→Kev rename across `src/`/`tests/`; old Predictions with `jev_model` still load and render as "Jev".
- Storage: kev source `/Volumes/KINGSTON/kev/src`, HF cache `/Volumes/KINGSTON/kev/hf` (exFAT, no symlinks → plain copies). Python env `~/.predict/kev-venv` (1 GB) on internal disk: exFAT AppleDouble files break venv installs.
- Launcher: `scripts/kev-serve.sh` (offline HF, SSD check).
- Tests: 561 pass; 1 pre-existing env-dependent failure.
- Weights downloaded: 8.9 GB on SSD; internal disk unchanged. Server: `serving jaredpalmer/kev-4b on mps via mlx (bfloat16)`.
- Live check via `LocalKev` (3 Score + 1 Noul, Arsenal v Chelsea): 6.4 s cold, 1.7 s warm. Saka (top scorer) out → Major 0.65 (sensible); third-choice keeper ill → spread 0.25/0.25/0.32/0.17 (should be "no real change"; zero-shot weakness); Palmer doubtful → P(start) 0.37.
- Follow-up fog: zero-shot answers on trivial absences are mushy; compare vs old Jev answers stored in saved Predictions, or tighten the level wording.
- Not committed.
