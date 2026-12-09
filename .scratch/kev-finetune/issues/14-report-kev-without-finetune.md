# Report: what is built and where Kev fits without fine-tuning

Type: research
Status: resolved
Assignee: aditya
Blocked by: 13

## Question

With training and fine-tuning dropped: what does `predict` already do and how does it work end to end, what did the kevfit build produce before it was reverted, and where can an untrained (zero-shot) Kev fit in without breaking ADR 0001?

## Answer

Full report: [state-of-play.md](../assets/state-of-play.md).

- Kev-family is already in the product zero-shot: Jev (TypeSafe, `jev-1.13.0`) scores News Factors into capped Projected Goals multipliers.
- kevfit build: code done, never run on real data, no evidence Kev helps; archived on `archive/kevfit-build`.
- Fits, ranked: (1) local kev-4b via `kev.serve` as a drop-in for Jev (`TypeSafeClient(base_url=...)`); (2) more zero-shot news questions as capped adjustments; (3) shadow 1X2 opinion logged, no influence; (4) temperature-only calibration on settled Predictions.
- Next: redraw the destination (see report §4).
