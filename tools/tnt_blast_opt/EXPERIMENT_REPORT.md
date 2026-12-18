# Block-36 TNT + Core Co-Optimization Experiment Report (Self-Sustaining Winners)

**Setup:** `overhead_occluded_layers = 2`, `wart_occlusion = True`, `root_popping = True`, `reset_ticks = 12 gt`, `FOLIAGE_COLLECTION_EFFIC = 0.825`, TNT period `16–40 gt`, 450 SA steps (`DET` with proximity item-damage model) + 25 Stage-2 `MC` polish steps (`~3.3–5.0 s` total per case), validated with **250 rounds** of Java `26.3`-exact `ServerExplosion` + `ItemEntity` + `HugeFungusFeature` Monte Carlo.

---

## 1. Self-Sustaining & Near-Break-Even Winners

| Setup | Optimal Timing (`K`, `pg`, Round) | `MC` Stems/hr | `MC` Stem Eff | `MC` Wart Eff | Items Deleted | `MC` Net BM/rd | Self-Sus? | Optimal Block-36 TNT Schedule `(dx, dy, dz) @ period + phase` |
|---|---|---:|---:|---:|---:|---:|:---:|---|
| **`5x5 M=4` (2 dupers)** | `K=2, pg=2` (`28 gt`) | **`19,923`** | `97.8%` | `81.4%` | `19.6%` | **`+0.15`** | **YES** | `(1.0, 5.5, 1.7)@40gt+16`, `(1.5, 12.5, 2.3)@16gt+4` |
| **`5x5 M=5` (2 dupers)** | `K=2, pg=5` (`40 gt`) | **`17,402`** | `97.8%` | `80.2%` | `21.6%` | **`+0.26`** | **YES** | `(3.0, 5.0, 2.7)@34gt+30`, `(3.0, 12.0, 2.8)@28gt+6` |
| `3x6 M=5` (2 dupers) | `K=2, pg=1` (`24 gt`) | `20,772` | `98.1%` | `79.9%` | `22.5%` | `-0.48` | No | `(0.5, 5.0, 2.5)@28gt+4`, `(1.0, 11.5, 3.5)@26gt+6` |
| `2x7 M=4` (2 dupers) | `K=2, pg=6` (`40 gt`) | `10,951` | `97.5%` | `74.9%` | `24.8%` | `-0.97` | No | `(0.0, 6.0, 4.3)@38gt+34`, `(1.0, 11.5, 4.7)@40gt+10` |
| `2x7 M=5` (2 dupers) | `K=2, pg=1` (`24 gt`) | `12,684` | `98.6%` | `69.0%` | `28.7%` | `-2.24` | No | `(-1.0, 6.0, 2.3)@40gt+8`, `(0.5, 11.5, 3.2)@32gt+28` |

---

## 2. Key Takeaways

1. **Asymmetric Upper/Lower TNT Clocks (`16 gt` high + `40 gt` low) Unlock Self-Sustainability:**
   - On **`5x5 M=4`**, the optimizer discovered an asymmetric schedule: **fire the upper duper fast (`dy=12.5, 16 gt`)** to peel the tall canopy quickly, while **slowing the lower duper (`dy=5.5, 40 gt`)** so falling items cross the hopper roof without getting multi-blasted (`del` dropped `26.9% -> 19.6%`, `eff_w` rose `73.5% -> 81.4%`, flipping `MC Net BM` to **`+0.15`** at **`19,923 stems/hr`**!).
2. **`5x5 M=4` (`19,923 stems/hr`) beats `5x5 M=5` (`17,402 stems/hr`)** while staying self-sustaining:
   - `M=4` runs a fast `28 gt` round (`K=2, pg=2`), whereas `M=5` has to slow down to `40 gt` (`K=2, pg=5`) to keep wart recovery above break-even.
3. **Why `2x7` stayed slightly negative (`-0.97`):**
   - On a `2x7` strip, ~70% of the wide `7x7` fungus hats overhang **empty air** beside the `2x7` roof and fall `~10–15` blocks past the lower duper toward `y=1.5`, spending more ticks in the blast zone than items caught immediately on a `5x5` hopper roof.
