## Foliage and Blast Chamber: English in every language (owner decision 2026-12-16)

* "Foliage" (the generated group of roots, vines, sprouts and fungi) and "Blast Chamber" stay English in de, es, sv and zh, in plain strings and templates, in sentences as well as labels.
* Never use: de Bewuchs / Laub / Sprengkammer; es follaje / cámara de explosión; sv växtlighet / bladverk / sprängkammare; zh 植被 / 爆破室.
* Compounds: de "Foliage-Modell", "Blast-Chamber-Effizienz"; es "modelo de Foliage", "la Blast Chamber" (sentence-initial or in labels "Foliage ..."; lowercase "foliage" only where the English key uses it mid-sentence); sv "Foliage-modellen", "Blast Chamber- och insamlingsförluster"; zh "Foliage 模型" (space between the English word and the Chinese).
* This supersedes any older row or note below that lists a translated word.

## Owner decisions (all languages)

* Foliage model and optimiser names are never translated: Light, Kirkwood, Exact Tracking, Branch-and-Bound, BnB, Simulated Annealing, Annealing, Brute Force. This applies wherever they are named (menus, status lines, tooltips, help text, headlines).
* In dropdown/menu entries only the name stays English; the bracketed tag is translated ("Kirkwood (Recommended)" -> "Kirkwood (<recommended>)"). The "Brute Force (C·P(B,N))" entries stay exactly as in English, since the bracket is a formula.
* "exact"/"light" as ordinary adjectives (100% exact, light blue) are translated normally.
* This supersedes any older row below that gives a translated model or optimiser name.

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
| foliage | Foliage (kept English) | owner decision 2026-12-16: English in every language (see top section) |
| trunk / hat | tronco / Hat | "Hat" is nether tree farming jargon: never translate it, in any language |
| blast chamber | Blast Chamber (kept English) | owner decision 2026-12-16: English in every language (see top section) |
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
| Foliage | Foliage (kept English) | owner decision 2026-12-16; see top section |
| Blast chamber | Blast Chamber (kept English) | no official term; see "Foliage / Blast Chamber decision" below |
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
* Unverifiable / non-official (kept as descriptive Spanish, not game terms): hongo gigante, tronco, copa, diseño, esquema (Foliage and Blast Chamber are kept English).
* "casilla" is used for grid tiles/cells and for the plural-suffix template " ({} Position{})" (English passes "s", and "posición"+"s" would be wrong); "posición" elsewhere.

## German (de)

