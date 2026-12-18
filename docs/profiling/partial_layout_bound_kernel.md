# Partial-layout bound kernel: `sl_light_prefix_bounds`

Implements `U_prefix(P, r)` of `partial_layout_bnb_implementation.md` section 3 in `src/model/native/stemlight_kernel.c`
(ABI 7) with the wrapper `native.light_prefix_bounds`. The proof is in the comment above the code; this is the summary.

## API

```python
native.light_prefix_bounds(length, width, blocked_cells, cycles, wart_occlusion, root_popping,
                           prefixes,            # int32 [npref, k], engine cell numbers, ascending, no repeats
                           m, r=None,           # r defaults to m - k; 1..8
                           post_growth_cycles=None, nthreads=None) -> float64 [npref] | None
```

Cells are engine cell numbers (position among the active blocks in grid order, as `light_set_bounds`), not `row*width+col`
when blocks are blocked. `None` when the library lacks the symbol (the loader already refuses a library of another ABI).
The y+1 model is on when wart, roots or post-round growth is on, else the static bound `(1/9) sum (1 - Q^L)` is used.

## What is bounded

`A_avail` is `{y : y > max(P)}` (active, so not in P), not "all non-P cells": the completions a sorted prefix has are
exactly those, restricting only tightens the envelopes and the gains, and it is sound for them. It is **not** sound for a
completion with a cell below `max(P)`; the bound is then below some such set's score. The caller must expand only above `max(P)`.

## Formulas as implemented (y+1 on)

One envelope chain over the cycles for P, `lb_one` with everything R could change replaced by something valid for every R:

- `phi^L_all(x) = phi^L_P(x) * prod of the r smallest m_c(y->x)`, `m_c(y->x) = 1 - s_y(x) Qself_c(y)` (`omd` for `y = x`).
  `Q_end^L = Q_start^L phi^L_all`. The per-block subset DP runs on P's dispensers only, with the product of those r smallest
  factors at a dispenser's block inside its Q^L (`qA`, `Lw`), and R folded in one-box fashion.
- `qmin_d = min(Q_start^L(t_d), Q_start^L phi^L_all(t_d) / omd)` for d in P; `phi^U(x) = prod_{d in P} (1 - s_d(x) qmin_d)`
  (R's factors are <= 1 and dropped). `Q_end^U = Q_start^U phi^U`.
- `Qself_0 = 1`, `Qself_{c+1}(y) = sigma^U min(1, cpop + (1 - cpop) Qe, Qe + rise)`, `Qe = Qself_c phi^U_P(y) omd`: the start
  Q^U of a block that is itself in R (it fires and hits itself). Feeds the `m` above and the gains.
- growth `G_c(x) <= min(reachP + sum_{y in R} h_{c,y,x}, Q^U_start (1 - phi^L_P prod m))`, `h = s_y(x) min(Qself_c(y), Q^U_start(x))`
  (`Q^U - Q_end^L >= Q^U(1 - phi)` because `Q^L <= Q^U`). The envelope chain uses reachP + the r largest h of the block and
  `phi^L_all`; it drives the hats, walls, popped roots, `G^L`, `W_mid^U`, conservation and Abel exactly as `lb_one`.
- per block: `base_x` = Abel total with R empty, `s_{y,x}` = Abel total with R = {y} minus `base_x`, `ceil_x` = the envelope
  chain's total. Each block's total is submodular in R (per cycle `min(A, B)` with `A` modular and `B`
  submodular, and `a_y >= b_y(empty)`; the block's own hit is lifted to `max(min(Qself, Q^U), Q^U phi^L_P)` to make that hold;
  the conservation truncation, running min and Abel sum keep it), so a set adds at most the sum of its singles, and never more
  than `ceil_x`. (Concave and nondecreasing alone would not give that.)
- `U = FC (sum_x base_x + best)`, `best` = max over R of the foliage R adds:
  r = 1: `max_y sum_x s_{y,x}` (exact for the relaxation, no linearisation);
  r = 2: the best pair, `a_y + a_y' + sum over shared blocks of (f_x({y, y'}) - base_x - s_{y,x} - s_{y',x})`, pairs skipped
  when `a_y + a_y' <= best` (the pair never exceeds the sum of its singles);
  r >= 3: Lagrangian `sum (1 - lam) cap + (r largest sum_x lam_x s_{y,x})`, `cap = ceil - base`, 12 projected subgradient steps
  from `lam = 0.5` (normalised step 0.5 * 0.75^t), minimum over the evaluated `lam` including 0 and 1.
  (The note's linearisation for r = 2 is replaced by the exact pair search; it is tighter and as cheap on <= 100 cells.)
- y+1 off: `base_x = 1 - Phi_P`, `Phi_P = prod_c phi^L_P,c`; `gain_{y,x} = Phi_P (1 - M_y(x))`, `M_y = prod_c m_c(y->x)`
  (Weierstrass), pairs `1 - Phi_P M_y M_y'` exactly; cap `1 - Q_K^L`; result `/ 9`.
- Result `* (1 + 1e-9) + 1e-13`.

`+inf` (never prune): `r` outside 1..8, fewer than `r` cells above `max(P)`, post-round growth rising between cycles
(`gamma_c < gamma_{c+1}`). Cleared dispensers are not in the model (uncleared sets only), Kirkwood engines are refused (-1).

## Validation (native `score_sets_y1`, every order of every completion)

- Dominance: 0 violations in 3,430 prefixes (boards 4x4, 5x5, 6x6, 7x7, 9x4, 5x4, 3x6, blocked 0/2/4 cells, M 3..7, r 1..3,
  K 1..4, wart/root all four combinations, finite post-round growth) and 0 in 2,456 more (r 1..2, M 3..6, two further seeds).
- Tightness, mean over random prefixes, 5x5..9x4, M 4..6, wart+pop or none: bound / true best 1.08-1.11 (r = 1), 1.10-1.18 (r = 2);
  bound / max over completions of `light_set_bounds` 1.02-1.06 (r = 1), 1.04-1.13 (r = 2). Median over everything 1.13-1.15, worst 1.78.
- Mutations (`_unsound` flags, 1,500 cases each): caught: r-1 envelope 427, Qself halved 17, gains dropped and halved 372,
  qmin := Q_start^L 15, one cell too few picked 645, conservation cap without the envelope 610.
  **Not caught** (0 in 3,600+ cases, K 1..4): the DP without R in its Q^L lower bounds, and `qmin` from `phi^L_P` instead of
  `phi^L_all`. Their effect is below what the oracle sees; they rest on the proof above, not on the oracle.

## Timing (K = 3, wart+pop, 1 thread, microseconds)

| board | k, r | prefix | `light_set_bounds` per set |
|---|---|---:|---:|
| 6x6 | 4,1 / 4,2 / 5,2 / 5,3 | 26 / 52 / 63 / 56 | 15 / 23 / 39 / 57 |
| 7x7 | 4,1 / 4,2 / 5,2 / 5,3 | 61 / 74 / 85 / 72 | 18 / 24 / 34 / 59 |
| 8x8 | 4,1 / 4,2 / 5,2 / 5,3 | 49 / 76 / 85 / 88 | 23 / 23 / 36 / 59 |
| 9x4 | 4,1 / 4,2 / 5,2 / 5,3 | 25 / 51 / 62 / 51 | 14 / 21 / 39 / 47 |

A prefix costs 1.0-3.4 sets, and stands for `C(avail, r)` sets (tens to hundreds).
