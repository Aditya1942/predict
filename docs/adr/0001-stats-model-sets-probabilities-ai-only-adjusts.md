# Stats model sets the probabilities; AI only adjusts them

Every Market's probability comes from one goals model: Projected Goals for each team from a time-decayed Dixon-Coles fit (Team Strength, plus League Strength for Champions League Matches), with every Market (Match Result, Total Goals 1.5, Total Goals 2.5) calculated from the one resulting score grid. The AI models never output a final probability: Claude researches Team News into a News Dossier, Kev (kev-4b run locally, zero-shot, not fine-tuned) scores its impact, and code turns those scores into capped adjustments to Projected Goals. Claude's Conclusion is text only. API-Football's Second Opinion is shown beside the Prediction, never mixed in. We chose this over asking an AI "who wins?" because AI-guessed percentages aren't calibrated, and asking about each Market separately produces contradictions (e.g. 75% Over 2.5 but 85% Under 1.5). One scoreline distribution keeps every Market consistent.

Amended 2026-12-09 for the v2 rewrite ([spec](../specs/2026-12-09-predict-rewrite.md)): Markets cut to three (BTTS, Team Goals dropped); season xG + form + ClubElo replaced by the Dixon-Coles fit + League Strength; Prediction Log scoring dropped (Prediction History is never scored); Second Opinion added. The rule itself is unchanged.

Amended 2026-12-10: Kev is the preferred News Scorer, not a required one. When Kev can't answer (not running, an error, an answer that can't be read), Claude scores the same questions, giving a probability for each level and for each start question. Those are Claude's stated probabilities, not calibrated likelihoods, which is the weakness this ADR rejects for Market probabilities. We accept it here because they only move the Nudge, which is capped at 0.75–1.25 on Projected Goals; the Market probabilities still come from the one score grid. Scores are cached per scorer, so Kev rescores once it is back. Removing Kev outright was rejected: it would give up calibrated level probabilities for every Prediction, not just the ones made while Kev is down.

## Considered Options

- **AI only** (web search + "give me the %"): fastest to build, numbers unreliable and inconsistent across Markets.
- **Jev answers each Market directly**: calibrated per question, but still inconsistent across Markets.
- **Stats model only**: consistent, but blind to injuries, suspensions and rotation.