Variant: de_de (Germany). Official terms verified against the game's `de_de.json` lang file
(https://raw.githubusercontent.com/InventivetalentDev/minecraft-assets/1.21/assets/minecraft/lang/de_de.json, Java 1.21).
Style: informal "du" imperative in instructions ("Klicke", "Gib ... ein"); short nouns or infinitives on buttons/menus; German keyboard names "Strg" (Ctrl) and "Umschalt" (Shift), with "Alt", "Esc", "Enter" unchanged; space before "%"; decimal point left as in code (runtime numbers and typed input use a point); the literal input value 'Off' stays English because the entry field shows and parses it.

| English | German (chosen) | Source / note |
|---|---|---|
| dispenser | Werfer | de_de `block.minecraft.dispenser` (note: "Spender" is the dropper, `block.minecraft.dropper`) |
| bone meal / bonemeal | Knochenmehl | de_de `item.minecraft.bone_meal` |
| crimson nylium | Karmesin-Nezel | de_de `block.minecraft.crimson_nylium` |
| warped nylium | Wirr-Nezel | de_de `block.minecraft.warped_nylium` |
| nylium (generic) | Nezel | derived from the two above |
| Crimson / Warped | Karmesin / Wirr | de_de crimson/warped block names and `biome.minecraft.crimson_forest` / `warped_forest` |
| crimson / warped fungus | Karmesinpilz / Wirrpilz | de_de `block.minecraft.crimson_fungus` / `warped_fungus` |
| shroomlight | Pilzlicht (pl. Pilzlichter) | de_de `block.minecraft.shroomlight`; plural is ordinary grammar |
| nether wart block | Netherwarzenblock; UI shorthand Warzenblock | de_de `block.minecraft.nether_wart_block` |
| stem | Stiel | de_de `block.minecraft.crimson_stem` / `warped_stem` (Karmesinstiel, Wirrstiel) |
| vines | Ranken | de_de `block.minecraft.vine`; also `weeping_vines` Trauerranken, `twisting_vines` Zwirbelranken |
| nether sprouts | Nethersprossen | de_de `block.minecraft.nether_sprouts` |
| red / blue / cyan / light blue concrete | Roter / Blauer / Türkiser / Hellblauer Beton | de_de `block.minecraft.*_concrete`; "Dark blue concrete" is the in-game "Blauer Beton" |
| piston | Kolben | de_de `block.minecraft.piston`; "clearing pistons" = Räumkolben (descriptive) |
| Nether | Nether | de_de `advancements.nether.root.title` |
| Huge Fungus, Hat, Foliage, Blast Chamber, Schematic | kept English | not in the lang file; compounds are hyphenated (Hat-Höhe, Foliage-Modell) |
| Core, VUNTF, Ncore | kept English | community jargon |
| Stemlight, ncolyer, litemapy, Branch-and-Bound, BnB | kept as-is | owner decision |
| Kirkwood, Light, VRM, X/Y/Z, YAML, Excel, WB | kept as-is | model names / notation |
| Exact, Simulated Annealing, Annealing, Brute Force | kept English | model/optimiser names (owner decision) |
| layout, heatmap, drops | Layout, Heatmap, Drops | usual German loanwords |
| trunk | Stamm | descriptive, not a game term (distinct from Stiel = stem blocks) |
| nether tree farm | Nether-Baumfarm | Nether official; Baumfarm descriptive |
| firing order | Feuerreihenfolge | descriptive |
| cleared / clearing dispenser | Räum-Werfer (status field: "Geräumt") | descriptive; one term for the dispenser |
| blocked block | blockierter Block | descriptive |
| layer | Ebene | descriptive |
| Playerless / Playerful Core Tools | Core-Tools ohne Spieler / mit Spieler | tool names, translated (owner decision) |
| Dual Core Tools, Ncore VUNTF Tools | Dual-Core-Tools, Ncore-VUNTF-Tools | tool names |

### German notes

* Unverifiable / non-official (descriptive German, not game terms): Stamm, Baumfarm, Netherpilz, Feuerreihenfolge, Räum-Werfer, Räumkolben, Wachstumswerfer, Ranken-Ebene, Innen/Außen/Ecken/Rankenregion.
* `' ({} Position{})'` is rendered " ({} Slot{})" because English passes "s" as the plural suffix and "Position"+"s" would be wrong in German.
* "{}-Pilze" fallback templates receive "Crimson"/"Warped" in English from the call site; the specific templates use Karmesinpilze / Wirrpilze.

### German review

* Re-verified the official terms in the table against de_de.json (1.21.4, https://assets.mcasset.cloud/1.21.4/assets/minecraft/lang/de_de.json): all match (Werfer = dispenser, Spender = dropper, Stiel = stem, Pilzlicht, Netherwarzenblock, Nethersprossen, Nezel, the four concretes). "Hat" exists only as a skin part ("Hut") and stays "Hat".
* Model and optimiser names are now English everywhere (owner decision), replacing "Exakt" and "Exaktes Branch-and-Bound".
* One term for the clearing/cleared dispenser ("Räum-Werfer"); "geräumt" remains for the status field and the cleared block.
* Progress texts such as "Analysiere..." / "Erzeuge..." read like commands; now "Analyse läuft..." / "... werden erzeugt".
* Wording fixes: "Reset Grid" = "Raster zurücksetzen" ("Leeren" is the Clear button), "Outputs" = "Ergebnisse" ("Ausgaben" also means expenses), "feasible layout" = "zulässiges Layout", "objective" = "Zielfunktion", "Raw ... per VRM" = "(brutto)", "Peak" = "Max.", firing-order variants, "klicke auf ...".
* For a native speaker: Räum-Werfer, Räumkolben, Feuerreihenfolge, Core (kept English), Stamm, Drops, the " ({} Slot{})" fallback.

## Swedish (sv)

Variant: sv_se. Official terms verified against the game's `sv_se.json` lang file (Java 1.21.4,
https://assets.mcasset.cloud/1.21.4/assets/minecraft/lang/sv_se.json, compared with `en_us.json` from the same place).
Style: "du" in instructions ("Klicka", "Dra"); short imperatives/nouns on buttons and menus; compounds written as one word,
hyphenated after English words, abbreviations and numbers ("Foliage-modell", "VRM-avkodare", "5x5-plattform").
Space before % in Swedish text; decimal points left as in code. "Nether" compounds are capitalised as in game ("Netherportal").

| English | Swedish (chosen) | Source / note |
|---|---|---|
| dispenser | automat (pl. automater) | `block.minecraft.dispenser` |
| bone meal / bonemeal | benmjöl | `item.minecraft.bone_meal` |
| crimson nylium | karmosinnycel | `block.minecraft.crimson_nylium` |
| warped nylium | förvrängd nycel | `block.minecraft.warped_nylium` |
| nylium (generic) | nycel | derived from the two above |
| Crimson / Warped (adjective) | karmosin(-) / förvrängd | from the nylium, fungus and stem names; values interpolated at runtime ({}-svampar etc.) arrive in English |
| crimson / warped fungus | karmosinsvamp / förvrängd svamp | `block.minecraft.crimson_fungus` / `warped_fungus` |
| nether fungus | Nethersvamp | derived compound, not a lang entry |
| shroomlight / "Shrooms" | svampljus | `block.minecraft.shroomlight` |
| nether wart block | nethervårtsblock | `block.minecraft.nether_wart_block` |
| wart block (shorthand) | vårtblock | `block.minecraft.warped_wart_block` ("Förvrängt vårtblock") |
| "(Warts)" | (vårtor) | `item.minecraft.nether_wart` ("Nethervårta") |
| stem / trunk | stam; counted stem blocks: stamblock | `block.minecraft.crimson_stem` ("Karmosinstam"); "stamblock" keeps counted stems apart from the trunk |
| vines | klätterväxt | `block.minecraft.vine`; also used for the "vines region" |
| nether sprouts | netherskott | `block.minecraft.nether_sprouts` |
| red / blue / cyan / light blue concrete | röd / blå / turkos / ljusblå betong | `block.minecraft.*_concrete`; "Dark blue concrete" is the in-game blå betong |
| piston | kolv ("rensningskolvar") | `block.minecraft.piston` |
| composted / composting | komposterad / kompostering | `block.minecraft.composter` ("Kompost") |
| Nether | Nether | `advancements.nether.root.title` |
| Huge Fungus, Hat, Foliage, Blast Chamber, Schematic, ncore, VUNTF | kept English | not in the lang file (Hat: owner decision, although `Hat` the sound/item word exists as "Hatt") |
| Branch-and-Bound, BnB, Stemlight, ncolyer, litemapy, Kirkwood, Light, VRM, X/Y/Z, YAML, Excel | kept as-is | names and notation |
| Exact, Simulated Annealing, Annealing, Brute Force | kept English | model/optimiser names (owner decision) |
| accurate | noggrann | not "exakt", which would read as the Exact model |
| optimiser / optimise | optimerare / optimera | |
| layout | layout (pl. layouter) | |
| heatmap | värmekarta | |
| firing order | avfyrningsordning | |
| cleared / clearing dispenser | rensad automat | descriptive; one term for both |
| blocked block | blockerat block | |
| Playerless / Playerful / Dual Core Tools | Verktyg för spelarlösa kärnor / kärnor med spelare / dubbelkärnor | tool names, translated |
| Ncore VUNTF Tools | Verktyg för Ncore VUNTF | |
| nether tree farm | Netherträdfarm | descriptive, not a game term |

### Swedish notes

* Unverifiable / non-official (descriptive Swedish, review welcome): Netherträdfarm, Nethersvamp, kärna, avfyrningsordning, rensad automat, avkylning.
* The typed value 'Off' stays English in the threshold hint because the entry parser only accepts English words.
* " ({} Position{})" and "{} Unique Optimal Layout{}{}{}" receive the English plural "s".

### Swedish review

* Re-verified the official terms in the table against sv_se.json (1.21.4): all match (automat = dispenser, utmatare = dropper, stam, svampljus, nethervårtsblock, nycel, klätterväxt, netherskott, the four concretes). "Hat" exists only as a skin part ("Hatt") and stays "Hat".
* Model and optimiser names are now English everywhere (owner decision), replacing "Exakt", "Simulerad glödgning", "Glödgning" and "Totalsökning".
* "accurate" is "noggrann", so it no longer reads as the Exact model.
* Counted stems are "stamblock" so they are not confused with the trunk ("stam").
* One term for the clearing/cleared dispenser ("rensad automat"); the grid's clear action in the tooltip is now "Ta bort".
* Wording fixes: Branch-and-Bound has one gender (en), "Warped" is no longer used without a noun ("förvrängd nycel"), "Raw ... per VRM" = "(brutto)", firing-order variants, "Föregående", clearer error titles.
* For a native speaker: rensad automat, rensningskolvar, kärna (core), Netherträdfarm, Nethersvamp, stamblock, "Mellan" (font size), the gender of the English loans Foliage, Schematic and Branch-and-Bound.

## Foliage / Blast Chamber decision (sv, zh) - checked 2026-12-16

Checked: the game lang files (https://assets.mcasset.cloud/1.21.4/assets/minecraft/lang/sv_se.json and zh_cn.json; no key or value for "foliage" as vegetation of a huge fungus, nor for a TNT blast chamber), https://zh.minecraft.wiki/w/巨型菌 (disambiguation page; no term for the surrounding vegetation or for a blast chamber), https://minecraft.wiki/w/Huge_fungus (no Swedish article; no "blast chamber"). "Foliage" in the wiki is only the biome colour tint, a different meaning. "Blast chamber" is community jargon with no official or wiki term in either language.

| Term | sv | zh | Verified? |
|---|---|---|---|
| Foliage (generated roots, vines, sprouts, fungi, i.e. a group of blocks) | Foliage (kept English) | Foliage (kept English) | no official term exists; decision: keep English |
| Blast Chamber | Blast Chamber (kept English) | Blast Chamber (kept English) | no official term exists; decision: keep English |
| individual foliage blocks, if ever named | sv: Netherskott, Karmosinrötter / Förvrängda rötter, Tårklätterväxt, Vridande klätterväxt, Svampljus | zh: 下界苗, 绯红菌索 / 诡异菌索, 垂泪藤, 缠怨藤, 菌光体 | yes (lang files) |

Note: zh_cn names roots 菌索 (not 根), weeping/twisting vines 垂泪藤 / 缠怨藤 (not generic 藤蔓, which is only "Vines"); sv names vines "klätterväxt". Not applied in the UI, which only uses the group word "foliage".
For a native speaker: nothing: the owner decided on 2026-12-16 that Foliage and Blast Chamber stay English (no 植被 / 爆破室 / växtlighet / sprängkammare).
