
## Spanish (es)

Variant: es_es (Spain). Official terms verified against the game's `es_es.json` lang file
(https://raw.githubusercontent.com/InventivetalentDev/minecraft-assets/1.21/assets/minecraft/lang/es_es.json, Java 1.21).
es_mx differs for several terms (e.g. "Hueso molido", "Nilio", "Hongo luminoso", "Concreto"); es_es chosen.
Style: informal "tu" imperative in instructions ("Haz clic", "Arrastra"); short nouns/infinitives on buttons/menus; Spanish decimal comma not applied to numbers (left as in code).

| English | Spanish (chosen) | Source / note |
|---|---|---|
| dispenser | dispensador | es_es `block.minecraft.dispenser` |
| bone meal / bonemeal | polvo de hueso | es_es `item.minecraft.bone_meal` |
| crimson nylium | necelio carmesí | es_es `block.minecraft.crimson_nylium` |
| warped nylium | necelio distorsionado | es_es `block.minecraft.warped_nylium` |
| nylium (generic) | necelio | derived from the two above |
| Crimson / Warped (adjective) | carmesí / distorsionado | es_es crimson/warped block names; kept as English "Crimson"/"Warped" inside technical solver phrases (e.g. "Warped nativo", "cálculos de Crimson") to match code/model names |
| crimson / warped fungus | hongo carmesí / hongo distorsionado | es_es `block.minecraft.crimson_fungus` / `warped_fungus` |
| shroomlight | brillongo | es_es `block.minecraft.shroomlight` |
| nether wart block | bloque de verrugas del Nether | es_es `block.minecraft.nether_wart_block`; short form "bloques de verrugas" used in UI |
| stem (crimson/warped stem) | tallo | es_es `block.minecraft.crimson_stem` |
| vines (weeping/twisting) | enredaderas | es_es `block.minecraft.weeping_vines` / `twisting_vines` / `vine` |
| nether sprouts | rastrojo del Nether | es_es `block.minecraft.nether_sprouts` |
| concrete (red/blue/cyan/light blue) | hormigón rojo/azul/cian/azul claro | es_es `*_concrete` |
| Nether | Nether | kept English (official) |
| huge fungus | hongo gigante | NOT official (no lang-file entry); generic descriptive wording, flag for review |
| foliage | follaje | non-game term; descriptive |
| trunk / hat | tronco / Hat | "Hat" is nether tree farming jargon: never translate it, in any language |
| blast chamber | cámara de explosión | non-official community wording |
| layout | diseño | |
| schematic | esquema | |
| heatmap | mapa de calor | |
| optimiser / optimise | optimizador / optimizar | es_es spelling with z |
| Simulated Annealing | recocido simulado | standard Spanish term; "Annealing" -> "Recocido" |
| Branch-and-Bound, Kirkwood, Light, Markov, BnB, SA, VRM | kept as-is | method/proper names and abbreviations |
| Stemlight, ncolyer, litemapy | kept as-is | program/author names |
| Playerless Core Tools | Herramientas de núcleo sin jugador / 无玩家核心工具 | a tool name, translated like the other tools (owner decision) |

## Mandarin (zh)

Source for official terms: zh.minecraft.wiki pages (fetched 2026-12-07):
https://zh.minecraft.wiki/w/下界疣块 , https://zh.minecraft.wiki/w/绯红菌岩 , https://zh.minecraft.wiki/w/发射器 ,
https://zh.minecraft.wiki/w/巨型菌 , https://zh.minecraft.wiki/w/绯红菌柄 , https://zh.minecraft.wiki/w/下界苗

| English | zh decision | Verified? |
|---|---|---|
| Stemlight, ncolyer, litemapy, STEMLIGHT | kept English | program/author names |
| Nether | 下界 | yes (wiki pages above) |
| Nether wart block | 下界疣块 (UI shorthand "Wart Block(s)" = 疣块) | yes (下界疣块 page); shorthand is an abbreviation |
| Crimson / Warped | 绯红 / 诡异 | yes (绯红菌岩, 诡异菌岩, 绯红森林) |
| Crimson/Warped fungus | 绯红菌 / 诡异菌 | yes |
| Huge fungus | 巨型菌 (wiki: 巨型下界菌) | yes |
| Nylium | 菌岩 | yes |
| Shroomlight | 菌光体 | yes |
| Stem | 菌柄 | yes (绯红菌柄); "Trunk" also rendered 菌柄 (same blocks) |
| Dispenser | 发射器 | yes |
| Bone meal | 骨粉 | yes |
| Nether sprouts | 下界苗 | yes |
| Hat (fungus hat) | Hat | nether tree farming jargon: never translate (owner decision) |
| Vines | 藤蔓 | NOT verified as a game term (generic word) |
| Foliage | 植被 | community jargon, generic Chinese word |
| Blast chamber | 爆破室 | community jargon, generic |
| Nether tree farm | 下界树场 | 下界 verified; 树场 generic |
| Schematic | 投影文件 | generic (Litematica = 投影) |
| Branch-and-Bound / Simulated Annealing | Branch-and-Bound / 模拟退火 | Branch-and-Bound and "BnB" are never translated (owner decision) |
| Kirkwood, Light, Exact, VRM, X/Y/Z, YAML, Excel | kept English | model names / notation |
| Playerless Core Tools | 无玩家核心工具 | translated descriptive name |

### Mandarin review
Verified against the game's real `assets/minecraft/lang/zh_cn.json` (1.21.4, https://assets.mcasset.cloud/1.21.4/assets/minecraft/lang/zh_cn.json), not just the wiki:
confirmed in-game: 下界 (advancement "Nether"), 下界疣块, 绯红/诡异菌岩, 绯红/诡异菌, 绯红/诡异菌柄, 菌光体, 下界苗, 发射器, 骨粉, 藤蔓 (block "Vines"), 红色/蓝色/青色/淡蓝色混凝土, 绯红森林.
NOT in game lang (no hit for 巨型菌, 菌盖, 植被, 爆破室, 投影文件, 树场): changed back to English: Huge Fungus, Hat, Foliage, Blast Chamber, Schematic (also reverted 无玩家核心工具 to the program-section name "Playerless Core Tools").
Kept as shortened in-game words: 疣块 (= 下界疣块), 菌柄 (= 绯红菌柄; also used for "Trunk"), 菌 (= 绯红菌), 菌岩. 树场 kept as generic "farm" wording around the verified 下界.
Fixed: "Dark blue concrete" now 蓝色混凝土 (the in-game name; 深蓝色 does not exist in game). Spacing: Latin terms are separated from CJK by a space; no space before full-width punctuation.

### Spanish review

* Independently re-verified every official term in the table above against es_es.json (Java 1.21; downloaded from the URL in the Spanish header): all match (polvo de hueso, dispensador, necelio carmesí/distorsionado, hongo carmesí/distorsionado, brillongo, bloque de verrugas del Nether, tallo, enredaderas, rastrojo del Nether, hormigón rojo/azul/cian/azul claro). Note the lang file has "Tallo carmesí" (stem needs the colour) and "Enredaderas lacrimosas/retorcidas" for weeping/twisting vines; plain "tallo"/"enredaderas" are the generic/base forms. "Nether" stays English.
* Changed: "Crimson"/"Warped" are no longer left in English inside prose; they are now "necelio carmesí/distorsionado", "carmesí", "distorsionado" (official names), e.g. "Native Warped" -> "Distorsionado nativo". Reason: consistency with the official terms. Exception: values interpolated at runtime by code ({} Fungi etc.) arrive in English from the call site.
* Changed: "PH"/"BV" abbreviations for BM were ambiguous (PH = pH); the two prose uses now spell out "polvo de hueso". "BV" remains only in the slider label "(BV ÷ {})".
* Unverifiable / non-official (kept as descriptive Spanish, not game terms): hongo gigante, follaje, tronco, copa, cámara de explosión, diseño, esquema.
* "casilla" is used for grid tiles/cells and for the plural-suffix template " ({} Position{})" (English passes "s", and "posición"+"s" would be wrong); "posición" elsewhere.
