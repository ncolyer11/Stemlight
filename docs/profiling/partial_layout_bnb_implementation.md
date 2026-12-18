# Partial-Layout Branch-and-Bound: Implementation Note for Stemlight (`v1.1.0+`)

**Companion Theory Note:** `/home/nc/dev/nether-silviculture/notes/partial_layout_bnb/partial_layout_bnb.pdf`

---

## 1. When to Enable It (and When NOT To)

Measured `sl_light_set_bounds` (`K=3`, `wart=True, pop=True`, 6 threads) across typical boards:

| Board, $M$ | Canonical $M$-sets | Flat `sl_light_set_bounds` | Prefix BnB Benefit? |
|---|---:|---:|---|
| `2x7, M=3..5` | `94`–`508` | `0.9–3.1 ms` | **No** (already `< 4 ms`; `2x7` is too crowded to prune prefixes) |
| `5x5, M=3..5` | `319`–`6,814` | `4.8–36.7 ms` | **No** (already `< 40 ms`; only `12.5%` of $r=1$ prefixes prune) |
| `6x6, M=4..5` | `7,509`–`47,358` | `49–457 ms` | **Marginal** (already `< 0.5 s` flat) |
| `7x7, M=4` | `26,865` | `111.9 ms` | **No** (already `0.11 s` flat) |
| **`7x7, M=5`** | **`239,511`** | **`1.06 s`** | **Yes (~2x–3x fewer bound calls)** |
| **`8x8, M=5`** | **`954,226`** | **`~4–8 s`** | **Yes (~5x–6x speedup)** |
| **`6x6, M>=6` / `8x8, M>=6` / `9x4, M>=6`** | **`230k–7.57M+`** | **`seconds–minutes`** | **Yes (big speedup + avoids `242 MB` array RAM)** |

**Rule of thumb:** Only trigger partial-layout prefix pruning when `total_canonical_sets >= 100_000` (e.g. `7x7+ M >= 5`, `6x6 M >= 6`, `9x4 M >= 6`, or whenever `_in_order` hits `MOST_ORDERED`). Below that, flat `_canonical_array` + `sl_light_set_bounds` is already `< 0.5 s`.

---

## 2. Architecture: Batched Frontier Expansion (Not Python DFS)

Do **not** do a Python recursive DFS calling C one prefix at a time (Python call overhead will eat the gain). Instead:

1. **Generate canonical prefixes at depth $k = M - r$ ($r = 1$ first; $r = 2$ for $M \ge 6$):**
   Use **Orderly Prefix Symmetry** (proven 0-miss in `partial_layout_bnb.pdf` Theorem 1):
   - A sorted prefix $P = (d_1 < \dots < d_k)$ is kept **if and only if**:
     1. $P$ is lex-minimal in its $D_4/D_2/\Gblk$ orbit (`tau(P) >=_lex P` for all $\tau$), AND
     2. `avail(d_1, d_k) := count(d in (d_k, N) : lowest[d] >= d_1) >= M - k` (eliminates 100% of depth-1 dead ends).
   - You can generate canonical $k$-prefixes directly with `_canonical_array(smap, k)` (or chunked in C).

2. **Evaluate `sl_light_prefix_bounds` in C (`128`-set chunks):**
   Run the new C kernel `sl_light_prefix_bounds(P, O, k, r, npref, prefixes, out, nthreads)` on batches of prefixes $P$. Any prefix with `out[i] < to_beat() - 1e-12` is **dropped immediately** without ever generating its $\binom{N-k}{r}$ child $M$-sets.

3. **Expand surviving prefixes into $M$-sets:**
   For each surviving prefix $P$, append valid $R \subset (d_k, N)$ ($|R|=r$) passing full canonical symmetry (`_canonical_array` / lex-min check), and feed those $M$-sets into the existing `sl_light_set_bounds` + `sl_score_sets` pipeline.

---

## 3. Exact Math to Implement in `stemlight_kernel.c` (`U_prefix(P, r)`)

Given prefix $P$ ($|P|=k$), $\mathcal{A}_{\mathrm{avail}} = \{0,\dots,N-1\}\setminus P$, and $\mathrm{omd} = 1 - s_0$:

