# Block-36 TNT + Core Co-Optimization Experiment Report

**Setup:** `overhead_occluded_layers = 2`, `wart_occlusion = True`, `root_popping = True`, `reset_ticks = 12 gt`, `FOLIAGE_COLLECTION_EFFIC = 0.825`, TNT period `16–40 gt`, 500 SA steps + 30 Stage-2 `MC` polish steps per config, validated with **250 rounds** of Java `26.3`-exact `ServerExplosion` + `ItemEntity` + `HugeFungusFeature` Monte Carlo.

---

## Ranked Leaderboard (`5x5`, `7x4`, `8x4`, `7x3`, `7x2`)

| Rank / Status | Setup | Core (`K`, `pg`) | `MC` Stems/hr | `MC` Stem Eff | `MC` Wart Eff | Items Deleted | `MC` Net BM/rd | Optimal Block-36 TNT Schedule `(dx, dy, dz) @ period + phase` |
|---|---|---|---:|---:|---:|---:|---:|---|
| **#1 SELF-SUS** | **`7x4 M=5` (2 dupers)** | `K=2, pg=3` (`32 gt`) | **`21,762`** | `98.8%` | **`86.8%`** | **`16.7%`** | **`+0.21`** | `(3.5, 5.5, 1.8)@26gt+2`, `(3.5, 14.5, 2.7)@16gt+12` |
| **#2 SELF-SUS** | **`5x5 M=4` (2 dupers)** | `K=2, pg=2` (`28 gt`) | **`19,923`** | `97.8%` | `81.4%` | `19.6%` | **`+0.15`** | `(1.0, 5.5, 1.7)@40gt+16`, `(1.5, 12.5, 2.3)@16gt+4` |
| **#3 SELF-SUS** | **`5x5 M=5` (2 dupers)** | `K=2, pg=5` (`40 gt`) | **`18,353`** | `97.4%` | `83.7%` | `18.8%` | **`+0.65`** | `(3.5, 5.5, 2.2)@30gt+2`, `(3.0, 12.5, 2.3)@22gt+16` |
| **#4 SELF-SUS** | **`5x5 M=6` (3 dupers)** | `K=2, pg=6` (`44 gt`) | **`18,177`** | `99.2%` | `77.8%` | `24.5%` | **`+0.06`** | `(3.5, 5.5, 2.2)@40gt+20`, `(3.0, 13.5, 1.5)@24gt+16`, `(3.5, 5.5, 3.2)@30gt+18` |
| **#5 SELF-SUS** | **`5x5 M=4` (2 dupers)** | `K=2, pg=6` (`44 gt`) | **`15,833`** | `99.1%` | `83.1%` | `19.8%` | **`+0.43`** | `(2.5, 5.5, 2.7)@36gt+16`, `(3.5, 12.5, 2.8)@24gt+20` |
| *BM-NEG* | `5x5 M=5` (3 dupers) | `K=2, pg=3` (`32 gt`) | `20,601` | `95.2%` | `77.6%` | `24.4%` | `-0.24` | `(1.5, 5.5, 3.2)@34+6`, `(2.5, 13.5, 4.0)@28+16`, `(2.5, 6.0, 2.5)@40+14` |
| *BM-NEG* | `7x4 M=6` (3 dupers) | `K=2, pg=5` (`40 gt`) | `19,051` | `99.3%` | `75.8%` | `25.5%` | `-0.29` | `(5.0, 5.0, 2.0)@40+28`, `(5.0, 13.5, 1.5)@24+18`, `(4.0, 5.0, 1.5)@40+32` |
| *BM-NEG* | `8x4 M=6` (3 dupers) | `K=2, pg=6` (`44 gt`) | `16,429` | `95.1%` | `78.5%` | `24.7%` | `-0.17` | `(6.0, 6.0, 1.5)@40+20`, `(4.5, 13.0, 3.5)@28+6`, `(5.0, 4.5, 3.0)@38+12` |
| *BM-NEG* | `7x3 M=6` (3 dupers) | `K=2, pg=4` (`36 gt`) | `18,872` | `98.5%` | `72.0%` | `28.1%` | `-1.14` | `(4.0, 6.0, 1.8)@38+18`, `(4.0, 13.0, 1.5)@28+12`, `(4.0, 5.0, 1.5)@38+8` |
| *BM-NEG* | `7x3 M=5` (2 dupers) | `K=2, pg=6` (`44 gt`) | `13,150` | `97.0%` | `79.1%` | `23.0%` | `-0.69` | `(2.5, 5.5, 1.0)@36+20`, `(3.5, 12.5, 2.5)@28+4` |
| *BM-NEG* | `7x2 M=5` (3 dupers) | `K=2, pg=4` (`36 gt`) | `9,536` | `95.2%` | `51.7%` | `45.2%` | `-2.84` | `(5.5, 9.0, 0.5)@34+24`, `(4.5, 12.0, 2.0)@22+8`, `(6.5, 6.5, -0.5)@38+20` |

---

## Key Takeaways

1. **`7x4 M=5` (2 dupers) hit `21,762 stems/hr` (`+0.21` Net BM) — right at the `22.1k` world record:**
   - `7x4` hits the geometric sweet spot: wide enough (`L=7`) to spread 5 dispensers and catch **`86.8%`** of wart blocks on the `7x4` hopper roof (vs `7x2`/`7x3` where hats overhang empty air and items get deleted falling down), while staying `W=4` so side clearing needs no triple piston extenders.
   - Asymmetric TNT clocks again win: **fast upper duper (`dy=14.5, 16 gt`)** + **moderate lower duper (`dy=5.5, 26 gt`)**, keeping item deletion to **`16.7%`**.
2. **2 dupers beat 3 dupers on `Net BM`:** Adding a 3rd duper increases item deletion (`24%–28%` vs `16.7%–19.8%`), pushing borderline layouts BM-negative.
