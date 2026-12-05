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

## 8. Dispenser placement optimiser: scope, ideas and plan

Notes from the GPU evaluator work and a design review of the optimiser. Nothing here is implemented in the
optimiser yet, and nothing changes the maths of the notes above.

### 8.1 Scope to design and test around

- Real platforms are rarely wider than 5 blocks. When one side is longer, the other shrinks to 2 to 4 because trees
  have to be extracted from the platform. Dispensers used are roughly 2 x the longest side.
- So: **design and tune for platforms up to 7x7 and at most 15 dispensers.** Larger platforms must still work, but
  don't tune on or train for them. An algorithm that does well at 7x7 should do fine above it.
- Catalogue target: optimal layouts for **crimson and warped on a standard 5x5 platform**, later 5x{2,3,4} and
  6x{2,3,4}, so there is a reference to compare any search against.

### 8.2 Exhaustive search for the catalogue (GPU)

- Positions only, no ordering: a 5x5 platform has C(25, M) position sets (largest is C(25,12) = 5.2 million), and
  2^25 = 33.5 million over every M from 0 to 25. The 8-fold symmetry of a square cuts that by about 8. At the
  benchmarked ~1 million layouts a second this is seconds per M, not hours.
- Order is the expensive part: M! orderings per position set (10! = 3.6 million). Searching every order of every
  position set is not feasible. Plan: score all positions in one fixed order, keep the top few thousand, then try
  every order (or all orders within connected groups) on those.
- Cleared versus uncleared per dispenser doubles the count per dispenser, so handle it the same way: search
  positions first, then refine clearing and order on the best.
- Warped is not covered by the current batch evaluators. It needs its own batched version of the warped update
  (sprouts, twisting vines) first, and the target-only shortcut below does not apply to it.
- To decide: what "optimal" means in the catalogue (maximum fungi for each M, or best fungi per bone meal or per wart
  block, or both).

### 8.3 Ideas worth keeping (not to adopt all at once)

1. **Target-only evaluation.** Inside a window the selection chance is zero only off the platform and on blocked
   blocks, so dispensers interact only through their target cells. For crimson it should be enough to track the M
   target values (about M x cycles numbers) instead of the whole grid, with every cell's final value as a product
   over firings. Checked in a scratch test against the grid version to about 1e-14 on 200 random layouts, including
   clearing and edge clipping. Use it only after it is re-verified here, as its own small change. It would also
   shrink the GPU kernel's per-thread memory, which is what limits it now.
2. **Single-dispenser moves in annealing.** `generate_neighbour` moves every dispenser each step. In a quick test,
   moving one dispenser per step beat it even with a fifth of the iterations.
3. **Delta evaluation.** A move only changes dispensers whose targets are within 2 blocks of each other (transitively).
   Measured footprint on typical layouts was about 1 to 3 dispensers re-simulated per move, except on very dense
   small platforms (an 8x8 platform with 16 dispensers: effectively all).
4. **Ordering.** On sparse layouts changing the order made no difference. On dense layouts it changed the result by
   about 0.1 to 1.9%, comparable to the closed form's own bias, so confirm order choices with the exact model.
5. **Not worth it for now:** neural networks for placement, genetic algorithms, exact DP or ILP beyond tiny cases.

### 8.4 What the GPU is and isn't good for

- Annealing is sequential per chain, so one chain gains nothing from the batched evaluator.
- Good uses: scoring every single relocation of a layout in one batch (for polishing), many independent chains or
  parallel tempering on dense 30x30-style cases (not the focus above), and the exhaustive search in 8.2.
- Measured on an RTX 2070 (16x16, 12 dispensers, 5 cycles): original loop about 2,000 layouts/s; torch batched
  about 880,000/s (32-bit, batch 100,000); fused CUDA kernel about 1.1 million/s (32-bit), flat over batch size and
  limited by per-thread memory, not arithmetic. 32-bit versus 64-bit differs by about 1e-6 relative.

### 8.5 To check before relying on it

- **Bone-meal requirement:** `meets_bm_requirement` compares the layout's total bone meal per harvest with a
  threshold that looks per-fungus. Confirm the intended units. A design review said it can make every layout
  infeasible from roughly 19 dispensers up.
- The optimiser's objective is the closed form, which is biased by about -0.4% to +2.8% by layout. Rescore the best
  few layouts with the exact or pairs-plus-Kirkwood objective before treating one as final.

### 8.6 Suggested order of work

1. Exhaustive crimson 5x5 catalogue, positions first, with the existing batch evaluator (no optimiser changes).
2. Use that catalogue as ground truth for annealing: success rate, median and best versus the known optimum.
3. Single-dispenser moves and the bone-meal penalty, then compare against the catalogue.
4. Target-only evaluator, then delta evaluation.
5. Warped batch evaluator and catalogue; then 5x{2,3,4} and 6x{2,3,4}.

## 9. Pointers

- Foliage correlation note: `docs/foliage_correlation/foliage_correlation.pdf`
- Thesis draft: `thesis/the_paper.tex`, `thesis/the_paper.pdf`
