# **Research Document: Fine-Tuning System One Decision Models (Kev / Jev) for Football Match Outcome & Expected Goals (xG) Prediction**

# **1\. Executive Summary & Architectural Fit**

Predicting association football outcomes (Home Win / Draw / Away Win) and Expected Goals (xG) requires well-calibrated probability distributions rather than deterministic class labels or verbose text generation. Traditional LLMs force a text-generation engine to emit structured predictions and then parse them back into code. By contrast, System One decision models—pioneered by [TypeSafe AI (Jev)](https://docs.typesafe.ai/introduction) and implemented as open-weight trainable models in jaredpalmer/kev—evaluate atomic, typed questions in parallel and in isolation against a shared state payload, directly outputting typed values, calibrated probability distributions, and confidence scores.

Because football is a low-scoring, high-variance sport where draws are notoriously hard to classify, a System One architecture is uniquely suited to hybrid tabular-plus-context prediction when paired with classical statistical priors (Dixon-Coles, Bivariate Poisson, Pi-ratings, and shot-level xG/xT/VAEP features). Rather than feeding raw match logs directly into the model, the optimal architecture computes rolling statistical priors from historical big match data, serializes them into a compact JSON `state`, and fine-tunes a Kev checkpoint (such as Kev-4B or Kev-9B) to output calibrated match outcome probabilities and ordered xG tiers.

# **2\. Architecture Analysis: TypeSafe (Jev) & jaredpalmer/kev**

## **2.1 System One Primitives Mapped to Football Prediction**

Both [TypeSafe's System One API](https://docs.typesafe.ai/introduction) and [Kev 1.0](https://github.com/jaredpalmer/kev) expose modular primitives evaluated in parallel against the same `state` without cross-question context rot:

| Primitive | Native Goal | Output Format | Football Prediction Mapping |
| :---- | :---- | :---- | :---- |
| **Choice** | Select one option from a fixed set | `choice`, `probabilities`, `confidence` | 3-way match result (`home_win`, `draw`, `away_win`), Double Chance, or Winning Margin band |
| **Noul** | Binary truth evaluation | `noul` (calibrated probability 0–1) | Binary markets & thresholds: Both Teams to Score (BTTS), Over 2.5 Goals, Home xG \> 1.5, Clean Sheet |
| **Score** | Ordered rubric rating | `score`, `probabilities`, `confidence` | Discretized Expected Goals (xG) buckets (e.g., 5 ordered tiers from `<0.75 xG` to `>2.50 xG`) or Match Tempo |

## **2.2 Kev 1.0 Model Family & Training Mechanics**

[Kev 1.0](https://github.com/jaredpalmer/kev) builds on Qwen3.5 and Qwen3.8 base models and ships with fitted temperature scaling for calibrated probabilities by default:

| Model | Base Model (Apache-2.0) | Fine-Tuning Architecture | Validated Context | Hardware Target |
| :---- | :---- | :---- | :---- | :---- |
| **Kev-0.8B** | Qwen3.5-0.8B-Base | Small adapter \+ pointer head on frozen base | 8,192 tokens | Any 4 GB GPU or Apple Silicon (MLX) |
| **Kev-4B** | Qwen3.5-4B-Base | Small adapter \+ pointer head on frozen base | 8,192 tokens | 12 GB+ GPU / L40S / H100 / 24–32 GB Apple Silicon (MLX) |
| **Kev-9B** | Qwen3.5-9B-Base | Small adapter \+ pointer head on frozen base | 8,192 tokens | L40S / H100 / 32 GB+ Mac |
| **Kev-27B** | Qwen3.8-27B (post-trained) | Full-weight fine-tune (51 GB) | 65,536 tokens | 80 GB GPU (H100/H200/B200) / 96–128 GB Mac |

**Key Training Mechanics from [kev-finetune](https://github.com/jaredpalmer/kev/blob/main/skills/kev-finetune/README.md):**

* **Loss Function:** Adapter and pointer head are fine-tuned jointly using cross-entropy loss on the ground-truth answer key.  
* **Post-Hoc Calibration:** Every fine-tune fits a dedicated scalar temperature `T` on the validation set (`softmax(logits / T)`) so predicted probabilities align with empirical frequencies (measured by Brier score).  
* **Criteria as Feature Engineering:** The `criteria` descriptions inside each question act as semantic anchors that the pointer head attends to; tightly defined, mutually exclusive criteria directly improve accuracy and calibration.

# **3\. Core Mathematical Foundations of Football Prediction**

To engineer high-signal inputs for fine-tuning—and to build strong statistical baselines to benchmark or ensemble against Kev—five mathematical frameworks dominate the literature.

## **3.1 Independent Poisson & Dixon-Coles (1997) Model**

Building on Maher (1982), [Dixon & Coles (1997)](https://www.ajbuckeconbikesail.net/wkpapers/Airports/MVPoisson/soccer_betting.pdf) model home goals X and away goals Y using team-specific attack (α) and defense (β) parameters plus a home advantage factor (γ):

* Expected Home Goals: λ \= α\_i × β\_j × γ  
* Expected Away Goals: μ \= α\_j × β\_i

Because independent Poisson underestimates 0–0 and 1–1 draws and overestimates 1–0 and 0–1 results, Dixon & Coles introduce a low-score dependence correction τ\_(λ,μ)(x, y) parameterized by ρ:

* P(X \= x, Y \= y) \= τ\_(λ,μ)(x, y) × \[ (λ^x × e^(-λ)) / x\! \] × \[ (μ^y × e^(-μ)) / y\! \]  
* Where τ\_(λ,μ)(x, y) equals:  
  * 1 \- λ × μ × ρ, if (x, y) \= (0, 0\)  
  * 1 \+ λ × ρ, if (x, y) \= (0, 1\)  
  * 1 \+ μ × ρ, if (x, y) \= (1, 0\)  
  * 1 \- ρ, if (x, y) \= (1, 1\)  
  * 1, otherwise

**Exponential Time-Decay Weighting:** Recent matches carry more signal about current team form. Dixon & Coles weight each historical match k played at time t\_k relative to prediction time t using φ(t \- t\_k) \= exp(-ξ × (t \- t\_k)), maximizing the time-weighted pseudo-log-likelihood. Extensions such as [Karlis et al. (2023)](https://arxiv.org/pdf/2307.02139) generalize this via Sarmanov families and Negative Binomial marginals to handle overdispersion.

## **3.2 Bivariate Poisson & Skellam Distribution (Karlis & Ntzoufras, 2003\)**

[Karlis & Ntzoufras (2003)](http://www2.stat-athens.aueb.gr/~jbn/papers2/08_Karlis_Ntzoufras_2003_RSSD.pdf) explicitly model covariance between opposing teams' goals via a shared Poisson component X\_3 representing match tempo, weather, or tactical openness:

* X \= X\_1 \+ X\_3, Y \= X\_2 \+ X\_3, where X\_k \~ Poisson(λ\_k)  
* Marginals: E\[X\] \= λ\_1 \+ λ\_3, E\[Y\] \= λ\_2 \+ λ\_3, and Cov(X, Y) \= λ\_3  
* Joint PMF: P(X \= x, Y \= y) \= exp(-(λ\_1 \+ λ\_2 \+ λ\_3)) × (λ\_1^x / x\!) × (λ\_2^y / y\!) × Σ\_{k=0}^{min(x,y)} \[ C(x,k) × C(y,k) × k\! × (λ\_3 / (λ\_1 × λ\_2))^k \]

The goal difference Z \= X \- Y cancels out λ\_3 and follows a **Skellam distribution**, allowing direct computation of P(Home Win) \= P(Z \> 0), P(Draw) \= P(Z \= 0), and P(Away Win) \= P(Z \< 0). Dynamic state-space extensions ([Koopman & Lit, 2012](https://papers.tinbergen.nl/12099.pdf)) let attack and defense parameters evolve stochastically via autoregressive processes across matchweeks.

## **3.3 Dynamic Pi-Ratings (Constantinou & Fenton, 2013\)**

[Constantinou & Fenton (2013)](https://www.researchgate.net/publication/236944354_Determining_the_level_of_ability_of_football_teams_by_dynamic_ratings_based_on_the_relative_discrepancies_in_scores_between_adversaries) introduced **π-ratings**, which outperform standard Elo in football because they maintain separate Home (R\_H) and Away (R\_A) ratings per team and apply diminishing returns to blowout margins:

* Expected Goal Difference: g\_hat \= b^(\|R\_H\| / c) \- 1 (signed by R\_H) minus b^(\|R\_A\| / c) \- 1 (signed by R\_A), typically with b \= 10, c \= 3\.  
* Prediction Error: e \= \|g\_actual \- g\_hat\|, compressed logarithmically via ψ(e) \= c × log\_10(1 \+ e) so a 6–0 win does not overly distort ratings compared to a 3–0 win.  
* Dual Update Rule:  
  * Direct update (e.g., home team's home rating): R\_H\_new \= R\_H \+ ψ(e) × λ\_learn  
  * Cross-venue catch-up update (home team's away rating): R\_A\_new \= R\_A \+ (R\_H\_new \- R\_H) × γ\_catchup  
* Overall team rating: R \= (R\_H \+ R\_A) / 2\.

## **3.4 Expected Goals (xG) Mathematical Formulation**

[Expected Goals (xG)](https://en.wikipedia.org/wiki/Expected_goals) models each shot i as a Bernoulli trial X\_i ∈ {0, 1} with scoring probability p\_i \= P(X\_i \= 1 \| features\_i):

* **Geometry (on a 120 × 80 pitch where goal center is (120, 40\) and posts are at y \= 36 and y \= 44):**  
  * Euclidean distance to goal center: d \= √((120 \- x)² \+ (40 \- y)²)  
  * Viewing angle θ between the two goalposts (width w \= 8 units): θ \= arctan( (w × (120 \- x)) / ((120 \- x)² \+ (40 \- y)² \- (w/2)²) )  
* **Logistic / Gradient-Boosted Estimation:**  
  * Logistic baseline ([Patrones Lab](https://patroneslab.com/en/projects/machine-learning-model-expected-goals-xg.html)): xG\_i \= 1 / (1 \+ exp(-(β\_0 \+ Σ β\_j × x\_ij)))  
  * Modern non-linear models ([XGBoost xG](https://medium.com/@philiprj2/building-a-football-xg-model-with-xgboost-5939161bb655)) capture interactions between distance, angle, body part, defensive pressure, goalkeeper position, and 1v1 state.  
* **Match-Level Aggregation:**  
  * Total Expected Goals: xG\_match \= Σ p\_i  
  * Variance (under approximate shot independence): Var(G) \= Σ p\_i × (1 \- p\_i)  
  * Probability of scoring at least one goal: P(G ≥ 1\) \= 1 \- Π (1 \- p\_i)  
  * **Crucial Insight for Prediction:** Rolling team xG and xGA (Expected Goals Against) have dramatically lower variance and higher future-goal predictive power than raw historical goals scored/conceded.

## **3.5 Action Valuation: Expected Threat (xT) & VAEP**

Shots represent less than 2% of on-ball match events. Two frameworks value all possession actions (passes, carries, dribbles) leading up to shots ([Decroos & Davis comparison](https://tomdecroos.github.io/reports/xt_vs_vaep.pdf)):

* **Expected Threat (xT — Karun Singh, 2019):** Models possession as a Markov chain over a pitch grid. Each zone z has value xT(z) \= s\_z × xG(z) \+ m\_z × Σ\_{z'} T(z → z') × xT(z'), where s\_z is shoot probability, m\_z is move probability, and T is the transition matrix. Action value is V\_xT(a) \= xT(z\_end) \- xT(z\_start).  
* **VAEP (Decroos et al., KDD 2019 — [IJCAI Extended Abstract](https://ijcai.org/proceedings/2020/648)):** Uses gradient-boosted trees on the last 3 actions \+ game context (scoreline, time remaining) to estimate short-term scoring probability P\_score(S\_i) and conceding probability P\_concede(S\_i):  
  * V\_VAEP(a\_i) \= \[P\_score(S\_i) \- P\_score(S\_{i-1})\] \- \[P\_concede(S\_i) \- P\_concede(S\_{i-1})\]  
* Aggregated team xT and VAEP per 90 minutes serve as elite leading indicators of underlying dominance.

# **4\. Key Research Papers & Machine Learning Algorithms**

## **4.1 Seminal Literature Reference Table**

| Paper / Study | Core Contribution | Primary Algorithm / Method | Key Takeaway for Your Model |
| :---- | :---- | :---- | :---- |
| [Dixon & Coles (1997)](https://www.ajbuckeconbikesail.net/wkpapers/Airports/MVPoisson/soccer_betting.pdf) | Time-decayed Poisson with low-score correlation τ | Maximum Likelihood Estimation (MLE) | Always include low-score draw adjustment & exponential recency decay |
| [Karlis & Ntzoufras (2003)](http://www2.stat-athens.aueb.gr/~jbn/papers2/08_Karlis_Ntzoufras_2003_RSSD.pdf) | Bivariate Poisson & Skellam goal-difference model | EM Algorithm / Bivariate Poisson | Captures match-level covariance (tempo/openness) between both teams |
| [Constantinou & Fenton (2012)](https://www.researchgate.net/publication/227378917_Solving_the_Problem_of_Inadequate_Scoring_Rules_for_Assessing_Probabilistic_Football_Forecast_Models) | Proved accuracy & Brier alone miss ordinal distance in {H, D, A} | Rank Probability Score (RPS) | Use RPS alongside Brier Score to evaluate match outcome calibration |
| [Constantinou & Fenton (2013)](https://www.researchgate.net/publication/236944354_Determining_the_level_of_ability_of_football_teams_by_dynamic_ratings_based_on_the_relative_discrepancies_in_scores_between_adversaries) | Dynamic home/away π-ratings outperforming Elo | Online exponential error-diminishing updates | Separate home/away strength features beat single composite ratings |
| [Decroos et al. (KDD 2019 / IJCAI 2020\)](https://ijcai.org/proceedings/2020/648) | Valuing all on-the-ball actions via VAEP | CatBoost / XGBoost on action sequences | Non-shot build-up metrics stabilize predictions when shot counts are noisy |
| [Ulster Event-Data Study (2024)](https://pure.ulster.ac.uk/ws/portalfiles/portal/213544031/2024156785.pdf) | Predicting match outcomes from StatsBomb event data | Random Forest (62.5% acc), SVM, Logistic Reg | Field tilt, carries xT, and attacking-third pass share strongly correlate with wins |
| [Stanford CS230 (2020)](https://cs230.stanford.edu/projects_spring_2020/reports/38854780.pdf) | Deep learning & sequence models on 10 EPL seasons | Logistic Reg, RF, MLP, LSTM | Sequential form (LSTM) outperformed static classifiers; draws remain hardest |
| [Soccer Prediction Challenge (2023/2024)](https://www.researchgate.net/publication/384294497_A_data-_and_knowledge-driven_framework_for_developing_machine_learning_models_to_predict_soccer_match_outcomes) | Open benchmark across 736 future matches | GBDTs (XGBoost/LightGBM/CatBoost) \+ Domain Priors | Domain-engineered ratings \+ GBDTs consistently beat deep nets on pure tabular data |

## **4.2 Algorithm Selection & Hybrid Ensemble Strategy**

Research consistently shows a clear performance hierarchy on structured football data:

* **Tabular Gradient-Boosted Trees (XGBoost / LightGBM / CatBoost):** Best for raw numerical feature interactions and shot-level xG estimation.  
* **Parametric Statistical Priors (Dixon-Coles, Pi-Ratings, Elo):** Best for low-variance strength estimation across small sample sizes and early-season matches.  
* **Fine-Tuned System One Decision Models (Kev-4B / Kev-9B):** Best when combining **structured numerical summaries** with **unstructured contextual signals** (injury reports, manager changes, tactical match previews, red-card suspensions, motivation/relegation stakes, weather) into calibrated probabilities in one forward pass.  
* **Recommended Production Architecture:** Compute Dixon-Coles / Pi-rating / rolling xG features from your big match dataset, include them inside the Kev `state` JSON alongside contextual metadata, and optionally ensemble Kev's calibrated probabilities with a LightGBM/XGBoost tabular model via stacked logistic meta-calibration.

# **5\. High-Signal Parameters & Feature Engineering from Big Match Data**

Never feed raw unaggregated play-by-play logs into a fine-tuned decision model—token bloat degrades accuracy and introduces noise. Instead, compute **strictly pre-match (point-in-time)** rolling features across multiple horizons (Last 5 matches for short-term form, Last 10–15 matches for medium-term stability, Season-to-date for baseline strength, plus Home-only and Away-only splits).

## **5.1 Master Feature Taxonomy for Fine-Tuning**

| Feature Category | High-Signal Parameters to Engineer | Why It Matters |
| :---- | :---- | :---- |
| **1\. Team Strength Priors** | Home & Away Pi-ratings, Elo rating & Elo delta, Dixon-Coles implied λ\_home / λ\_away & implied P(H/D/A), League table position & points-per-game (PPG) | Anchors the model to opponent-adjusted quality rather than raw win streaks |
| **2\. Rolling Expected Goals (xG)** | Rolling 5/10/15-match Non-Penalty xG (npxG), npxGA (against), npxGD (difference), Post-Shot xG (PSxG) minus Goals Conceded (goalkeeper form), Goals minus xG (finishing over/under-performance) | npxG predicts future goals far better than raw goals; finishing regression identifies "lucky" teams due to regress |
| **3\. Shot Quality & Creation** | Shots per 90, Shots on Target %, Average xG per shot (shot quality vs. volume), Big Chances created/conceded, Box touches per 90, Set-piece xG share | Separates high-volume low-quality shooters from teams creating high-probability box chances |
| **4\. Territorial & Possession Control** | **Field Tilt** \= Att-3rd Passes\_A / (Att-3rd Passes\_A \+ Att-3rd Passes\_B), Progressive passes/carries per 90, PPDA (Passes Allowed Per Defensive Action — pressing intensity), Rolling xT and VAEP per 90 | Captures territorial dominance and pressing styles ([Ulster Study](https://pure.ulster.ac.uk/ws/portalfiles/portal/213544031/2024156785.pdf) found 0.96 correlation between possession and carries xT) |
| **5\. Schedule, Fatigue & Context** | Days of rest since last match (home vs. away), Matches played in last 14 days (fixture congestion), Travel distance, Competition type (League vs. Cup / European knockout), Home/Away venue split | Fatigue and midweek European fixtures significantly suppress away xG and increase upset/draw variance |
| **6\. Squad & Tactical Signals (Unstructured/Semi-Structured)** | Missing key starters (aggregated minutes/xG share of injured or suspended players), Goalkeeper change, Recent manager change (new-manager bounce), Head-to-Head (H2H) last 5 meetings, Match stakes (title race, relegation battle, dead rubber) | Where a language-backbone model like Kev outperforms pure tabular GBDTs |
| **7\. Market Priors (Optional — Use Carefully)** | Pre-match closing/opening implied probabilities (de-vigged Pinnacle/Bet365 odds) | Extremely strong baseline; include ONLY if your inference pipeline will have live odds at prediction time, otherwise omit to prevent target-proxy reliance |

## **5.2 Critical Anti-Leakage Rules**

* **Strict Point-in-Time Computation:** Every rolling stat, Pi-rating, and Dixon-Coles parameter for match t MUST be calculated using only matches with timestamp \< t.  
* **No In-Match Stats in Pre-Match State:** Never include full-time shots, possession, red cards, or lineups unavailable before kickoff if predicting pre-match.  
* **Chronological Splitting (Not Random/Stratified):** Unlike customer-support datasets where [kev-finetune](https://aiml.training/docs/tutorials/fine-tune-kev-4b-decision-model/) uses stratified random splits, football data is temporal. Split strictly by season/date (e.g., Seasons 1–7 Train, Season 8 Validation \+ Temperature Calibration, Season 9–10 Held-Out Test) to prevent future-season leakage and team-identity memorization.

# **6\. Designing Your Kev / System One Fine-Tuning Pipeline**

## **6.1 Native Kev JSONL Schema for Football Prediction**

Keep each `state` payload compact (typically 400–900 tokens, well inside Kev-4B's 8,192-token validated context window). Below is a production-ready Kev training record combining quantitative priors with contextual notes:

```
{
  "state": {
    "match": "Arsenal vs Chelsea",
    "competition": "Premier League",
    "matchweek": 29,
    "home_team": {
      "pi_rating_home": 1.42,
      "elo": 1965,
      "last5_npxg": 2.14,
      "last5_npxga": 0.78,
      "last10_npxgd": 1.21,
      "field_tilt_last5": 0.68,
      "ppda_last5": 8.4,
      "rest_days": 4,
      "key_absences": "Starting RW (0.42 npxG+xA/90) doubtful"
    },
    "away_team": {
      "pi_rating_away": 0.65,
      "elo": 1820,
      "last5_npxg": 1.52,
      "last5_npxga": 1.31,
      "last10_npxgd": 0.34,
      "field_tilt_last5": 0.54,
      "ppda_last5": 10.2,
      "rest_days": 6,
      "key_absences": "First-choice CB suspended (red card)"
    },
    "priors": {
      "dixon_coles_lambda_home": 1.88,
      "dixon_coles_lambda_away": 1.02,
      "dixon_coles_probs": {"H": 0.58, "D": 0.23, "A": 0.19},
      "context_note": "Home side chasing title; away side unbeaten in 4 away matches."
    }
  },
  "questions": {
    "match_outcome": {
      "type": "choice",
      "instructions": "Predict the full-time 90-minute match outcome.",
      "criteria": {
        "home_win": "Home team scores strictly more goals than away team",
        "draw": "Both teams finish level on goals at full time",
        "away_win": "Away team scores strictly more goals than home team"
      },
      "answer": "home_win"
    },
    "home_xg_tier": {
      "type": "score",
      "instructions": "Estimate the home team's Expected Goals (xG) band in this match.",
      "criteria": [
        "Very Low (< 0.75 xG)",
        "Low (0.75 - 1.24 xG)",
        "Medium (1.25 - 1.74 xG)",
        "High (1.75 - 2.49 xG)",
        "Very High (>= 2.50 xG)"
      ],
      "answer": 3
    },
    "away_xg_tier": {
      "type": "score",
      "instructions": "Estimate the away team's Expected Goals (xG) band in this match.",
      "criteria": [
        "Very Low (< 0.75 xG)",
        "Low (0.75 - 1.24 xG)",
        "Medium (1.25 - 1.74 xG)",
        "High (1.75 - 2.49 xG)",
        "Very High (>= 2.50 xG)"
      ],
      "answer": 1
    },
    "over_2_5_goals": {
      "type": "noul",
      "instructions": "Will total combined goals in the match be 3 or more?",
      "answer": true
    }
  }
}
```

**Composing Continuous xG from Kev's `score` Output:**

Because Kev's `score` primitive returns calibrated probabilities p\_0, p\_1, p\_2, p\_3, p\_4 over the 5 ordered xG buckets, you can compute a smooth continuous Expected Goals estimate in your application code using the bucket midpoints m\_k:

* Predicted\_xG \= Σ\_{k=0}^{4} p\_k × m\_k (e.g., midpoints `[0.45, 1.00, 1.50, 2.10, 2.95]`).

## **6.2 Fine-Tuning Workflow & Practical Hyperparameters**

* **Model Choice:** Start with `jaredpalmer/kev-4b@v1.0`. It runs locally on Apple Silicon via MLX or trains in \~15 minutes on a single H100 via Modal (\~\$1/run per [kev-finetune](https://github.com/jaredpalmer/kev/blob/main/skills/kev-finetune/README.md)). Scale to `kev-9b` once your feature pipeline is validated.  
* **Dataset Sizing:** Football has a low signal-to-noise ratio (\~53–58% theoretical accuracy ceiling on 3-way outcomes). While 1,000 records suffice for clean text routing, aim for **5,000–20,000+ historical matches** across top leagues so the adapter learns draw boundaries and xG tier distributions without overfitting. Run `scripts/plan_size.py` to verify statistical power.  
* **Training & Calibration Discipline:**  
  * Train for **1 to 2 epochs** on large match datasets (5k–20k records) to prevent memorizing team names—consider anonymizing or normalizing team names during an ablation test so the model relies on statistical state rather than club reputation.  
  * Always fit Kev's **post-hoc temperature scaling** strictly on the chronological validation split (never the test split).  
  * Inspect `errors.jsonl` after each run to identify systematic biases (e.g., over-predicting home favorites or under-predicting draws between evenly matched low-xG teams).

# **7\. Evaluation Metrics & Benchmarking Protocol**

Raw classification accuracy is misleading in football because predicting "Home Win" on every favorite yields \~50% accuracy while completely failing on draws and probability calibration. Evaluate every fine-tuned checkpoint with four metrics:

* **Rank Probability Score (RPS) — Primary Metric for {H, D, A}:**  
  Introduced to football forecasting by [Constantinou & Fenton (2012)](https://www.researchgate.net/publication/227378917_Solving_the_Problem_of_Inadequate_Scoring_Rules_for_Assessing_Probabilistic_Football_Forecast_Models), RPS respects the ordinal ordering Home Win → Draw → Away Win (penalizing an Away prediction more heavily than a Draw prediction when the Home team wins):  
  * RPS \= (1 / (r \- 1)) × Σ\_{i=1}^{r-1} \[ Σ\_{j=1}^{i} (p\_j \- e\_j) \]² (for r \= 3 outcomes: H, D, A; lower is better).  
  * **Benchmark Targets (Top-5 European Leagues):** Naive uniform \= 0.250; Simple Elo/Poisson ≈ 0.205–0.215; Strong GBDT/Hybrid ≈ 0.195–0.202; Sharp closing bookmaker odds ≈ 0.188–0.194.  
* **Brier Score (Native to Kev):**  
  * BS \= (1 / N) × Σ Σ (p\_{n,c} \- y\_{n,c})² (lower is better; directly tracked by `kev.evaluate`).  
* **Multi-Class Log-Loss (Cross-Entropy):**  
  * LogLoss \= \-(1 / N) × Σ log(p\_{n, true\_class}) — heavily penalizes overconfident wrong predictions; verifies temperature calibration.  
* **xG Prediction Metrics:**  
  * **RMSE / MAE** of expected xG (computed from `score` bucket probabilities) against actual match xG, plus **Expected Calibration Error (ECE)** via reliability diagrams.

# **8\. Recommended Implementation Roadmap**

* **Phase 1 — Tabular Baseline & Feature Store:** Build a point-in-time feature pipeline on your big match dataset computing rolling 5/10/15-match npxG/npxGA, Field Tilt, Pi-ratings, and Dixon-Coles λ\_home/λ\_away. Train a LightGBM \+ Dixon-Coles baseline and record chronological test-set RPS and Brier score.  
* **Phase 2 — Kev JSONL Serialization & Zero-Shot Baseline:** Convert your chronological train/val/test splits into Kev's JSONL format (`state` \+ `match_outcome`, `home_xg_tier`, `away_xg_tier`, `over_2_5_goals`). Benchmark stock `jaredpalmer/kev-4b` zero-shot on the validation split.  
* **Phase 3 — Fine-Tuning & Temperature Calibration:** Fine-tune `kev-4b` on your training seasons, fit temperature `T` on the validation season, and run ablation studies (with vs. without team names, with vs. without Dixon-Coles priors, 1 vs. 2 epochs).  
* **Phase 4 — Hybrid Ensemble & Production Serving:** Combine calibrated Kev probabilities with your LightGBM/Dixon-Coles baseline via a simple weighted average or logistic stacker on the validation set, then deploy the winning checkpoint via `kev.serve` (local MLX/CUDA) or Modal behind the TypeSafe System One client.

