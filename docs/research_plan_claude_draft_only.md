# Nether tree farm maths: plan and notation notes

Working notes, not a paper. Nothing here is final: the **symbol names are suggestions and the final say is yours**.
Each row of the notation tables has a "decision" column to fill in.

## 1. The idea

Formalise each branch of nether tree farm maths as its own paper, link them with one master paper, then write the
thesis (`thesis/the_paper.tex`) on top of that shared maths and notation, from the foundations up to the exotic farms
(n-core RNG manipulation, dual-core self-sustaining designs). With the formal layer in place you can predict maximum
rates and prove feasibility of some designs.

Branches:

1. Huge fungus generation
2. Heatmap generation
3. Vines region manipulation
4. Tree farm rates and core speed (the higher level)
5. A master paper that ties them together
6. The thesis, which uses all of the above

## 2. Feasibility, in brief

- Generation and heatmaps are close to deterministic maths over source code you can read: very doable. The foliage
  correlation note (`docs/foliage_correlation/`) is a small pilot of exactly this.
- Vines region manipulation: probably similar, since it is also an enumerable rule set.
- Rates and core speed depend on game timing, update order and often RNG state, so results will be "within this model of
  the game", and the model has to be checked against the real game.
- n-core / dual-core self-sustaining designs are the most theoretical. Treat predicted maximum rates and feasibility
  proofs as a late goal. Some designs may stay as measured results rather than proofs.
- Scope is large for one person alongside a degree. Realistic over years, not months.

## 3. How to go about it

1. Write the shared model and notation document first (rules relied on, game version, symbols, what counts as correct).
   Every paper cites it. This replaces "master paper last" as the starting point.
2. Every formula gets a check against the game, a simulation or exhaustive enumeration (as in the foliage note).
3. Finish one paper end to end before planning the rest. The foliage note is the pilot for template, figure style and how
   code ties to maths.
4. Order by dependency: generation, then heatmaps, then vines, then rates, then exotic designs.
5. Pin the Minecraft version each paper's rules come from, and keep the decompiled references.
6. Get drafts reviewed by the technical community.
7. Keep each paper standalone so partial progress is still publishable and the thesis is a synthesis.

## 4. Risks

- Notation drifts unless it is frozen early.
- The plan can become the project; each paper should stand on what it proves.
- Source changes between game versions.
- Not every exotic design will have a clean proof.

## 5. Where things stand

- Foliage correlation note: done, in `docs/foliage_correlation/` (PDF, LaTeX, figures, a runnable code excerpt).
  Covers crimson only. Warped, clearing pistons and blocked blocks are not covered. The cheap pairs-plus-Kirkwood
  scheme is not implemented in Stemlight and not timed.
- Thesis: 11 sections, mostly narrative (`thesis/the_paper.tex`), no formal layer yet.
- Stemlight's optimiser uses the current closed form as its objective. The note shows that form is off by about
  -0.4% to +2.8% depending on layout, so the optimiser can favour layouts it over-counts. Switching the objective is
  an open idea.

## 6. Notation: what the foliage note uses now

Suggested alternatives are only suggestions. Fill in the last column to decide.

### 6.1 Objects and indices

| Meaning | In the note | Suggested alternatives | Decision |
|---|---|---|---|
| a cell of the platform | `x`, `c` | `x` for any cell, `c` for a cell of interest (keep) | |
| dispenser | `d`, `e` | `d`, `e` (keep) | |
| target block of dispenser `d` | `t_d` | `t_d`, `\tau_d` | |
| number of dispensers | `M` | `M`, `n` | |
| number of cycles | `K` | `K`, `C` | |
| total firings | `N = MK` | `N` (keep) | |
| firing index | `j` | `j` (keep) | |
| dispenser fired at firing `j` | `d(j)` | `d_j` | |
| set of cells | `S` | `S` (keep) | |

### 6.2 Probabilities

| Meaning | In the note | Suggested alternatives | Decision |
|---|---|---|---|
| per-draw chance a draw lands on cell `x` from dispenser `d` | `p_d(x)` | `p_d(x)` (keep) | |
| same for a set of cells | `p_d(S)` | `p_d(S)` (keep) | |
| chance one firing selects cell `c` at least once | `s_c` | `s_c`, `\sigma_c` | |
| chance one firing misses every cell of `S` | `m_d(S)` | `m_d(S)`, `q_d(S)` | |
| event "cell `x` is empty" | `A_x` | `A_x`, `E_x` | |
| chance cell `x` is filled | `f_x = 1 - P(A_x)` | `f_x` (keep) | |
| chance all cells of `S` are empty | `Q(S)` | `Q(S)`, `\phi(S)` | |
| pair arrays in the cheap scheme | `P_e(x) = Q({x, t_e})` | `P_e(x)` (keep) | |
| Kirkwood triple estimate | `\kappa` | `\kappa` (keep) | |
| expected fungi per harvest | `F` | `F`, `\bar{F}` | |
| expected bone meal used | `B` | `B` (keep) | |

### 6.3 Game constants (currently written as bare numbers)

| Meaning | Value | Suggested symbol | Decision |
|---|---|---|---|
| draws per firing | 9 | `D`, `\delta`, `n_{draw}` | |
| offset denominators (per-draw weight `k/81`) | 81 | `W` (so `p = k/W`) | |
| window radius (5 x 5 window) | 2 | `r` | |
| chance a crimson fill is a fungus | 11/99 | `\varphi_{c}`, `\gamma_{crim}` | |
| chance a warped fill is a fungus | 13/100 | `\varphi_{w}`, `\gamma_{warp}` | |

Clash to avoid: a set of dispensers is easiest as `\mathcal{D}`, so keep plain `D` free for something else.

## 7. Open decisions for you

- Final symbols (tables above).
- Whether the shared model and notation document is the first thing to write next, or a paper outline first.
- Order of the papers after generation and heatmaps.
- Whether to implement the exact or pairs-plus-Kirkwood objective in Stemlight before further optimiser work.

## 8. Pointers

- Foliage correlation note: `docs/foliage_correlation/foliage_correlation.pdf`
- Thesis draft: `thesis/the_paper.tex`, `thesis/the_paper.pdf`