1. **Worst-$r$ Envelope:**
   Run the same cycle loop as `sl_light_set_bounds` on $P$, except:
   - At each cycle $c$ and cell $x$, compute $m_c^L(y \to x) = \mathrm{omd}$ if $y = x$, else $1 - s_y(x)\,Q_{\mathrm{start}, c}^{U, \mathrm{all}}(y)$ for all $y \in \mathcal{A}_{\mathrm{avail}}$.
   - Multiply $\phi_{c, P}^L(x)$ by the $r$ smallest values of $m_c^L(y \to x)$ over $y \in \mathcal{A}_{\mathrm{avail}}$ to get $\phi_{c, \mathrm{all}}^L(x)$.
   - In Cycle-1 DP (`lb_dp`), set $q_{\min, P}[d] = \min\bigl(Q_{\mathrm{start}, c}^L(t_d),\; Q_{\mathrm{start}, c}^L(t_d)\,\phi_{c, \mathrm{all}}^L(t_d) / \mathrm{omd}\bigr)$.
   - Store $(Q_{\mathrm{start}, c}^{U, \mathrm{all}}, Q_{\mathrm{start}, c}^L, \phi_{c, P}^L, \phi_{c, P}^U, \sigma_c^U, \mathrm{rise}_c^U, G_{\le K-1}^{U, \mathrm{all}}, W_{\mathrm{wall}, <K-1}^{L, \mathrm{all}})$.

2. **Self-Decayed Multipliers ($y \in R$):**
   For each $y \in \mathcal{A}_{\mathrm{avail}}$, track $Q_{\mathrm{start}, 0}^{\mathrm{self}}(y) = 1$ and:
   $$Q_{\mathrm{start}, c+1}^{\mathrm{self}}(y) = \sigma_c^U(y)\,\min\!\Bigl(1,\; Q_{\mathrm{start}, c}^{\mathrm{self}}(y)\,\phi_{c, P}^U(y)\,\mathrm{omd} + \mathrm{rise}_c^U(y)\Bigr).$$
   Use $Q_{\mathrm{start}, c}^{\mathrm{self}}(y)$ in place of $Q_{\mathrm{start}, c}^{U, \mathrm{all}}(y)$ inside $m_c^{L, \mathrm{self}}(y \to x)$ for $y \in \mathcal{A}_{\mathrm{avail}}$.

3. **Telescoping Product & Per-Cell Gain/Cap:**
   Using $1 - \Phi_P \prod_{d \in R} M_d \le (1 - \Phi_P) + \Phi_P \sum_{d \in R}(1 - M_d)$ and linearised $\delta\mathrm{rise}_c(d, x)$ (bounded by the $5\times 5$ window of $d$):
   - Compute $\mathrm{base}_x$, $\mathrm{cap}_x$, and $\mathrm{gain}_{d, x}$ (nonzero only for $x$ within the $5\times 5$ / hat reach of $d$).
   - **For $r = 1$ (no subgradient loop needed):**
     $$U_{\mathrm{prefix}}(P, 1) = \frac{1}{9}\Bigl(\sum_x \mathrm{base}_x + \max_{d \in \mathcal{A}_{\mathrm{avail}}} \sum_x \min(\mathrm{gain}_{d, x}, \mathrm{cap}_x)\Bigr).$$
   - **For $r \ge 2$:** Run 8–12 projected subgradient steps on $\lambda \in [0, 1]^N$:
     $$U_{\mathrm{prefix}}(P, r) = \frac{1}{9}\Bigl(\sum_x \mathrm{base}_x + \sum_x (1 - \lambda_x)\mathrm{cap}_x + \max_{|R|=r} \sum_{d \in R} \sum_x \lambda_x \mathrm{gain}_{d, x}\Bigr).$$

---

## 4. Verification Checklist
1. **Orderly prefix completeness:** Verify `expand_canonical_prefixes(L, W, M)` produces the exact same canonical $M$-set count as `_canonical_array` on `5x5 M=5..6`, `6x6 M=4..5`, `7x7 M=4`, and with blocked cells.
2. **Dominance soundness:** Verify `0` violations where `U_prefix(P, r) < max_{R} score_sets_y1(P union R)` across 500+ random prefixes (`r=1, 2`, `K=1..4`, `wart/pop` combos, `post_growth`, `blocked`).
3. **End-to-end equivalence:** Verify `optimise_bnb` with prefix pruning matches `optimise_bnb` without it (and Brute Force) on `7x7 M=4`, `6x6 M=5`, `8x8 M=4` (exact value and all alternate layouts).
