# Research Document: Algorithms, Mathematics & Feature Engineering for Football Match Outcome and Expected Goals (xG) Prediction

## 1. Executive Summary

Predicting association football outcomes (Home Win / Draw / Away Win) and Expected Goals (xG) requires well-calibrated probability distributions rather than deterministic class labels. Because football is a low-scoring, high-variance sport where draws are notoriously difficult to classify, the most effective predictive systems combine **classical parametric statistical priors** (Dixon-Coles, Bivariate Poisson, and dynamic $\pi$-ratings) with **non-linear machine learning models** (Gradient-Boosted Decision Trees and sequence models) trained on point-in-time event and match features (xG, xT, VAEP, and territorial control).

---

## 2. Core Mathematical Foundations of Football Prediction

Five mathematical frameworks form the backbone of modern football forecasting and serve both as standalone baselines and as high-signal feature generators for machine learning ensembles.

### 2.1 Independent Poisson & Dixon-Coles (1997) Model

Building on Maher (1982), [Dixon & Coles (1997)](https://www.ajbuckeconbikesail.net/wkpapers/Airports/MVPoisson/soccer_betting.pdf) model home goals $X$ and away goals $Y$ using team-specific attack ($\alpha$) and defense ($\beta$) parameters plus a home advantage factor ($\gamma$):

$$\lambda = \alpha_i \beta_j \gamma, \qquad \mu = \alpha_j \beta_i$$

Because an independent Poisson model underestimates $0\text{--}0$ and $1\text{--}1$ draws and overestimates $1\text{--}0$ and $0\text{--}1$ results, Dixon & Coles introduce a low-score dependence correction $\tau_{\lambda,\mu}(x, y)$ parameterized by $\rho$:

$$P(X = x, Y = y) = \tau_{\lambda,\mu}(x, y) \cdot \frac{\lambda^x e^{-\lambda}}{x!} \cdot \frac{\mu^y e^{-\mu}}{y!}$$

where:

$$\tau_{\lambda,\mu}(x, y) = \begin{cases} 1 - \lambda \mu \rho & \text{if } (x, y) = (0, 0) \\ 1 + \lambda \rho & \text{if } (x, y) = (0, 1) \\ 1 + \mu \rho & \text{if } (x, y) = (1, 0) \\ 1 - \rho & \text{if } (x, y) = (1, 1) \\ 1 & \text{otherwise} \end{cases}$$

**Exponential Time-Decay Weighting:** Recent matches carry stronger signal about current team form. Dixon & Coles weight each historical match $k$ played at time $t_k$ relative to prediction time $t$ using:

$$\phi(t - t_k) = \exp\big(-\xi (t - t_k)\big)$$

maximizing the time-weighted pseudo-log-likelihood. Extensions such as [Karlis et al. (2023)](https://arxiv.org/pdf/2307.02139) generalize this via Sarmanov families and Negative Binomial marginals to handle overdispersion.

### 2.2 Bivariate Poisson & Skellam Distribution (Karlis & Ntzoufras, 2003)

[Karlis & Ntzoufras (2003)](http://www2.stat-athens.aueb.gr/~jbn/papers2/08_Karlis_Ntzoufras_2003_RSSD.pdf) explicitly model covariance between opposing teams' goals via a shared Poisson component $X_3$ representing match tempo, weather, or tactical openness:

$$X = X_1 + X_3, \qquad Y = X_2 + X_3, \qquad X_k \sim \text{Poisson}(\lambda_k)$$

* **Marginals and Covariance:** $\mathbb{E}[X] = \lambda_1 + \lambda_3$, $\mathbb{E}[Y] = \lambda_2 + \lambda_3$, and $\text{Cov}(X, Y) = \lambda_3$.
* **Joint PMF:**

$$P(X = x, Y = y) = e^{-(\lambda_1 + \lambda_2 + \lambda_3)} \frac{\lambda_1^x}{x!} \frac{\lambda_2^y}{y!} \sum_{k=0}^{\min(x,y)} \binom{x}{k} \binom{y}{k} k! \left(\frac{\lambda_3}{\lambda_1 \lambda_2}\right)^k$$

The goal difference $Z = X - Y$ cancels out $\lambda_3$ and follows a **Skellam distribution**, allowing direct computation of $P(\text{Home Win}) = P(Z > 0)$, $P(\text{Draw}) = P(Z = 0)$, and $P(\text{Away Win}) = P(Z < 0)$. Dynamic state-space extensions ([Koopman & Lit, 2012](https://papers.tinbergen.nl/12099.pdf)) let attack and defense parameters evolve stochastically via autoregressive processes across matchweeks.

### 2.3 Dynamic $\pi$-Ratings (Constantinou & Fenton, 2013)

[Constantinou & Fenton (2013)](https://www.researchgate.net/publication/236944354_Determining_the_level_of_ability_of_football_teams_by_dynamic_ratings_based_on_the_relative_discrepancies_in_scores_between_adversaries) introduced **$\pi$-ratings**, which outperform standard Elo in football because they maintain separate Home ($R_H$) and Away ($R_A$) ratings per team and apply diminishing returns to blowout margins:

* **Expected Goal Difference:**
  $$\hat{g} = \text{sgn}(R_H)\left(b^{|R_H|/c} - 1\right) - \text{sgn}(R_A)\left(b^{|R_A|/c} - 1\right)$$
  typically with $b = 10$ and $c = 3$.
* **Prediction Error Compression:**
  $$e = |g_{\text{actual}} - \hat{g}|, \qquad \psi(e) = c \log_{10}(1 + e)$$
  Logarithmic compression ensures a $6\text{--}0$ win does not overly distort ratings compared to a $3\text{--}0$ win.
* **Dual Update Rule:**
  $$R_H^{\text{new}} = R_H + \psi(e) \cdot \lambda_{\text{learn}}$$
  $$R_A^{\text{new}} = R_A + \left(R_H^{\text{new}} - R_H\right) \cdot \gamma_{\text{catchup}}$$
* **Overall Team Rating:** $R = \frac{R_H + R_A}{2}$.

### 2.4 Expected Goals (xG) Mathematical Formulation

[Expected Goals (xG)](https://en.wikipedia.org/wiki/Expected_goals) models each shot $i$ as a Bernoulli trial $X_i \in \{0, 1\}$ with scoring probability $p_i = P(X_i = 1 \mid \mathbf{x}_i)$:

* **Pitch Geometry** (on a $120 \times 80$ pitch with goal center at $(120, 40)$ and goalposts at $y = 36$ and $y = 44$, width $w = 8$):
  * Euclidean distance to goal center:
    $$d = \sqrt{(120 - x)^2 + (40 - y)^2}$$
  * Viewing angle $\theta$ between the two goalposts:
    $$\theta = \arctan\left(\frac{w(120 - x)}{(120 - x)^2 + (40 - y)^2 - (w/2)^2}\right)$$
* **Estimation Models:**
  * Logistic baseline ([Patrones Lab](https://patroneslab.com/en/projects/machine-learning-model-expected-goals-xg.html)):
    $$\text{xG}_i = \frac{1}{1 + \exp\left(-(\beta_0 + \sum_j \beta_j x_{ij})\right)}$$
  * Non-linear models ([XGBoost xG](https://medium.com/@philiprj2/building-a-football-xg-model-with-xgboost-5939161bb655)) capture interactions between distance, angle, body part, defensive pressure, goalkeeper position, and 1v1 state.
* **Match-Level Aggregation:**
  * Total Expected Goals: $\text{xG}_{\text{match}} = \sum_i p_i$
  * Variance (under approximate shot independence): $\text{Var}(G) = \sum_i p_i (1 - p_i)$
  * Probability of scoring at least one goal: $P(G \ge 1) = 1 - \prod_i (1 - p_i)$
  * **Key Predictive Insight:** Rolling team $\text{xG}$ and $\text{xGA}$ (Expected Goals Against) have substantially lower variance and higher future-goal predictive power than raw historical goals scored or conceded.

### 2.5 Action Valuation: Expected Threat (xT) & VAEP

Shots represent less than $2\%$ of on-ball match events. Two frameworks value all possession actions (passes, carries, dribbles) leading up to shots ([Decroos & Davis comparison](https://tomdecroos.github.io/reports/xt_vs_vaep.pdf)):

* **Expected Threat (xT — Karun Singh, 2019):** Models possession as a Markov chain over a pitch grid. Each zone $z$ has value:
  $$\text{xT}(z) = s_z \cdot \text{xG}(z) + m_z \sum_{z'} T(z \to z') \cdot \text{xT}(z')$$
  where $s_z$ is shoot probability, $m_z$ is move probability, and $T$ is the transition matrix. Action value is $V_{\text{xT}}(a) = \text{xT}(z_{\text{end}}) - \text{xT}(z_{\text{start}})$.
* **VAEP (Decroos et al., KDD 2019 — [IJCAI Extended Abstract](https://ijcai.org/proceedings/2020/648)):** Uses gradient-boosted trees on the last 3 actions plus game context (scoreline, time remaining) to estimate short-term scoring probability $P_{\text{score}}(S_i)$ and conceding probability $P_{\text{concede}}(S_i)$:
  $$V_{\text{VAEP}}(a_i) = \big[P_{\text{score}}(S_i) - P_{\text{score}}(S_{i-1})\big] - \big[P_{\text{concede}}(S_i) - P_{\text{concede}}(S_{i-1})\big]$$

Aggregated team $\text{xT}$ and $\text{VAEP}$ per 90 minutes serve as elite leading indicators of underlying dominance.

---

## 3. Key Research Papers & Machine Learning Algorithms

### 3.1 Seminal Literature Reference Table

| Paper / Study | Core Contribution | Primary Algorithm / Method | Key Takeaway for Prediction |
| :--- | :--- | :--- | :--- |
| [Dixon & Coles (1997)](https://www.ajbuckeconbikesail.net/wkpapers/Airports/MVPoisson/soccer_betting.pdf) | Time-decayed Poisson with low-score correlation $\tau$ | Maximum Likelihood Estimation (MLE) | Always include low-score draw adjustment & exponential recency decay |
| [Karlis & Ntzoufras (2003)](http://www2.stat-athens.aueb.gr/~jbn/papers2/08_Karlis_Ntzoufras_2003_RSSD.pdf) | Bivariate Poisson & Skellam goal-difference model | EM Algorithm / Bivariate Poisson | Captures match-level covariance (tempo/openness) between both teams |
| [Constantinou & Fenton (2012)](https://www.researchgate.net/publication/227378917_Solving_the_Problem_of_Inadequate_Scoring_Rules_for_Assessing_Probabilistic_Football_Forecast_Models) | Proved accuracy & Brier alone miss ordinal distance in $\{H, D, A\}$ | Rank Probability Score (RPS) | Use RPS alongside Brier Score to evaluate match outcome calibration |
| [Constantinou & Fenton (2013)](https://www.researchgate.net/publication/236944354_Determining_the_level_of_ability_of_football_teams_by_dynamic_ratings_based_on_the_relative_discrepancies_in_scores_between_adversaries) | Dynamic home/away $\pi$-ratings outperforming Elo | Online exponential error-diminishing updates | Separate home/away strength features beat single composite ratings |
| [Decroos et al. (KDD 2019 / IJCAI 2020)](https://ijcai.org/proceedings/2020/648) | Valuing all on-the-ball actions via VAEP | CatBoost / XGBoost on action sequences | Non-shot build-up metrics stabilize predictions when shot counts are noisy |
| [Ulster Event-Data Study (2024)](https://pure.ulster.ac.uk/ws/portalfiles/portal/213544031/2024156785.pdf) | Predicting match outcomes from StatsBomb event data | Random Forest ($62.5\%$ acc), SVM, Logistic Reg | Field tilt, carries xT, and attacking-third pass share strongly correlate with wins |
| [Stanford CS230 (2020)](https://cs230.stanford.edu/projects_spring_2020/reports/38854780.pdf) | Deep learning & sequence models on 10 EPL seasons | Logistic Reg, RF, MLP, LSTM | Sequential form (LSTM) outperformed static classifiers; draws remain hardest |
| [Soccer Prediction Challenge (2023/2024)](https://www.researchgate.net/publication/384294497_A_data-_and_knowledge-driven_framework_for_developing_machine_learning_models_to_predict_soccer_match_outcomes) | Open benchmark across 736 future matches | GBDTs (XGBoost/LightGBM/CatBoost) + Domain Priors | Domain-engineered ratings + GBDTs consistently beat deep nets on pure tabular data |

### 3.2 Algorithm Selection & Hybrid Ensemble Strategy

Empirical benchmarks establish a clear performance hierarchy on structured football data:

1. **Parametric Statistical Priors (Dixon-Coles, Bivariate Poisson, $\pi$-Ratings, Elo):** Best for low-variance strength estimation across small sample sizes and early-season matches.
2. **Tabular Gradient-Boosted Trees (XGBoost / LightGBM / CatBoost):** Best for non-linear feature interactions, match-outcome classification, and shot-level xG estimation.
3. **Sequence Models (LSTM / Temporal Convolutions):** Useful for capturing multi-match momentum trajectories when large multi-season datasets are available.
4. **Recommended Hybrid Architecture:** Compute Dixon-Coles $\lambda_{\text{home}} / \lambda_{\text{away}}$, $\pi$-ratings, and rolling xG/xT features from historical match data, feed them as engineered features into a GBDT (LightGBM/XGBoost/CatBoost), and combine the parametric and GBDT probabilities via a stacked logistic meta-calibrator (or post-hoc temperature/isotonic calibration) fitted strictly on a chronological validation split.

---

## 4. High-Signal Parameters & Feature Engineering from Big Match Data

Compute **strictly pre-match (point-in-time)** rolling features across multiple horizons: Last 5 matches (short-term form), Last 10–15 matches (medium-term stability), and Season-to-date (baseline strength), alongside Home-only and Away-only splits.

### 4.1 Master Feature Taxonomy

| Feature Category | High-Signal Parameters to Engineer | Why It Matters |
| :--- | :--- | :--- |
| **1. Team Strength Priors** | Home & Away $\pi$-ratings, Elo rating & Elo delta, Dixon-Coles implied $\lambda_{\text{home}}$ / $\lambda_{\text{away}}$ & implied $P(H/D/A)$, League table position & points-per-game (PPG) | Anchors the model to opponent-adjusted quality rather than raw win streaks |
| **2. Rolling Expected Goals (xG)** | Rolling 5/10/15-match Non-Penalty xG ($\text{npxG}$), $\text{npxGA}$ (against), $\text{npxGD}$ (difference), Post-Shot xG ($\text{PSxG}$) minus Goals Conceded (goalkeeper form), Goals minus xG (finishing over/under-performance) | $\text{npxG}$ predicts future goals far better than raw goals; finishing regression identifies "lucky" teams due to regress |
| **3. Shot Quality & Creation** | Shots per 90, Shots on Target %, Average xG per shot (shot quality vs. volume), Big Chances created/conceded, Box touches per 90, Set-piece xG share | Separates high-volume low-quality shooters from teams creating high-probability box chances |
| **4. Territorial & Possession Control** | **Field Tilt** $= \frac{\text{Att-3rd Passes}_A}{\text{Att-3rd Passes}_A + \text{Att-3rd Passes}_B}$, Progressive passes/carries per 90, PPDA (Passes Allowed Per Defensive Action — pressing intensity), Rolling xT and VAEP per 90 | Captures territorial dominance and pressing styles ([Ulster Study](https://pure.ulster.ac.uk/ws/portalfiles/portal/213544031/2024156785.pdf) found $0.96$ correlation between possession and carries xT) |
| **5. Schedule, Fatigue & Context** | Days of rest since last match (home vs. away), Matches played in last 14 days (fixture congestion), Travel distance, Competition type (League vs. Cup / European knockout), Home/Away venue split | Fatigue and midweek European fixtures significantly suppress away xG and increase upset/draw variance |
| **6. Squad & Tactical Signals** | Missing key starters (aggregated minutes/xG share of injured or suspended players), Goalkeeper change, Recent manager change, Head-to-Head (H2H) last 5 meetings, Match stakes (title race, relegation battle, dead rubber) | Captures sudden structural shifts that rolling historical averages lag behind |
| **7. Market Priors (Optional)** | Pre-match closing/opening implied probabilities (de-vigged Pinnacle/Bet365 odds) | Extremely strong baseline; include **only** if your inference pipeline will have live odds at prediction time, otherwise omit to prevent target-proxy reliance |

### 4.2 Critical Anti-Leakage Rules

* **Strict Point-in-Time Computation:** Every rolling stat, $\pi$-rating, and Dixon-Coles parameter for match $t$ must be calculated using only matches with timestamp $< t$.
* **No In-Match Stats in Pre-Match Features:** Never include full-time shots, possession, red cards, or lineups unavailable before kickoff if predicting pre-match.
* **Chronological Splitting (Never Random/Stratified):** Football data is temporal. Split strictly by season/date (e.g., Seasons 1–7 Train, Season 8 Validation & Calibration, Seasons 9–10 Held-Out Test) to prevent future-season leakage.

---

## 5. Evaluation Metrics & Benchmarking Protocol

Raw classification accuracy is misleading in football because predicting "Home Win" on every favorite yields $\approx 50\%$ accuracy while failing on draws and probability calibration. Evaluate every model with four metrics:

1. **Rank Probability Score (RPS) — Primary Metric for $\{H, D, A\}$:**
   Introduced to football forecasting by [Constantinou & Fenton (2012)](https://www.researchgate.net/publication/227378917_Solving_the_Problem_of_Inadequate_Scoring_Rules_for_Assessing_Probabilistic_Football_Forecast_Models), RPS respects the ordinal ordering $\text{Home Win} \to \text{Draw} \to \text{Away Win}$ (penalizing an Away prediction more heavily than a Draw prediction when the Home team wins):
   $$\text{RPS} = \frac{1}{r - 1} \sum_{i=1}^{r-1} \left( \sum_{j=1}^{i} (p_j - e_j) \right)^2$$
   for $r = 3$ outcomes (lower is better).
   * **Benchmark Targets (Top-5 European Leagues):** Naive uniform $= 0.250$; Simple Elo/Poisson $\approx 0.205\text{--}0.215$; Strong GBDT/Hybrid $\approx 0.195\text{--}0.202$; Sharp closing bookmaker odds $\approx 0.188\text{--}0.194$.

2. **Brier Score:**
   $$\text{BS} = \frac{1}{N} \sum_{n=1}^{N} \sum_{c=1}^{3} (p_{n,c} - y_{n,c})^2$$
   (lower is better).

3. **Multi-Class Log-Loss (Cross-Entropy):**
   $$\text{LogLoss} = -\frac{1}{N} \sum_{n=1}^{N} \log(p_{n, y_n})$$
   Heavily penalizes overconfident wrong predictions and verifies probability calibration.

4. **Expected Goals (xG) Metrics:**
   * **RMSE / MAE** of predicted match xG against actual match xG.
   * **Expected Calibration Error (ECE)** via reliability diagrams.

---

## 6. Recommended Implementation Roadmap

* **Phase 1 — Point-in-Time Feature Store:** Build a chronological pipeline on your historical match dataset computing rolling 5/10/15-match $\text{npxG}/\text{npxGA}$, Field Tilt, PPDA, rest days, $\pi$-ratings, and time-decayed Dixon-Coles $\lambda_{\text{home}} / \lambda_{\text{away}}$.
* **Phase 2 — Parametric Statistical Baseline:** Evaluate standalone Dixon-Coles and Bivariate Poisson models on your chronological validation and test splits to establish baseline RPS, Brier Score, Log-Loss, and xG RMSE.
* **Phase 3 — Gradient-Boosted Tree Models:** Train LightGBM, XGBoost, and CatBoost models using the full engineered feature taxonomy (separate models for 3-way match outcome classification and home/away xG regression).
* **Phase 4 — Calibration & Hybrid Ensembling:** Apply post-hoc probability calibration (temperature scaling or isotonic regression) on the validation split and combine your parametric priors with GBDT predictions via a stacked meta-model.