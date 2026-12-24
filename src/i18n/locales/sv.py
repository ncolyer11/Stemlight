"""Swedish (sv_se) catalog. See src/i18n/__init__.py for the format.

Conventions: instructions address the user as "du"; buttons/menus use short imperatives or nouns.
Minecraft terms follow the official sv_se lang file (see GLOSSARY.md).
"""

TRANSLATIONS: dict[str, str] = {
    'C = number of cycles\nB = number of blocks (length × width − blocked)\nN = number of dispensers\nP(B,N) = permutations: B! / (B−N)!':
        'C = antal cykler\nB = antal block (längd × bredd − blockerade)\nN = antal automater\nP(B,N) = permutationer: B! / (B−N)!',
    'C = number of cycles\nB = number of blocks (length × width − blocked)\nN = number of dispensers\nP(B,N) = permutations: B! / (B−N)!\n2^N = each dispenser cleared or not':
        'C = antal cykler\nB = antal block (längd × bredd − blockerade)\nN = antal automater\nP(B,N) = permutationer: B! / (B−N)!\n2^N = varje automat rensad eller inte',
    'Branch-and-Bound (Exact) (Recommended)':
        'Branch-and-Bound (Exact) (rekommenderas)',
    'Simulated Annealing (Versatile)':
        'Simulated Annealing (mångsidig)',
    'Brute Force (C·P(B,N))':
        'Brute Force (C·P(B,N))',
    'Brute Force (C·2^N·P(B,N))':
        'Brute Force (C·2^N·P(B,N))',
    'Estimated optimisation time for current layout: ≥ 50 hours (too long!!)':
        'Beräknad optimeringstid för aktuell layout: ≥ 50 timmar (för lång tid!!)',
    'Brute Force checks every layout and firing order.':
        'Brute Force kontrollerar varje layout och avfyrningsordning.',
    'Brute Force evaluates every layout and firing order.':
        'Brute Force utvärderar varje layout och avfyrningsordning.',
    'Brute Force evaluates every layout and firing order. Light model enabled (slightly less accurate when dispensers overlap).':
        'Brute Force utvärderar varje layout och avfyrningsordning. Light-modellen är aktiverad (något mindre noggrann när automater överlappar).',
    'Brute Force evaluates every layout and firing order. Light model enabled (slightly less accurate when dispensers overlap). Cleared dispensers only apply on 2+ cycles.':
        'Brute Force utvärderar varje layout och avfyrningsordning. Light-modellen är aktiverad (något mindre noggrann när automater överlappar). Rensade automater gäller bara vid 2+ cykler.',
    'Brute Force evaluates every layout and firing order. Exact Tracking model enabled for every layout.':
        'Brute Force utvärderar varje layout och avfyrningsordning. Exact Tracking-modellen är aktiverad för varje layout.',
    'Brute Force evaluates every layout and firing order. Exact Tracking model enabled for every layout. Cleared dispensers only apply on 2+ cycles.':
        'Brute Force utvärderar varje layout och avfyrningsordning. Exact Tracking-modellen är aktiverad för varje layout. Rensade automater gäller bara vid 2+ cykler.',
    'Brute Force evaluates every layout and firing order. Kirkwood model enabled (accurate for overlapping dispensers).':
        'Brute Force utvärderar varje layout och avfyrningsordning. Kirkwood-modellen är aktiverad (noggrann för överlappande automater).',
    'Brute Force evaluates every layout and firing order. Kirkwood model enabled (accurate for overlapping dispensers). Cleared dispensers only apply on 2+ cycles.':
        'Brute Force utvärderar varje layout och avfyrningsordning. Kirkwood-modellen är aktiverad (noggrann för överlappande automater). Rensade automater gäller bara vid 2+ cykler.',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Light model enabled (slightly less accurate when dispensers overlap).':
        'Brute Force utvärderar varje layout och avfyrningsordning. Optimerar med karmosinberäkningar. Light-modellen är aktiverad (något mindre noggrann när automater överlappar).',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Light model enabled (slightly less accurate when dispensers overlap). Cleared dispensers only apply on 2+ cycles.':
        'Brute Force utvärderar varje layout och avfyrningsordning. Optimerar med karmosinberäkningar. Light-modellen är aktiverad (något mindre noggrann när automater överlappar). Rensade automater gäller bara vid 2+ cykler.',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Exact Tracking model enabled for every layout.':
        'Brute Force utvärderar varje layout och avfyrningsordning. Optimerar med karmosinberäkningar. Exact Tracking-modellen är aktiverad för varje layout.',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Exact Tracking model enabled for every layout. Cleared dispensers only apply on 2+ cycles.':
        'Brute Force utvärderar varje layout och avfyrningsordning. Optimerar med karmosinberäkningar. Exact Tracking-modellen är aktiverad för varje layout. Rensade automater gäller bara vid 2+ cykler.',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Kirkwood model enabled (accurate for overlapping dispensers).':
        'Brute Force utvärderar varje layout och avfyrningsordning. Optimerar med karmosinberäkningar. Kirkwood-modellen är aktiverad (noggrann för överlappande automater).',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Kirkwood model enabled (accurate for overlapping dispensers). Cleared dispensers only apply on 2+ cycles.':
        'Brute Force utvärderar varje layout och avfyrningsordning. Optimerar med karmosinberäkningar. Kirkwood-modellen är aktiverad (noggrann för överlappande automater). Rensade automater gäller bara vid 2+ cykler.',
    'Foliage Collected...':
        'Insamlad Foliage...',
    'Foliage Collected':
        'Insamlad Foliage',
    'Percentage of excess foliage collected and composted (0-100):':
        'Andel överflödig Foliage som samlas in och komposteras (0-100):',
    'Enter a number from 0 to 100.':
        'Ange ett tal från 0 till 100.',
    'Wait for the current optimisation to finish, or cancel it, before changing this.':
        'Vänta tills den pågående optimeringen är klar, eller avbryt den, innan du ändrar detta.',
    'Reset to 82.5%':
        'Återställ till 82.5 %',
    'Restart Now':
        'Starta om nu',
    'OK':
        'OK',
    'Restart':
        'Starta om',
    'An optimisation is still running. Restart anyway and cancel it?':
        'En optimering körs fortfarande. Starta om ändå och avbryt den?',
    'This tool evaluates and optimises dispenser placement and firing order on a platform of nylium to maximise fungus production while satisfying a bone meal efficiency threshold.\n\nKnown limitation (cleared dispensers): over 2+ cycles the growth dispensers fire an instant before the clearing pistons every cycle, so fungi can grow at the end of every cycle, not just the last. A fungus that grows can also generate wart blocks in nearby air gaps, which blocks later foliage from generating in those spots. This is not modelled yet, so results for multi-cycle layouts with cleared dispensers are approximate. Foliage on a cleared block is currently only counted from the final cycle, whereas in reality it is cleared directly after each growth attempt and still counts towards the composted foliage pool.':
        'Det här verktyget utvärderar och optimerar automaternas placering och avfyrningsordning på en plattform av nycel för att maximera svampproduktionen och samtidigt uppfylla ett tröskelvärde för benmjölseffektivitet.\n\nKänd begränsning (rensade automater): vid 2+ cykler avfyras tillväxtautomaterna ett ögonblick före rensningskolvarna i varje cykel, så svampar kan växa i slutet av varje cykel, inte bara den sista. En svamp som växer kan också generera vårtblock i närliggande luftluckor, vilket hindrar senare Foliage från att genereras på de platserna. Detta är inte modellerat ännu, så resultaten för layouter med flera cykler och rensade automater är ungefärliga. Foliage på ett rensat block räknas för närvarande bara från den sista cykeln, medan den i verkligheten rensas direkt efter varje tillväxtförsök och ändå räknas med i den komposterade Foliage-mängden.',
    'Brute Force':
        'Brute Force',
    'Font size updated. Reopen this tool (or restart Stemlight) to apply it to open windows.':
        'Teckenstorleken har uppdaterats. Öppna verktyget igen (eller starta om Stemlight) för att tillämpa den på öppna fönster.',
    'Starting Brute Force...':
        'Startar Brute Force...',
    'Simulated Annealing':
        'Simulated Annealing',
    'Brute Force unavailable with blocked blocks':
        'Brute Force är inte tillgänglig med blockerade block',
    'Brute Force does not support blocked blocks; switch Optimiser to Simulated Annealing.':
        'Brute Force stöder inte blockerade block; byt Optimerare till Simulated Annealing.',
    'STEMLIGHT':
        'STEMLIGHT',
    'Stemlight':
        'Stemlight',
    'File':
        'Arkiv',
    'Config':
        'Inställningar',
    'Help':
        'Hjälp',
    'View':
        'Visa',
    'Exit':
        'Avsluta',
    'Close':
        'Stäng',
    'Close (Esc)':
        'Stäng (Esc)',
    'Close Window':
        'Stäng fönster',
    'Cancel':
        'Avbryt',
    'Pause':
        'Pausa',
    'Resume':
        'Fortsätt',
    'Dismiss':
        'Dölj',
    'Open Tool':
        'Öppna verktyg',
    'Open File':
        'Öppna fil',
    'View Results':
        'Visa resultat',
    'Error':
        'Fel',
    'Success':
        'Klart',
    'Saved':
        'Sparat',
    'Information':
        'Information',
    'Back to Main Menu':
        'Tillbaka till huvudmenyn',
    '← Back to Menu':
        '← Till menyn',
    'Main Menu':
        'Huvudmeny',
    'Font Size':
        'Teckenstorlek',
    'Small':
        'Liten',
    'Medium':
        'Mellan',
    'Large':
        'Stor',
    'Language':
        'Språk',
    'Language updated. Restart Stemlight to apply it to windows that are already open.':
        'Språket har uppdaterats. Starta om Stemlight för att tillämpa det på redan öppna fönster.',
    'Hide Wart Blocks in Output':
        'Dölj vårtblock i utdata',
    'Controls & Navigation':
        'Kontroller och navigering',
    'Left-click any tool: Open inside the main window\nMiddle-click or Ctrl+Left-click any tool: Open in a separate window':
        'Vänsterklicka på ett verktyg: öppna i huvudfönstret\nMittenklicka eller Ctrl+vänsterklicka på ett verktyg: öppna i ett separat fönster',
    'Farm Rates & Efficiency':
        'Produktion och effektivitet',
    'Hourly drops, bonemeal balance, and layout efficiency':
        'Utbyte per timme, benmjölsbalans och layouteffektivitet',
    'Chart Viewer':
        'Diagramvisare',
    'Reference heatmaps and nether fungus distributions':
        'Referensvärmekartor och fördelningar för Nethersvampar',
    'Playerless Core Tools':
        'Verktyg för spelarlösa kärnor',
    'Dispenser layout solver, optimiser, and heatmap export':
        'Lösare, optimerare och värmekartsexport för automatlayouter',
    'VRM Decoder':
        'VRM-avkodare',
    'Analyse encoded .litematic layouts and VRM counts':
        'Analysera kodade .litematic-layouter och VRM-antal',
    'Trunk Distribution':
        'Stamfördelning',
    'Stem yield and efficiency across harvested layers':
        'Utbyte av stamblock och effektivitet för skördade lager',
    'Credits':
        'Medverkande',
    'Version details and project attribution':
        'Versionsinfo och projektets upphovsperson',
    'Background Optimisation':
        'Optimering i bakgrunden',
    'Cancelled':
        'Avbruten',
    'Made by ncolyer':
        'Skapad av ncolyer',
    'A program that calculates the rates of a nether tree farm from basic info or an encoded ntf layout schematic file':
        'Ett program som beräknar produktionen i en Netherträdfarm utifrån grundinformation eller en Schematic-fil med kodad ntf-layout',
    'Displays charts on various nether tree farm related statistics and phenomena.':
        'Visar diagram över statistik och fenomen kring Netherträdfarmar.',
    'Calculates distribution of fungus, and bone meal usage, for a given grid of nylium, and placement and fire order of dispensers.':
        'Beräknar svampfördelning och benmjölsåtgång för ett givet rutnät av nycel samt automaternas placering och avfyrningsordning.',
    'A program that outputs the efficiency and VRM count information for a given encoded ntf layout schematic file':
        'Ett program som visar effektivitet och VRM-antal för en given Schematic-fil med kodad ntf-layout',
    'Calculates the number of stems and stem efficiency for a given trunk distribution.':
        'Beräknar antalet stamblock och stameffektiviteten för en given stamfördelning.',
    'Shows credits':
        'Visar medverkande',
    'Nether Tree Farm Rates Calculator':
        'Produktionskalkylator för Netherträdfarm',
    'Nether Tree Farm Layout Efficiency Calculator':
        'Layouteffektivitet för Netherträdfarm',
    'Trunk Distribution Calculator':
        'Kalkylator för stamfördelning',
    'How to Use This Tool':
        'Så använder du verktyget',
    'How to Use this Tool':
        'Så använder du verktyget',
    'Decimal Places':
        'Decimaler',
    ' Advanced Options ':
        ' Avancerade alternativ ',
    'Enabled':
        'Aktiverad',
    'Layer 2 Dispenser':
        'Automat i lager 2',
    'Infinite Dispensers':
        'Obegränsade automater',
    'Dispensers':
        'Automater',
    'Dispenser Fire Period':
        'Automaternas avfyrningsperiod',
    'Hat Harvesting Period':
        'Skördeperiod för Hat',
    'Trunk Harvesting Period':
        'Skördeperiod för stam',
    'Trunk Harvesting Top Layer':
        'Översta skördelager för stam',
    'Trunk Harvesting Bottom Layer':
        'Nedersta skördelager för stam',
    'Calculate!':
        'Beräkna!',
    'Calculation Error':
        'Beräkningsfel',
    'Estimated Farm Output':
        'Beräknad farmproduktion',
    'Wart Blocks/h':
        'Vårtblock/h',
    'Fungus Used/h':
        'Använda svampar/h',
    'Bone Meal Produced/h':
        'Producerat benmjöl/h',
    'Bone Meal Used/h':
        'Använt benmjöl/h',
    'Bone Meal Required/h':
        'Benmjölsbehov/h',
    'Stems/h':
        'Stamblock/h',
    'Shrooms/h':
        'Svampljus/h',
    'Stem Efficiency':
        'Stameffektivitet',
    'Shroomlight Efficiency':
        'Svampljuseffektivitet',
    'Wart Block Efficiency':
        'Vårtblockseffektivitet',
    'Total Drops/h':
        'Totalt utbyte/h',
    'Click to browse or drop a .litematic layout schematic here.':
        'Klicka för att bläddra eller släpp en .litematic-layout här.',
    'Please drop a .litematic schematic file.':
        'Släpp en Schematic-fil av typen .litematic.',
    'Invalid File':
        'Ogiltig fil',
    'Invalid Input':
        'Ogiltig inmatning',
    'Invalid Schematic':
        'Ogiltig Schematic',
    'Please enter whole numbers for all fields.':
        'Ange heltal i alla fält.',
    'Dispenser fire period must be greater than 0.':
        'Automaternas avfyrningsperiod måste vara större än 0.',
    'Hat and trunk harvesting periods must be greater than 0.':
        'Skördeperioderna för Hat och stam måste vara större än 0.',
    'Dispensers cannot be negative.':
        'Antalet automater kan inte vara negativt.',
    'These periods take too long to line up to calculate. Try periods with a common factor.':
        'Perioderna tar för lång tid på sig att sammanfalla för att kunna beräknas. Prova perioder med en gemensam faktor.',
    'Encoded Layout .litematic':
        'Kodad .litematic-layout',
    'Schematic: None':
        'Schematic: ingen',
    'Schematic: None (drop or click .litematic)':
        'Schematic: ingen (släpp .litematic eller klicka)',
    'Schematic: Failed to load':
        'Schematic: kunde inte läsas in',
    'Schematic Error':
        'Schematic-fel',
    'Select Schematic':
        'Välj Schematic',
    'Select Encoded Layout Schematic':
        'Välj Schematic med kodad layout',
    'Litematic files':
        'Litematic-filer',
    'All files':
        'Alla filer',
    'Analysing...':
        'Analyserar...',
    "Schematics should be created and imported with the following format:\n - No VRM: Red concrete (a position such as the trunk region or any spot not 3 blocks above a pre-placed wart block).\n - VRM1: Dark blue concrete (1 block above a pre-placed wart block).\n - VRM2: Cyan concrete (2 blocks above a pre-placed wart block).\n - VRM3: Light blue concrete (3 blocks above a pre-placed wart block).\n\nNote in some layouts there may be intermediary types of VRM which can generally be approximated by selecting the closest integer VRM.\n\nOnce you've encoded all your layout with concrete, take either a 7x27x7 schematic centred just above the base nylium block, or a 7x28x7 schematic including the center Crimson/Warped nylium at the bottom (3, 0, 3).":
        'Schematic-filer ska skapas och importeras i följande format:\n - Ingen VRM: Röd betong (en position, till exempel i stamområdet, eller någon plats som inte är 3 block ovanför ett förplacerat vårtblock).\n - VRM1: Blå betong (1 block ovanför ett förplacerat vårtblock).\n - VRM2: Turkos betong (2 block ovanför ett förplacerat vårtblock).\n - VRM3: Ljusblå betong (3 block ovanför ett förplacerat vårtblock).\n\nObservera att vissa layouter kan ha mellanliggande typer av VRM, som oftast kan approximeras genom att välja närmaste heltals-VRM.\n\nNär du har kodat hela layouten med betong skapar du antingen en 7x27x7-Schematic centrerad precis ovanför basblocket av nycel, eller en 7x28x7-Schematic som inkluderar mittblocket av karmosinnycel/förvrängd nycel längst ned (3, 0, 3).',
    'Outputs':
        'Utdata',
    'From Layer:':
        'Från lager:',
    '...To Layer:':
        '...till lager:',
    '2nd Layer Dispenser:':
        'Automat i lager 2:',
    'Exclude layer 2':
        'Uteslut lager 2',
    'Layer values must be integers.':
        'Lagervärden måste vara heltal.',
    'Reset All':
        'Återställ allt',
    'Export YAML':
        'Exportera YAML',
    'Import YAML':
        'Importera YAML',
    'Import Layout...':
        'Importera layout...',
    'Export Layout...':
        'Exportera layout...',
    'Preview Heatmap...':
        'Visa värmekarta...',
    'Export Heatmap...': 'Exportera värmekarta...',
    'Optimal Layouts...':
        'Optimala layouter...',
    'Import Layout':
        'Importera layout',
    'Export Layout':
        'Exportera layout',
    'Import Error':
        'Importfel',
    'Export Error':
        'Exportfel',
    'Export Heatmap':
        'Exportera värmekarta',
    'Preview Heatmap':
        'Visa värmekarta',
    'Heatmap Preview Error':
        'Fel vid förhandsvisning av värmekarta',
    'Excel Workbook':
        'Excel-arbetsbok',
    'YAML files':
        'YAML-filer',
    'Show Warped Notice':
        'Visa info om förvrängd nycel',
    'Hide':
        'Dölj',
    "Don't show again":
        'Visa inte igen',
    "What's this Tool For?":
        'Vad är verktyget till för?',
    'Advanced Features':
        'Avancerade funktioner',
    'Show firing order arrows':
        'Visa pilar för avfyrningsordning',
    'Parameters & Model':
        'Parametrar och modell',
    'Foliage Model':
        'Foliage-modell',
    'Optimiser Mode':
        'Optimeringsläge',
    'Optimiser':
        'Optimerare',
    'Optimise':
        'Optimera',
    'Annealing Run Time':
        'Körtid för Annealing',
    'Annealing':
        'Annealing',
    'Length:':
        'Längd:',
    'Width:':
        'Bredd:',
    'Cycles:':
        'Cykler:',
    'Reset Grid':
        'Återställ rutnät',
    'Nylium Platform:':
        'Nycelplattform:',
    'Crimson':
        'Karmosin',
    'Warped':
        'Förvrängd',
    'Off':
        'Av',
    'Yes':
        'Ja',
    'No':
        'Nej',
    'Position':
        'Position',
    'Cleared':
        'Rensad',
    'Disable BM efficiency check':
        'Stäng av BM-effektivitetskontroll',
    'Include cleared in search':
        'Sök även med rensade',
    'Blast Chamber Eff.':
        'Blast Chamber-eff.',
    'Bone Meal Used':
        'Använt benmjöl',
    'Bone Meal per Fungi':
        'Benmjöl per svamp',
    'Block Stats':
        'Blockstatistik',
    'Net Bone Meal':
        'Benmjöl netto',
    'Total:':
        'Totalt:',
    'Bone Meal (Wart Blocks):':
        'Benmjöl (vårtblock):',
    'Bone Meal:':
        'Benmjöl:',
    '  • Crimson Fungi':
        '  • Karmosinsvampar',
    '  • Warped Fungi':
        '  • Förvrängda svampar',
    '  • Foliage':
        '  • Foliage',
    '  • Wart Blocks':
        '  • Vårtblock',
    '  • to Produce a Fungus':
        '  • per producerad svamp',
    '  • for Production':
        '  • för produktion',
    '  • for Growth':
        '  • för tillväxt',
    'Ready.':
        'Redo.',
    'Alt+Left':
        'Alt+Vänsterpil',
    'Optimal Layouts':
        'Optimala layouter',
    'Unique Optimal Layouts':
        'Unika optimala layouter',
    'View Unique Layouts':
        'Visa unika layouter',
    'Positions':
        'Positioner',
    '< Prev':
        '< Föregående',
    'Next >':
        'Nästa >',
    'Page 1 / 1 (0 layouts)':
        'Sida 1 / 1 (0 layouter)',
    'layout':
        'layout',
    'layouts':
        'layouter',
    'firing-order layouts':
        'varianter av avfyrningsordningen',
    'positions':
        'positioner',
    'version':
        'version',
    'versions':
        'versioner',
    'Dispenser':
        'Automat',
    'Cycle':
        'Cykel',
    'Cycles':
        'Cykler',
    'Number of dispenser activation cycles before reset (1-20).':
        'Antal aktiveringscykler för automaterna före återställning (1-20).',
    'Nylium platform length (1-11 blocks).':
        'Nycelplattformens längd (1-11 block).',
    'Nylium platform width (1-11 blocks).':
        'Nycelplattformens bredd (1-11 block).',
    'Clear placed dispensers & blocked blocks.\nShift-click: reset all parameters too.':
        'Ta bort placerade automater och blockerade block.\nSkift-klick: återställ även alla parametrar.',
    'Click: save layout to a YAML file.\nShift+Click: copy layout YAML to clipboard.':
        'Klick: spara layouten till en YAML-fil.\nSkift+klick: kopiera layoutens YAML till urklipp.',
    'Click: load layout from a YAML file.\nShift+Click: paste layout YAML from clipboard.':
        'Klick: läs in en layout från en YAML-fil.\nSkift+klick: klistra in layout-YAML från urklipp.',
    'Left-click: place dispenser': 'Vänsterklick: placera automat',
    'Middle-click: cleared / blocked': 'Mittenklick: rensad / blockerad',
    'Right-click: inspect block': 'Högerklick: inspektera block',
    'Grid zoom. Click to reset to 100%.':
        'Rutnätets zoom. Klicka för att återställa till 100 %.',
    'Zoom grid in (or Ctrl+MouseWheel up).':
        'Zooma in rutnätet (eller Ctrl+mushjulet uppåt).',
    'Zoom grid out (or Ctrl+MouseWheel down).':
        'Zooma ut rutnätet (eller Ctrl+mushjulet nedåt).',
    'Right-click any tile in the grid to inspect block & dispenser stats.':
        'Högerklicka på en ruta i rutnätet för att inspektera block- och automatstatistik.',
    'Click to collapse or expand layouts for this position.':
        'Klicka för att fälla ihop eller ut layouterna för den här positionen.',
    'Highlighted band shows where changing Bone Meal / Fungus actually affects layouts:\n  • Left (green): higher bone-meal efficiency\n  • Middle (orange): balanced efficiency vs yield\n  • Right (red): higher fungi yield / lower bone-meal efficiency\n  • Blue tick: current grid layout':
        'Det markerade bandet visar var en ändring av Benmjöl / svamp faktiskt påverkar layouterna:\n  • Vänster (grönt): högre benmjölseffektivitet\n  • Mitten (orange): balans mellan effektivitet och utbyte\n  • Höger (rött): högre svamputbyte / lägre benmjölseffektivitet\n  • Blått streck: rutnätets aktuella layout',
    "Type a Bone Meal / Fungus threshold (2.5–10.0) or 'Off', then press Enter.":
        "Skriv ett tröskelvärde för Benmjöl / svamp (2.5–10.0) eller 'Off' och tryck på Enter.",
    'Percentage of wart blocks recovered by the blast chamber (0-100%).\nDouble-click the slider to reset to 100%.':
        'Andel vårtblock som Blast Chamber tar tillvara (0-100 %).\nDubbelklicka på reglaget för att återställa till 100 %.',
    'Type Blast Chamber efficiency percentage (0–100%), then press Enter.':
        'Skriv effektiviteten för Blast Chamber i procent (0–100 %) och tryck på Enter.',
    'Average bone meal required to grow the generated desired fungi into huge fungi.':
        'Genomsnittlig mängd benmjöl som krävs för att få de genererade önskade svamparna att växa till Huge Fungus.',
    'Total compostable foliage produced excluding sprouts and desired fungi.':
        'Total komposterbar Foliage som produceras, exklusive netherskott och önskade svampar.',
    'Surplus bone meal after 1 global cycle of the core and harvest.\nTakes bone meal from composted wart blocks minus production and growth bone meal.':
        'Överskott av benmjöl efter 1 global cykel av kärnan och skörden.\nBenmjöl från komposterade vårtblock minus benmjöl för produktion och tillväxt.',
    'All other foliage generated at this position (excluding desired fungi).':
        'All annan Foliage som genereras på den här positionen (exklusive önskade svampar).',
    'Branch-and-Bound proves optimality automatically (ignores Run Time).':
        'Branch-and-Bound bevisar optimalitet automatiskt (ignorerar körtiden).',
    'Simulated Annealing (Timed Cooling)':
        'Simulated Annealing (tidsstyrd avkylning)',
    'Branch-and-Bound (Exact)':
        'Branch-and-Bound (Exact)',
    'Kirkwood (Recommended)':
        'Kirkwood (rekommenderas)',
    'Exact Tracking (2^N, Very Slow)':
        'Exact Tracking (2^N, mycket långsam)',
    'Light (Uncorrelated Fast)':
        'Light (okorrelerad, snabb)',
    'Wart Blocks (VRM 0)':
        'Vårtblock (VRM 0)',
    'Stems':
        'Stamblock',
    'Shroomlights':
        'Svampljus',
    'Wart Blocks':
        'Vårtblock',
    'All Foliage':
        'All Foliage',
    'Native Warped uses Simulated Annealing (which tries different firing orders across runs), so it shows a subset of optimal layouts rather than all optimal layouts like Branch-and-Bound (Exact) (which uses Crimson). Crimson also produces more fungi for most multi-dispenser/multi-cycle layouts.':
        'Nativ förvrängd beräkning använder Simulated Annealing (som provar olika avfyrningsordningar mellan körningarna), så den visar en delmängd av de optimala layouterna i stället för alla, som Branch-and-Bound (Exact) (som använder karmosin) gör. Karmosin ger dessutom fler svampar i de flesta layouter med flera automater eller cykler.',
    'Warped Nylium Optimisation Note':
        'Om optimering av förvrängd nycel',
    'Place ≥1 dispenser to see estimated optimisation time.':
        'Placera ≥1 automat för att se beräknad optimeringstid.',
    'Place ≥1 dispenser to highlight active BM range':
        'Placera ≥1 automat för att markera aktivt BM-intervall',
    'Place at least 1 dispenser on the grid to specify how many dispensers to optimise.':
        'Placera minst 1 automat i rutnätet för att ange hur många automater som ska optimeras.',
    'No Dispensers':
        'Inga automater',
    'Too many dispensers for platform':
        'För många automater för plattformen',
    'More dispensers than available platform cells.':
        'Fler automater än lediga rutor på plattformen.',
    'Branch-and-Bound unavailable with blocked blocks':
        'Branch-and-Bound är inte tillgänglig med blockerade block',
    'Branch-and-Bound does not support blocked blocks; switch Optimiser to Simulated Annealing.':
        'Branch-and-Bound stöder inte blockerade block; byt Optimerare till Simulated Annealing.',
    'Branch-and-Bound Not Applicable':
        'Branch-and-Bound kan inte användas',
    'Branch-and-Bound finds the guaranteed best layout using Light math (fast; slightly less accurate when dispensers overlap).':
        'Branch-and-Bound hittar den garanterat bästa layouten med Light-matematik (snabb; något mindre noggrann när automater överlappar).',
    'Branch-and-Bound finds the guaranteed best layout using the Kirkwood model.':
        'Branch-and-Bound hittar den garanterat bästa layouten med Kirkwood-modellen.',
    'Optimises using Crimson calculations.':
        'Optimerar med karmosinberäkningar.',
    ' Optimises using Crimson calculations.':
        ' Optimerar med karmosinberäkningar.',
    ' Uses Light search (fast; slightly less accurate when dispensers overlap).':
        ' Använder Light-sökning (snabb; något mindre noggrann när automater överlappar).',
    'Light model enabled (fast Branch-and-Bound; slightly less accurate when dispensers overlap).':
        'Light-modellen är aktiverad (snabb Branch-and-Bound; något mindre noggrann när automater överlappar).',
    'Kirkwood model enabled (accurate for overlapping dispensers).':
        'Kirkwood-modellen är aktiverad (noggrann för överlappande automater).',
    ' Cleared dispensers only apply on 2+ cycles.':
        ' Rensade automater gäller bara vid 2+ cykler.',
    ' Uses native Warped calculations; optimisation uses Crimson calculations.':
        ' Använder nativa förvrängda beräkningar; optimeringen använder karmosinberäkningar.',
    'Uses native Warped calculations; optimisation uses Crimson calculations.':
        'Använder nativa förvrängda beräkningar; optimeringen använder karmosinberäkningar.',
    'Uses native Warped calculations (it just takes a bit longer versus Crimson).':
        'Använder nativa förvrängda beräkningar (det tar bara lite längre tid än med karmosin).',
    '(it just takes a bit longer versus Crimson)':
        '(det tar bara lite längre tid än med karmosin)',
    'Place dispensers on the grid to see timing. Light is the fastest baseline model (1x).':
        'Placera automater i rutnätet för att se tider. Light är den snabbaste grundmodellen (1x).',
    'Place dispensers on the grid to see timing. Kirkwood is ~5-30x slower than Light.':
        'Placera automater i rutnätet för att se tider. Kirkwood är ~5-30x långsammare än Light.',
    'Place dispensers on the grid to see timing. Exact Tracking runs full 2^N overlap math (exponential in cluster size; ~2-10x slower than Light for small clusters).':
        'Placera automater i rutnätet för att se tider. Exact Tracking kör fullständig 2^N-överlappsmatematik (exponentiell i klusterstorlek; ~2-10x långsammare än Light för små kluster).',
    'Light (Fast)':
        'Light (snabb)',
    'Fastest baseline model (1x speed).':
        'Snabbaste grundmodellen (1x hastighet).',
    'Captures overlapping foliage correlations; ~5-30x slower than Light.':
        'Fångar korrelationer i överlappande Foliage; ~5-30x långsammare än Light.',
    'Exact Tracking (2^N, exponential in overlap size; compare with Light/Kirkwood).':
        'Exact Tracking (2^N, exponentiell i överlappets storlek; jämför med Light/Kirkwood).',
    'Foliage Model: Native Warped':
        'Foliage-modell: nativ förvrängd',
    'Foliage Model: Light (Fast)':
        'Foliage-modell: Light (snabb)',
    'Foliage Model: Kirkwood':
        'Foliage-modell: Kirkwood',
    'Fastest updates; slightly less accurate when dispensers overlap.':
        'Snabbaste uppdateringarna; något mindre noggrann när automater överlappar.',
    'Captures multi-dispenser overlap correlations accurately.':
        'Fångar överlappskorrelationer mellan flera automater korrekt.',
    '100% exact foliage math (exponential in overlap size; check estimated time above).':
        '100 % exakt Foliage-matematik (exponentiell i överlappets storlek; se beräknad tid ovan).',
    'Using native Warped evaluation • ':
        'Använder nativ förvrängd utvärdering • ',
    'Paused • ':
        'Pausad • ',
    'Paused • Optimisation paused...':
        'Pausad • Optimeringen är pausad...',
    'Starting optimisation...':
        'Startar optimering...',
    'Resuming optimisation...':
        'Återupptar optimering...',
    'Cancelling optimisation...':
        'Avbryter optimering...',
    ' (Crimson objective used; Warped metrics shown)':
        ' (karmosin används som mål; värden för förvrängd nycel visas)',
    'Cancelled before a feasible layout was found.':
        'Avbröts innan en genomförbar layout hittades.',
    'No layout found that meets the minimum Net Bone Meal.':
        'Ingen layout hittades som når den minsta nettomängden benmjöl.',
    'Optimisation Notice':
        'Om optimeringen',
    'Optimisation Error':
        'Optimeringsfel',
    'Optimisation Already Running':
        'En optimering körs redan',
    'No optimal layout results are available yet. Run Optimise first.':
        'Inga resultat med optimala layouter finns ännu. Kör Optimera först.',
    'Optimisation complete. No additional matching placements within 0.01% of the best were found; the best layout found has been applied on the grid.':
        'Optimeringen är klar. Inga ytterligare matchande placeringar inom 0.01 % av den bästa hittades; den bästa funna layouten har tillämpats i rutnätet.',
    'Clipboard is empty or does not contain text.':
        'Urklipp är tomt eller innehåller ingen text.',
    'Copied layout YAML to clipboard':
        'Layout-YAML kopierad till urklipp',
    'This tool evaluates and optimises dispenser placement and firing order on a platform of nylium to maximise fungus production while satisfying a bone meal efficiency threshold.':
        'Det här verktyget utvärderar och optimerar automaternas placering och avfyrningsordning på en plattform av nycel för att maximera svampproduktionen och samtidigt uppfylla ett tröskelvärde för benmjölseffektivitet.',
    'Block:':
        'Block:',
    '3D Slice:':
        '3D-snitt:',
    '3D View:':
        '3D-vy:',
    'All':
        'Alla',
    'All X Slices':
        'Alla X-snitt',
    'Hide Empty Air (<0.8%)':
        'Dölj tom luft (<0.8 %)',
    'Export Excel...':
        'Exportera Excel...',
    'Save Image...':
        'Spara bild...',
    'Save Heatmap Preview Image':
        'Spara förhandsbild av värmekarta',
    'Save Error':
        'Kunde inte spara',
    'PNG Image':
        'PNG-bild',
    'PDF Document':
        'PDF-dokument',
    'SVG Vector':
        'SVG-vektor',
    'Isometric':
        'Isometrisk',
    'Front (Z-Y)':
        'Framifrån (Z-Y)',
    'Side (X-Y)':
        'Från sidan (X-Y)',
    'Top-Down':
        'Ovanifrån',
    'X Slice Offset (Length)':
        'X-snittets förskjutning (längd)',
    'Z Offset (Width)':
        'Z-förskjutning (bredd)',
    'Height Y (1-27)':
        'Höjd Y (1-27)',
    'Blocks':
        'Block',
    'Cell Block Chance per Activation':
        'Blockchans per cell och aktivering',
    'Width Z (Platform 0..W-1)':
        'Bredd Z (plattform 0..W-1)',
    'Length X':
        'Längd X',
    'Height Y':
        'Höjd Y',
    'Height Y Above Nylium':
        'Höjd Y över nycel',
    'No yield':
        'Inget utbyte',
    ' [Kirkwood approx]':
        ' [Kirkwood-approx.]',
    'Huge Fungus Heatmap Preview':
        'Förhandsvisning av värmekarta för Huge Fungus',
    'No active dispensers placed\nClick the grid to place dispensers':
        'Inga aktiva automater placerade\nKlicka i rutnätet för att placera automater',
    ' (Platform)':
        ' (plattform)',
    ' (Overhang)':
        ' (överhäng)',
    'Actual Size 100%':
        'Verklig storlek 100 %',
    'Fit to Window':
        'Anpassa till fönstret',
    'Zoom In':
        'Zooma in',
    'Zoom Out':
        'Zooma ut',
    'Rotate 90° CW':
        'Rotera 90° medurs',
    'Rotate 90°':
        'Rotera 90°',
    'Save As...':
        'Spara som...',
    'Next Chart':
        'Nästa diagram',
    'Previous Chart':
        'Föregående diagram',
    'Close Viewer':
        'Stäng visaren',
    'Open in System Viewer':
        'Öppna i systemets bildvisare',
    'Open Photo Window':
        'Öppna bildfönster',
    'Open Selected Chart':
        'Öppna valt diagram',
    'Save Copy As...':
        'Spara kopia som...',
    'Save Copy...':
        'Spara kopia...',
    'Save Selected Copy...':
        'Spara kopia av valt...',
    'Save Chart Copy As':
        'Spara kopia av diagram som',
    'Error Opening Chart':
        'Kunde inte öppna diagrammet',
    'Error Opening Viewer':
        'Kunde inte öppna visaren',
    'Error Saving Chart':
        'Kunde inte spara diagrammet',
    'Image has invalid dimensions.':
        'Bilden har ogiltiga mått.',
    'PNG image':
        'PNG-bild',
    'JPEG image':
        'JPEG-bild',
    'Chart Viewer Help':
        'Hjälp för diagramvisaren',
    'Chart Viewer Shortcuts':
        'Genvägar i diagramvisaren',
    'Gallery Navigation:\n• Click any chart card to inspect it on the right.\n• Double-click a card or press Enter to open the Photo Window.\n• Filter by category or search captions and notes.\n\nPop-Out Photo Window Shortcuts:\n• Drag image to pan, mousewheel to zoom\n• Left / Right: Previous / Next chart\n• + / -: Zoom in / out\n• 0 / 1: Fit to window / Actual size (100%)\n• R: Rotate 90° clockwise\n• Ctrl+S: Save copy as...\n• Esc: Close viewer':
        'Navigering i galleriet:\n• Klicka på ett diagramkort för att granska det till höger.\n• Dubbelklicka på ett kort eller tryck på Enter för att öppna bildfönstret.\n• Filtrera efter kategori eller sök i bildtexter och anteckningar.\n\nGenvägar i det fristående bildfönstret:\n• Dra bilden för att panorera, mushjulet zoomar\n• Vänster / Höger: föregående / nästa diagram\n• + / -: zooma in / ut\n• 0 / 1: anpassa till fönstret / verklig storlek (100 %)\n• R: rotera 90° medurs\n• Ctrl+S: spara kopia som...\n• Esc: stäng visaren',
    'Filter:':
        'Filter:',
    'Filter charts...':
        'Filtrera diagram...',
    'Clear':
        'Rensa',
    'Clear Filters':
        'Rensa filter',
    'Notes':
        'Anteckningar',
    'No chart selected':
        'Inget diagram valt',
    'No preview available':
        'Ingen förhandsvisning',
    'No additional notes.':
        'Inga fler anteckningar.',
    'Select a chart from the gallery or adjust your filter.':
        'Välj ett diagram i galleriet eller ändra filtret.',
    'No charts match the active category or search filter.':
        'Inga diagram matchar den valda kategorin eller sökningen.',
    'Different Regions':
        'Olika regioner',
    'Growth & Heights':
        'Tillväxt och höjder',
    'Regions & VRM':
        'Regioner och VRM',
    'Spread & Rates':
        'Spridning och produktion',
    'Overview of the 7 nether fungus generation regions. Note that the 3rd (light blue) vines layer for the far left tree should be VL1 (dark blue).':
        'Översikt över de 7 genereringsregionerna för Nethersvampar. Observera att det 3:e (ljusblå) klätterväxtlagret för trädet längst till vänster ska vara VL1 (mörkblått).',
    'Note that the 3rd (light blue), vines layer\nfor the far left tree should be VL1 (dark blue)':
        'Observera att det 3:e (ljusblå) klätterväxtlagret\nför trädet längst till vänster ska vara VL1 (mörkblått)',
    'Note that the 3rd (light blue), vines layer for the far left tree should be VL1 (dark blue)':
        'Observera att det 3:e (ljusblå) klätterväxtlagret för trädet längst till vänster ska vara VL1 (mörkblått)',
    'Fungus Growth Chance':
        'Chans för svamptillväxt',
    'Growth probability for nether fungi across successive bone-meal attempts.':
        'Sannolikhet att Nethersvampar växer vid upprepade försök med benmjöl.',
    'Trunk Height Chances':
        'Chanser för stamhöjd',
    'Chance of a certain trunk height being picked after a fungus grows':
        'Chans att en viss stamhöjd väljs när en svamp har vuxit',
    'Chance of a certain trunk height being picked after a fungus grows.':
        'Chans att en viss stamhöjd väljs när en svamp har vuxit.',
    'Hat Height Chances':
        'Chanser för Hat-höjd',
    "Note the hat height seen in-game is 1 block higher\nthan what's shown in the graph":
        'Observera att den Hat-höjd som syns i spelet är 1 block högre\nän vad grafen visar',
    'Probability distribution of fungus hat heights. Note that the hat height seen in-game is 1 block higher than what is shown in the graph.':
        'Sannolikhetsfördelning för svampens Hat-höjd. Observera att den Hat-höjd som syns i spelet är 1 block högre än vad grafen visar.',
    'Trunk-Hat Pair Height Chances':
        'Chanser för par av stam- och Hat-höjd',
    'Chance of growing a fungus with a certain trunk and hat height.\nMultiply the hat height chance by the trunk height\nchance on the right to get the total probability':
        'Chans att få en svamp med en viss stam- och Hat-höjd.\nMultiplicera chansen för Hat-höjden med chansen för\nstamhöjden till höger för att få den totala sannolikheten',
    'Chance of growing a fungus with a certain trunk and hat height. Multiply the hat height chance by the trunk height chance on the right to get the total probability':
        'Chans att få en svamp med en viss stam- och Hat-höjd. Multiplicera chansen för Hat-höjden med chansen för stamhöjden till höger för att få den totala sannolikheten',
    'Chance of growing a fungus with a specific trunk and hat height. Multiply the hat height chance by the trunk height chance on the right to get total probability.':
        'Chans att få en svamp med en specifik stam- och Hat-höjd. Multiplicera chansen för Hat-höjden med chansen för stamhöjden till höger för att få den totala sannolikheten.',
    'Trunk Efficiency':
        'Stameffektivitet',
    'Percentage of stems harvested per fungi\nas you harvest more layers':
        'Andel skördade stamblock per svamp\nnär du skördar fler lager',
    'Percentage of stems harvested per fungus as you harvest more trunk layers.':
        'Andel skördade stamblock per svamp när du skördar fler stamlager.',
    'Shroomlight Distribution':
        'Fördelning av svampljus',
    'Probability distribution of total shroomlights generated per huge fungus.':
        'Sannolikhetsfördelning för totalt antal svampljus som genereras per Huge Fungus.',
    'Shroomlights per Layer':
        'Svampljus per lager',
    'Average number of shroomlights generated at each vertical Y-layer.':
        'Genomsnittligt antal svampljus som genereras i varje vertikalt Y-lager.',
    'Wart Blocks per Layer':
        'Vårtblock per lager',
    'Average number of wart blocks generated at each vertical Y-layer.':
        'Genomsnittligt antal vårtblock som genereras i varje vertikalt Y-lager.',
    'Shroomlight Heatmap':
        'Värmekarta för svampljus',
    '3D spatial probability heatmap showing where shroomlights generate around a grown fungus.':
        'Rumslig 3D-värmekarta över sannolikheten för var svampljus genereras kring en uppvuxen svamp.',
    'Wart Block Heatmap':
        'Värmekarta för vårtblock',
    '3D spatial probability heatmap showing where nether wart blocks generate around a grown fungus.':
        'Rumslig 3D-värmekarta över sannolikheten för var nethervårtsblock genereras kring en uppvuxen svamp.',
    'Internal Region Heatmap\n(Warts)':
        'Värmekarta för inre regionen\n(vårtor)',
    'Internal Region Heatmap (Warts)':
        'Värmekarta för inre regionen (vårtor)',
    'Chance of a wart block generating in just the internal region':
        'Chans att ett vårtblock genereras enbart i den inre regionen',
    'Chance of a wart block generating in just the internal region.':
        'Chans att ett vårtblock genereras enbart i den inre regionen.',
    'External Region Heatmap\n(Shrooms)':
        'Värmekarta för yttre regionen\n(svampljus)',
    'External Region Heatmap (Shrooms)':
        'Värmekarta för yttre regionen (svampljus)',
    'Chance of a shroomlight generating in just the external region':
        'Chans att ett svampljus genereras enbart i den yttre regionen',
    'Chance of a shroomlight generating in just the external region.':
        'Chans att ett svampljus genereras enbart i den yttre regionen.',
    'Corners Region Heatmap\n(Shrooms)':
        'Värmekarta för hörnregionen\n(svampljus)',
    'Corners Region Heatmap (Shrooms)':
        'Värmekarta för hörnregionen (svampljus)',
    'Chance of a shroomlight generating in just the corners region':
        'Chans att ett svampljus genereras enbart i hörnregionen',
    'Chance of a shroomlight generating in just the corners region.':
        'Chans att ett svampljus genereras enbart i hörnregionen.',
    'Vines Region Heatmap\n(Warts)':
        'Värmekarta för klätterväxtregionen\n(vårtor)',
    'Vines Region Heatmap (Warts)':
        'Värmekarta för klätterväxtregionen (vårtor)',
    'Chance of a wart block generating in just the vines region (no VRM)':
        'Chans att ett vårtblock genereras enbart i klätterväxtregionen (utan VRM)',
    'Chance of a wart block generating in just the vines region (without VRM).':
        'Chans att ett vårtblock genereras enbart i klätterväxtregionen (utan VRM).',
    'Wart Blocks per VRM':
        'Vårtblock per VRM',
    'Additional wart blocks generated per cycle for a\npre-placed VRM wart block placed at that given position':
        'Extra vårtblock som genereras per cykel för ett\nförplacerat VRM-vårtblock på den givna positionen',
    'Additional wart blocks generated per cycle for a pre-placed VRM wart block at that position.':
        'Extra vårtblock som genereras per cykel för ett förplacerat VRM-vårtblock på den positionen.',
    'Raw Wart Blocks per VRM':
        'Vårtblock per VRM (brutto)',
    'Additional wart blocks generated from VRM,\nnot taking into account the wart blocks lost\nvia blocking from the pre-placed wart block':
        'Extra vårtblock som genereras av VRM,\nutan hänsyn till de vårtblock som går förlorade\ngenom att det förplacerade vårtblocket blockerar',
    'Additional wart blocks generated from VRM without accounting for wart blocks lost via blocking from the pre-placed wart block.':
        'Extra vårtblock som genereras av VRM, utan hänsyn till vårtblock som går förlorade genom att det förplacerade vårtblocket blockerar.',
    'Warped Fungi Spread (%)':
        'Spridning av förvrängda svampar (%)',
    'Crimson Fungi Spread (%)':
        'Spridning av karmosinsvampar (%)',
    'Fungus distribution after bone-mealing a 5x5 platform of warped nylium':
        'Svampfördelning efter benmjöl på en 5x5-plattform av förvrängd nycel',
    'Fungus distribution after bone-mealing a 5x5 platform of warped nylium.':
        'Svampfördelning efter benmjöl på en 5x5-plattform av förvrängd nycel.',
    'Fungus distribution after bone-mealing a 5x5 platform of crimson nylium':
        'Svampfördelning efter benmjöl på en 5x5-plattform av karmosinnycel',
    'Fungus distribution after bone-mealing a 5x5 platform of crimson nylium.':
        'Svampfördelning efter benmjöl på en 5x5-plattform av karmosinnycel.',
    'Fungi after X Bone Meals':
        'Svampar efter X gånger benmjöl',
    'Total fungi generated after bone-mealing a 5x5 platform\nof warped vs crimson nylium a repeated amount of times':
        'Totalt antal svampar efter upprepad användning av benmjöl på en\n5x5-plattform av förvrängd nycel jämfört med karmosinnycel',
    'Total fungi generated after bone-mealing a 5x5 platform of warped versus crimson nylium a repeated number of times.':
        'Totalt antal svampar efter upprepad användning av benmjöl på en 5x5-plattform av förvrängd nycel jämfört med karmosinnycel.',
    'Avg Fungi Generated':
        'Genererade svampar (snitt)',
    'Invalid schematic: no regions found in the .litematic file.':
        'Ogiltig Schematic: inga regioner hittades i .litematic-filen.',
    'Invalid schematic: empty region bounds.':
        'Ogiltig Schematic: regionens gränser är tomma.',
    'Invalid schematic: missing encoded concrete blocks (red, blue, cyan, or light blue concrete) in the 7x27x7 encoding volume.':
        'Ogiltig Schematic: kodade betongblock saknas (röd, blå, turkos eller ljusblå betong) i kodningsvolymen 7x27x7.',
    'Invalid 7x28x7 schematic: missing Crimson or Warped Nylium at center base position (3, 0, 3).':
        'Ogiltig 7x28x7-Schematic: karmosinnycel eller förvrängd nycel saknas på basens mittposition (3, 0, 3).',
    'Invalid schematic: unexpected Nylium inside the 7x27x7 concrete encoding volume (check bottom Y alignment).':
        'Ogiltig Schematic: oväntad nycel inuti betongkodningsvolymen 7x27x7 (kontrollera justeringen i Y-led längst ned).',
    'Cycles must be at least 1.':
        'Antalet cykler måste vara minst 1.',
    'Branch-and-Bound (Exact) requires at least 1 dispenser.':
        'Branch-and-Bound (Exact) kräver minst 1 automat.',
    'Platform dimensions must be positive.':
        'Plattformens mått måste vara positiva.',
    'Branch-and-Bound (Exact) does not support blocked blocks; please use Simulated Annealing.':
        'Branch-and-Bound (Exact) stöder inte blockerade block; använd Simulated Annealing.',
    'Background job':
        'Bakgrundsjobb',
    'Left-click any tool: Open inside the main window\nMiddle-click or Ctrl+Left-click any tool: Open in a separate window\nMouse back button or Alt+Left: Return to the menu\nMouse forward button or Alt+Right: Reopen the last tool':
        'Vänsterklicka på ett verktyg: öppna i huvudfönstret\nMittenklicka eller Ctrl+vänsterklicka på ett verktyg: öppna i ett separat fönster\nMusens bakåtknapp eller Alt+Vänsterpil: gå tillbaka till menyn\nMusens framåtknapp eller Alt+Högerpil: öppna det senaste verktyget igen',
    'Branch-and-Bound does not support blocked blocks; switch Optimiser to Brute Force or Simulated Annealing.':
        'Branch-and-Bound stöder inte blockerade block; byt Optimerare till Brute Force eller Simulated Annealing.',
    'Branch-and-Bound does not support blocked blocks; switch Optimiser to Brute Force.':
        'Branch-and-Bound stöder inte blockerade block; byt Optimerare till Brute Force.',
    'Branch-and-Bound searches for the best layout (ignores Run Time).':
        'Branch-and-Bound söker efter den bästa layouten (ignorerar körtiden).',
    'Works out all correlation sets (can be very slow).':
        'Räknar ut alla korrelationsmängder (kan ta mycket lång tid).',
    'Brute Force evaluates every layout and firing order. Works out all correlation sets (can be very slow).':
        'Brute Force utvärderar varje layout och avfyrningsordning. Räknar ut alla korrelationsmängder (kan ta mycket lång tid).',
    'Foliage Model: Exact Tracking (2^N, Very Slow)':
        'Foliage-modell: Exact Tracking (2^N, mycket långsam)',
    'Foliage Model: Kirkwood (accurate but slower)':
        'Foliage-modell: Kirkwood (noggrann men långsammare)',
    'Foliage Model: Light (Native Warped)':
        'Foliage-modell: Light (nativ förvrängd)',
    'Simulated Annealing with Kirkwood does not support blocked blocks yet.':
        'Simulated Annealing med Kirkwood stöder inte blockerade block ännu.',
    'Blocked Blocks Not Supported':
        'Blockerade block stöds inte',
    'Native Warped uses Simulated Annealing (which tries different firing orders across runs), so it shows a subset of optimal layouts rather than all of them. Branch-and-Bound (Exact) is not available for Warped yet. Crimson also produces more fungi for most multi-dispenser/multi-cycle layouts.':
        'Nativ förvrängd beräkning använder Simulated Annealing (som provar olika avfyrningsordningar mellan körningarna), så den visar en delmängd av de optimala layouterna i stället för alla. Branch-and-Bound (Exact) är inte tillgänglig för förvrängd nycel ännu. Karmosin ger dessutom fler svampar i de flesta layouter med flera automater eller cykler.',
    'Brute Force evaluates every layout and firing order. Uses native Warped calculations.':
        'Brute Force utvärderar varje layout och avfyrningsordning. Använder nativa förvrängda beräkningar.',
    'Exact Tracking does not support cleared dispensers yet; switch Foliage Model to Light.':
        'Exact Tracking stöder inte rensade automater ännu; byt Foliage-modell till Light.',
    'Kirkwood does not support blocked blocks or cleared dispensers yet; switch Foliage Model to Light.':
        'Kirkwood stöder inte blockerade block eller rensade automater ännu; byt Foliage-modell till Light.',
    'Kirkwood does not support blocked blocks yet; switch Foliage Model to Light or Exact Tracking.':
        'Kirkwood stöder inte blockerade block ännu; byt Foliage-modell till Light eller Exact Tracking.',
    'Kirkwood does not support cleared dispensers yet; switch Foliage Model to Light.':
        'Kirkwood stöder inte rensade automater ännu; byt Foliage-modell till Light.',
    'Neither Branch-and-Bound nor Kirkwood supports blocked blocks yet; switch Optimiser to Brute Force or Simulated Annealing and Foliage Model to Light or Exact Tracking.':
        'Varken Branch-and-Bound eller Kirkwood stöder blockerade block ännu; byt Optimerare till Brute Force eller Simulated Annealing och Foliage-modell till Light eller Exact Tracking.',
    'Unavailable because:':
        'Kan inte väljas eftersom:',
    'Cycles must be 2 or more.':
        'Antalet cykler måste vara 2 eller fler.',
    'Branch-and-Bound (Exact) does not support cleared dispensers yet.':
        'Branch-and-Bound (Exact) stöder inte rensade automater ännu.',
    'The Exact Tracking foliage model does not support cleared dispensers yet.':
        'Foliage-modellen Exact Tracking stöder inte rensade automater ännu.',
    'The Kirkwood foliage model does not support cleared dispensers yet.':
        'Foliage-modellen Kirkwood stöder inte rensade automater ännu.',
    'Foliage model unavailable for this layout':
        'Foliage-modellen är inte tillgänglig för den här layouten',
    'Foliage Model Unavailable':
        'Foliage-modellen är inte tillgänglig',
    'Uses native Warped calculations.':
        'Använder nativa förvrängda beräkningar.',
    'Warped is optimised with Simulated Annealing or Brute Force using native Warped calculations. Annealing tries different firing orders across runs, so it shows a subset of optimal layouts. Branch-and-Bound (Exact) is not available for Warped yet. Crimson also produces more fungi for most multi-dispenser/multi-cycle layouts.':
        'Förvrängd nycel optimeras med Simulated Annealing eller Brute Force med nativa förvrängda beräkningar. Annealing provar olika avfyrningsordningar mellan körningarna, så den visar en delmängd av de optimala layouterna. Branch-and-Bound (Exact) är inte tillgänglig för förvrängd nycel ännu. Karmosin ger dessutom fler svampar i de flesta layouter med flera automater eller cykler.',
    'Light uses fast uncorrelated math; slightly less accurate when dispensers overlap.':
        'Light använder snabb okorrelerad matematik; något mindre noggrann när automater överlappar.',
    'Light uses fast uncorrelated math; slightly less accurate when dispensers overlap. Brute Force evaluates every layout and firing order.':
        'Light använder snabb okorrelerad matematik; något mindre noggrann när automater överlappar. Brute Force utvärderar varje layout och avfyrningsordning.',
    'Kirkwood uses multi-dispenser overlap correlations accurately.':
        'Kirkwood använder överlappskorrelationer mellan flera automater korrekt.',
    'Kirkwood uses multi-dispenser overlap correlations accurately. Brute Force evaluates every layout and firing order.':
        'Kirkwood använder överlappskorrelationer mellan flera automater korrekt. Brute Force utvärderar varje layout och avfyrningsordning.',
    'Exact Tracking works out all correlation sets (can be very slow).':
        'Exact Tracking räknar ut alla korrelationsmängder (kan ta mycket lång tid).',
    'Exact Tracking works out all correlation sets (can be very slow). Brute Force evaluates every layout and firing order.':
        'Exact Tracking räknar ut alla korrelationsmängder (kan ta mycket lång tid). Brute Force utvärderar varje layout och avfyrningsordning.',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson).':
        'Light använder nativa förvrängda beräkningar (det tar bara lite längre tid än med karmosin).',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson). Brute Force evaluates every layout and firing order.':
        'Light använder nativa förvrängda beräkningar (det tar bara lite längre tid än med karmosin). Brute Force utvärderar varje layout och avfyrningsordning.',
    'Light model is faster but slightly less accurate when dispensers overlap.':
        'Light-modellen är snabbare men något mindre noggrann när automater överlappar.',
    'Kirkwood deals with multi-dispenser correlations accurately.':
        'Kirkwood hanterar korrelationer mellan flera automater korrekt.',
    'Branch-and-Bound does not support blocked blocks yet, nor does this foliage model; switch Optimiser to Brute Force or Simulated Annealing and Foliage Model to Light.':
        'Varken Branch-and-Bound eller den här Foliage-modellen stöder blockerade block ännu; byt Optimerare till Brute Force eller Simulated Annealing och Foliage-modell till Light.',
    'Kirkwood does not support blocked blocks yet; switch Foliage Model to Light.':
        'Kirkwood stöder inte blockerade block ännu; byt Foliage-modell till Light.',
    'Exact Tracking does not support blocked blocks yet; switch Foliage Model to Light.':
        'Exact Tracking stöder inte blockerade block ännu; byt Foliage-modell till Light.',
    'Exact Tracking does not support blocked blocks or cleared dispensers yet; switch Foliage Model to Light.':
        'Exact Tracking stöder inte blockerade block eller rensade automater ännu; byt Foliage-modell till Light.',
    'Light model is faster but slightly less accurate when dispensers overlap. Brute Force evaluates every layout and firing order.':
        'Light-modellen är snabbare men något mindre noggrann när automater överlappar. Brute Force utvärderar varje layout och avfyrningsordning.',
    'Kirkwood deals with multi-dispenser correlations accurately. Brute Force evaluates every layout and firing order.':
        'Kirkwood hanterar korrelationer mellan flera automater korrekt. Brute Force utvärderar varje layout och avfyrningsordning.',
    'Playerful Core Tools':
        'Verktyg för kärnor med spelare',
    'Dual Core Tools':
        'Verktyg för dubbelkärnor',
    'Ncore VUNTF Tools':
        'Verktyg för Ncore VUNTF',
    'Coming soon!':
        'Kommer snart!',
    'Created by ncolyer 2023':
        'Skapad av ncolyer 2023',
    'Fit':
        'Anpassa',
    'Left':
        'Vänster',
    'Right':
        'Höger',
    'Rates if growth dispenser triggers first':
        'Produktion om tillväxtautomaten utlöses först',
    'Fungi grown/h:':
        'Odlade svampar/h:',
    'Clipboard does not contain a valid YAML layout.':
        'Urklipp innehåller ingen giltig YAML-layout.',
    '~0s left':
        '~0 s kvar',
    '≥ 50 hours left (too long!!)':
        '≥ 50 timmar kvar (för lång tid!!)',
    'estimating...':
        'uppskattar...',
    'Branch-and-Bound finds the guaranteed best layout by searching with Kirkwood and checking top layouts with Exact Tracking (2^N, Very Slow).':
        'Branch-and-Bound hittar den garanterat bästa layouten genom att söka med Kirkwood och kontrollera de bästa layouterna med Exact Tracking (2^N, mycket långsam).',
    'Searches with Kirkwood, then checks top layouts with Exact Tracking (2^N, Very Slow).':
        'Söker med Kirkwood och kontrollerar sedan de bästa layouterna med Exact Tracking (2^N, mycket långsam).',
    'Starting Branch-and-Bound (Exact)...':
        'Startar Branch-and-Bound (Exact)...',
    'Using native Warped evaluation • Starting Branch-and-Bound (Exact)...':
        'Använder nativ förvrängd utvärdering • Startar Branch-and-Bound (Exact)...',
    'Crimson Fungi Produced':
        'Producerade karmosinsvampar',
    'Warped Fungi Produced':
        'Producerade förvrängda svampar',
    'Huge Fungus Wart Blocks Heatmap Preview':
        'Värmekarta för vårtblock i Huge Fungus (förhandsvisning)',
    'Huge Fungus Shroomlights Heatmap Preview':
        'Värmekarta för svampljus i Huge Fungus (förhandsvisning)',
    'Huge Fungus Stems Heatmap Preview':
        'Värmekarta för stamblock i Huge Fungus (förhandsvisning)',
    'Huge Fungus All Foliage Heatmap Preview':
        'Värmekarta för all Foliage i Huge Fungus (förhandsvisning)',
    'Branch-and-Bound finds the guaranteed best layout using Light math (fast; slightly less accurate when dispensers overlap). Optimises using Crimson calculations.':
        'Branch-and-Bound hittar den garanterat bästa layouten med Light-matematik (snabb; något mindre noggrann när automater överlappar). Optimerar med karmosinberäkningar.',
    'Branch-and-Bound finds the guaranteed best layout using the Kirkwood model. Optimises using Crimson calculations.':
        'Branch-and-Bound hittar den garanterat bästa layouten med Kirkwood-modellen. Optimerar med karmosinberäkningar.',
    'Branch-and-Bound finds the guaranteed best layout by searching with Kirkwood and checking top layouts with Exact Tracking (2^N, Very Slow). Optimises using Crimson calculations.':
        'Branch-and-Bound hittar den garanterat bästa layouten genom att söka med Kirkwood och kontrollera de bästa layouterna med Exact Tracking (2^N, mycket långsam). Optimerar med karmosinberäkningar.',
    'Optimises using Crimson calculations. Uses Light search (fast; slightly less accurate when dispensers overlap).':
        'Optimerar med karmosinberäkningar. Använder Light-sökning (snabb; något mindre noggrann när automater överlappar).',
    'Optimises using Crimson calculations. Verifies top layouts with Exact Tracking (2^N, Very Slow).':
        'Optimerar med karmosinberäkningar. Verifierar de bästa layouterna med Exact Tracking (2^N, mycket långsam).',
}

TEMPLATES: dict[str, str] = {
    "Each playerless nether tree farm core uses a platform of nylium with 1 or more dispensers.\n\n1. Set Length, Width, and Cycles using the - / + buttons or text boxes.\n2. Left-click tiles to place dispensers (in firing order) and check live outputs on the right. Click a placed dispenser's bottom-right order number to swap firing order.\n3. Choose Foliage Model ({}, {}, or {}) and Optimiser Mode (Branch-and-Bound (Exact), Simulated Annealing, or Brute Force) before clicking Optimise.\n4. Use Pause / Resume or Cancel while optimising, and adjust View -> Decimal Places (1-5) at any time.":
        'Varje spelarlös kärna i en Netherträdfarm använder en plattform av nycel med 1 eller flera automater.\n\n1. Ställ in Längd, Bredd och Cykler med knapparna - / + eller textrutorna.\n2. Vänsterklicka på rutor för att placera automater (i avfyrningsordning) och se resultaten direkt till höger. Klicka på ordningsnumret nere till höger på en placerad automat för att byta avfyrningsordning.\n3. Välj Foliage-modell ({}, {} eller {}) och Optimeringsläge (Branch-and-Bound (Exact), Simulated Annealing eller Brute Force) innan du klickar på Optimera.\n4. Använd Pausa / Fortsätt eller Avbryt under optimeringen, och ändra Visa -> Decimaler (1-5) när du vill.',
    'Background Optimisation Complete — {}':
        'Optimeringen i bakgrunden är klar — {}',
    'Background Optimisation Paused — {}':
        'Optimeringen i bakgrunden är pausad — {}',
    'Background Optimisation {} — {}':
        'Optimering i bakgrunden {} — {}',
    'Optimising in Background — {}':
        'Optimerar i bakgrunden — {}',
    'Could not open {}:\n{}':
        'Kunde inte öppna {}:\n{}',
    'Version:{}':
        'Version:{}',
    'Version: {}':
        'Version: {}',
    'Schematic: {}':
        'Schematic: {}',
    'Analysing: {}':
        'Analyserar: {}',
    'Could not analyse the selected schematic:\n{}':
        'Kunde inte analysera vald Schematic:\n{}',
    'Could not calculate rates:\n{}':
        'Kunde inte beräkna produktionen:\n{}',
    'Stems per Cycle: {}\nStem Efficiency: {}%':
        'Stamblock per cykel: {}\nStameffektivitet: {} %',
    'layers 1-{}':
        'lager 1-{}',
    'Please enter whole numbers between 1 and {}.':
        'Ange heltal mellan 1 och {}.',
    'Please enter whole numbers between 1 and {} for layer bounds.':
        'Ange heltal mellan 1 och {} för lagergränserna.',
    'Active range: {}–{} (efficient ◀ ▶ max fungi)':
        'Aktivt intervall: {}–{} (effektivt ◀ ▶ flest svampar)',
    'Active threshold: ~{} (efficient ◀ ▶ max fungi)':
        'Aktivt tröskelvärde: ~{} (effektivt ◀ ▶ flest svampar)',
    'An error occurred:\n{}':
        'Ett fel uppstod:\n{}',
    'An optimisation is already running ({}).\n\nOnly one optimisation runs at a time so CPU cores and progress tracking stay fast and uncluttered.\nPause, cancel, or wait for the active optimisation to finish first.':
        'En optimering körs redan ({}).\n\nBara en optimering körs åt gången så att processorkärnorna och förloppsvisningen förblir snabba och överskådliga.\nPausa eller avbryt den aktiva optimeringen, eller vänta tills den är klar.',
    'Cancelled after {} {} — applied best found ({}){}':
        'Avbröts efter {} {} — bästa funna tillämpades ({}){}',
    'Could not copy layout to clipboard:\n{}':
        'Kunde inte kopiera layouten till urklipp:\n{}',
    'Could not load layout:\n{}':
        'Kunde inte läsa in layouten:\n{}',
    'Could not parse clipboard YAML:\n{}':
        'Kunde inte tolka YAML från urklipp:\n{}',
    'Could not save layout:\n{}':
        'Kunde inte spara layouten:\n{}',
    'Exported layout to {}':
        'Layouten exporterades till {}',
    'Imported layout: {}':
        'Importerad layout: {}',
    'Feasible ({} canonical {}).':
        'Genomförbart ({} kanoniska {}).',
    'Foliage at ({}, {})':
        'Foliage vid ({}, {})',
    '{} Fungi at ({}, {})':
        '{}-svampar vid ({}, {})',
    '{} Fungi Produced':
        'Producerade {}-svampar',
    '  • {} Fungi':
        '  • {}-svampar',
    'Foliage Model: {}':
        'Foliage-modell: {}',
    'Native Warped ({})':
        'Nativ förvrängd ({})',
    'Light ({})':
        'Light ({})',
    'Kirkwood ({})':
        'Kirkwood ({})',
    'Exact Tracking ({})':
        'Exact Tracking ({})',
    '{} (it just takes a bit longer versus Crimson)':
        '{} (det tar bara lite längre tid än med karmosin)',
    'Page {} / {} (#{}–#{} of {})':
        'Sida {} / {} (#{}–#{} av {})',
    'Position {}{}{}  •  {} {}':
        'Position {}{}{}  •  {} {}',
    'Simulated Annealing runs timed cooling for {}.':
        'Simulated Annealing kör tidsstyrd avkylning i {}.',
    'Simulated Annealing runs timed cooling for {} (recommended).':
        'Simulated Annealing kör tidsstyrd avkylning i {} (rekommenderas).',
    '{}\n\nRun Simulated Annealing for {} instead?':
        '{}\n\nVill du köra Simulated Annealing i {} i stället?',
    '{}Starting Branch-and-Bound (Exact)...':
        '{}Startar Branch-and-Bound (Exact)...',
    '{}Starting Simulated Annealing ({})...':
        '{}Startar Simulated Annealing ({})...',
    '{}x{} {} platform  •  {} {}  •  {} {}  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter':
        '{}x{} {}-plattform  •  {} {}  •  {} {}  •  Grupperat efter position  •  Inga / gemensamma nummer och gröna pilar = ordningen spelar ingen roll',
    '{}Checked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}':
        '{}Kontrollerat {} / ~{} layouter ({} %)  •  {} har gått, {}  •  Bäst: {}',
    '{} complete: {} {} checked, best {}{}':
        '{} klar: {} {} kontrollerade, bäst {}{}',
    '{} Unique Optimal Layout{}{}{}':
        '{} unik optimal layout{}{}{}',
    ' ({} Position{})':
        ' ({} position{})',
    '  •  Optimal: {} {} Fungi':
        '  •  Optimalt: {} {}-svampar',
    'Positions ({})':
        'Positioner ({})',
    'Pos {} ({})\n{}':
        'Pos. {} ({})\n{}',
    'Pos {} ({})':
        'Pos. {} ({})',
    '#{} (Pos {})':
        '#{} (pos. {})',
    'Optimisation error: {}':
        'Optimeringsfel: {}',
    '~{}h {}m left':
        '~{} h {} min kvar',
    '~{}m {}s left':
        '~{} min {} s kvar',
    '~{}s left':
        '~{} s kvar',
    'Selected Slice X = {}':
        'Valt snitt X = {}',
    'Peak Slice X = {}':
        'Toppsnitt X = {}',
    'Centre Slice X = {}':
        'Mittsnitt X = {}',
    'Expected Total: {} / run':
        'Väntat totalt: {} / körning',
    'Generated: {}  ({} @ {}% Blast Eff.)':
        'Genererat: {}  ({} vid {} % Blast-eff.)',
    '3D Sliced Heatmap ({})  •  Drag to Rotate':
        'Snittad 3D-värmekarta ({})  •  Dra för att rotera',
    'Top-Down Column Yield  •  Max Col: {}':
        'Kolumnutbyte ovanifrån  •  Maxkolumn: {}',
    'Peak Y={} ({})':
        'Topp Y={} ({})',
    'Height Profile Y (1-27)  •  {}':
        'Höjdprofil Y (1-27)  •  {}',
    'Huge Fungus {} Heatmap Preview':
        'Värmekarta för {} i Huge Fungus (förhandsvisning)',
    '{}x{} {} Platform  •  {} {}  •  {} {}  •  Model: {}{}  •  {}  •  Peak Cell: {}%':
        '{}x{} {}-plattform  •  {} {}  •  {} {}  •  Modell: {}{}  •  {}  •  Toppcell: {} %',
    'Category: {}':
        'Kategori: {}',
    'Chart {} / {}':
        'Diagram {} / {}',
    '{} / {} charts':
        '{} / {} diagram',
    'Fit ({}%)':
        'Anpassa ({} %)',
    '{} × {} px':
        '{} × {} px',
    'Chart Viewer — {}':
        'Diagramvisare — {}',
    "Each playerless nether tree farm core uses a platform of nylium with 1 or more dispensers.\n\n1. Set Length, Width, and Cycles using the - / + buttons or text boxes.\n2. Left-click tiles to place dispensers (in firing order) and check live outputs on the right. Click a placed dispenser's bottom-right order number to swap firing order.\n3. Choose Foliage Model ({}, {}, or {}) and Optimiser Mode (Branch-and-Bound (Exact) or Simulated Annealing) before clicking Optimise.\n4. Use Pause / Resume or Cancel while optimising, and adjust View -> Decimal Places (1-5) at any time.":
        'Varje spelarlös kärna i en Netherträdfarm använder en plattform av nycel med 1 eller flera automater.\n\n1. Ställ in Längd, Bredd och Cykler med knapparna - / + eller textrutorna.\n2. Vänsterklicka på rutor för att placera automater (i avfyrningsordning) och se resultaten direkt till höger. Klicka på ordningsnumret nere till höger på en placerad automat för att byta avfyrningsordning.\n3. Välj Foliage-modell ({}, {} eller {}) och Optimeringsläge (Branch-and-Bound (Exact) eller Simulated Annealing) innan du klickar på Optimera.\n4. Använd Pausa / Fortsätt eller Avbryt under optimeringen, och ändra Visa -> Decimaler (1-5) när du vill.',
    'Created: May 11, 2023\n{}\nMade by: ncolyer':
        'Skapad: 11 maj 2023\n{}\nSkapad av: ncolyer',
    'Bone Meal (WB ÷ {}) / Fungus':
        'Benmjöl (WB ÷ {}) / svamp',
    'Restrict optimal layouts to meet a bone meal self-sustainability threshold.\nDouble-click the slider to reset to {}.':
        'Begränsar de optimala layouterna till sådana som når ett tröskelvärde för självförsörjning med benmjöl.\nDubbelklicka på reglaget för att återställa till {}.',
    'Bone meal spent by the nylium dispensers that creates the fungi.\nFactors in {}% of bone meal retrieved from composting excess foliage.':
        'Benmjöl som går åt i nycelautomaterna som skapar svamparna.\nRäknar med att {} % av benmjölet återvinns genom kompostering av överflödig Foliage.',
    'Branch-and-Bound finds the guaranteed best layout by searching with Kirkwood and checking top layouts with {}.':
        'Branch-and-Bound hittar den garanterat bästa layouten genom att söka med Kirkwood och kontrollera de bästa layouterna med {}.',
    'Searches with Kirkwood, then checks top layouts with {}.':
        'Söker med Kirkwood och kontrollerar sedan de bästa layouterna med {}.',
    ' Verifies top layouts with {}.':
        ' Verifierar de bästa layouterna med {}.',
    'Exact Tracking calculation is slow ({}) for this overlap size.':
        'Exact Tracking-beräkningen är långsam ({}) för den här överlappsstorleken.',
    'Estimated optimisation time for current layout: {}':
        'Beräknad optimeringstid för aktuell layout: {}',
    'Estimated optimisation time for current layout: {} (will take a while)':
        'Beräknad optimeringstid för aktuell layout: {} (tar ett tag)',
    'Optimisation complete: found 1 optimal layout.':
        'Optimeringen är klar: hittade 1 optimal layout.',
    'Heatmap preview saved to:\n{}':
        'Förhandsbilden av värmekartan sparades till:\n{}',
    'Could not save preview image:\n{}':
        'Kunde inte spara förhandsbilden:\n{}',
    'Could not render heatmap preview:\n{}':
        'Kunde inte rita förhandsvisningen av värmekartan:\n{}',
    'Heatmaps successfully exported to:\n{}':
        'Värmekartorna exporterades till:\n{}',
    'Could not open chart image:\n{}':
        'Kunde inte öppna diagrambilden:\n{}',
    'Could not open in system viewer:\n{}':
        'Kunde inte öppna i systemets bildvisare:\n{}',
    'Could not save chart copy:\n{}':
        'Kunde inte spara en kopia av diagrammet:\n{}',
    '1+2*{} = {}-Dimensional (projected down) plot<br>for total desired {} fungi for {} dispensers':
        '1+2*{} = {}-dimensionellt (nedprojicerat) diagram<br>för totalt antal önskade {}-svampar för {} automater',
    'x-coords for {} dispensers':
        'x-koordinater för {} automater',
    'z-coords for {} dispensers':
        'z-koordinater för {} automater',
    '{} Weighted Total':
        'Viktad summa för {}',
    'Background Optimisation Cancelled — {}':
        'Optimeringen i bakgrunden avbröts — {}',
    'Background Optimisation Error — {}':
        'Fel i optimeringen i bakgrunden — {}',
    '{} (Z × Y)  •  Sum: {}':
        '{} (Z × Y)  •  Summa: {}',
    'X = {} (Platform)':
        'X = {} (plattform)',
    'X = {} (Overhang)':
        'X = {} (överhäng)',
    'Elapsed time: {} seconds':
        'Förfluten tid: {} sekunder',
    'Heatmap data calculated and output to excel file in {} seconds':
        'Värmekartedata beräknades och skrevs till en Excel-fil på {} sekunder',
    'Error occurred whilst exporting heatmaps: {}':
        'Ett fel uppstod vid export av värmekartor: {}',
    'Invalid schematic dimensions {}x{}x{} (X x Y x Z): expected {}x{}x{} (above nylium) or {}x{}x{} (including center nylium at base).':
        'Ogiltiga Schematic-mått {}x{}x{} (X x Y x Z): förväntat {}x{}x{} (ovanför nycel) eller {}x{}x{} (med nycel i mitten av basen).',
    'Optimised in {} s over {} iterations ({} restarts)':
        'Optimerat på {} s under {} iterationer ({} omstarter)',
    '~{} min':
        '~{} min',
    '~{} days':
        '~{} dagar',
    'Crimson Fungi at ({}, {})':
        'Karmosinsvampar vid ({}, {})',
    'Warped Fungi at ({}, {})':
        'Förvrängda svampar vid ({}, {})',
    'Feasible ({} canonical subset).':
        'Genomförbart ({} kanonisk delmängd).',
    'Feasible ({} canonical subsets).':
        'Genomförbart ({} kanoniska delmängder).',
    'Cancelled after {} positions — applied best found ({})':
        'Avbröts efter {} positioner — bästa funna tillämpades ({})',
    'Cancelled after {} positions — applied best found ({}) (Crimson objective used; Warped metrics shown)':
        'Avbröts efter {} positioner — bästa funna tillämpades ({}) (karmosin används som mål; värden för förvrängd nycel visas)',
    'BnB complete: {} positions checked, best {}':
        'BnB klar: {} positioner kontrollerade, bäst {}',
    'BnB complete: {} positions checked, best {} (Crimson objective used; Warped metrics shown)':
        'BnB klar: {} positioner kontrollerade, bäst {} (karmosin används som mål; värden för förvrängd nycel visas)',
    'Annealing complete: {} positions checked, best {}':
        'Annealing klar: {} positioner kontrollerade, bäst {}',
    'Annealing complete: {} positions checked, best {} (Crimson objective used; Warped metrics shown)':
        'Annealing klar: {} positioner kontrollerade, bäst {} (karmosin används som mål; värden för förvrängd nycel visas)',
    'Cancelled after {} layouts — applied best found ({})':
        'Avbröts efter {} layouter — bästa funna tillämpades ({})',
    'Cancelled after {} layouts — applied best found ({}) (Crimson objective used; Warped metrics shown)':
        'Avbröts efter {} layouter — bästa funna tillämpades ({}) (karmosin används som mål; värden för förvrängd nycel visas)',
    'BnB complete: {} layouts checked, best {}':
        'BnB klar: {} layouter kontrollerade, bäst {}',
    'BnB complete: {} layouts checked, best {} (Crimson objective used; Warped metrics shown)':
        'BnB klar: {} layouter kontrollerade, bäst {} (karmosin används som mål; värden för förvrängd nycel visas)',
    'Annealing complete: {} layouts checked, best {}':
        'Annealing klar: {} layouter kontrollerade, bäst {}',
    'Annealing complete: {} layouts checked, best {} (Crimson objective used; Warped metrics shown)':
        'Annealing klar: {} layouter kontrollerade, bäst {} (karmosin används som mål; värden för förvrängd nycel visas)',
    '{}\nChecked {} / {} positions ({}%)  •  {} elapsed, {}  •  Pruned: {}  •  Best: {}': '{}\nKontrollerat {} / {} positioner ({} %)  •  {} har gått, {}  •  Beskurna: {}  •  Bäst: {}',
    'Checked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}':
        'Kontrollerat {} / ~{} layouter ({} %)  •  {} har gått, {}  •  Bäst: {}',
    '{}\nChecked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': '{}\nKontrollerat {} / ~{} layouter ({} %)  •  {} har gått, {}  •  Bäst: {}',
    'Paused • {}\nChecked {} / {} positions ({}%)  •  {} elapsed, {}  •  Pruned: {}  •  Best: {}': 'Pausad • {}\nKontrollerat {} / {} positioner ({} %)  •  {} har gått, {}  •  Beskurna: {}  •  Bäst: {}',
    'Paused • Checked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}':
        'Pausad • Kontrollerat {} / ~{} layouter ({} %)  •  {} har gått, {}  •  Bäst: {}',
    'Paused • {}\nChecked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': 'Pausad • {}\nKontrollerat {} / ~{} layouter ({} %)  •  {} har gått, {}  •  Bäst: {}',
    'Starting Simulated Annealing ({})...':
        'Startar Simulated Annealing ({})...',
    'Using native Warped evaluation • Starting Simulated Annealing ({})...':
        'Använder nativ förvrängd utvärdering • Startar Simulated Annealing ({})...',
    '{}x{} Crimson Platform  •  {} Dispenser  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%':
        '{}x{} karmosinplattform  •  {} automat  •  {} cykel  •  Modell: {}{}  •  {}  •  Toppcell: {} %',
    '{}x{} Crimson Platform  •  {} Dispenser  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%':
        '{}x{} karmosinplattform  •  {} automat  •  {} cykler  •  Modell: {}{}  •  {}  •  Toppcell: {} %',
    '{}x{} Crimson Platform  •  {} Dispensers  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%':
        '{}x{} karmosinplattform  •  {} automater  •  {} cykel  •  Modell: {}{}  •  {}  •  Toppcell: {} %',
    '{}x{} Crimson Platform  •  {} Dispensers  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%':
        '{}x{} karmosinplattform  •  {} automater  •  {} cykler  •  Modell: {}{}  •  {}  •  Toppcell: {} %',
    '{}x{} Warped Platform  •  {} Dispenser  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%':
        '{}x{} förvrängd plattform  •  {} automat  •  {} cykel  •  Modell: {}{}  •  {}  •  Toppcell: {} %',
    '{}x{} Warped Platform  •  {} Dispenser  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%':
        '{}x{} förvrängd plattform  •  {} automat  •  {} cykler  •  Modell: {}{}  •  {}  •  Toppcell: {} %',
    '{}x{} Warped Platform  •  {} Dispensers  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%':
        '{}x{} förvrängd plattform  •  {} automater  •  {} cykel  •  Modell: {}{}  •  {}  •  Toppcell: {} %',
    '{}x{} Warped Platform  •  {} Dispensers  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%':
        '{}x{} förvrängd plattform  •  {} automater  •  {} cykler  •  Modell: {}{}  •  {}  •  Toppcell: {} %',
    '{}x{} Crimson platform  •  {} dispenser  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter':
        '{}x{} karmosinplattform  •  {} automat  •  {} cykel  •  Grupperat efter position  •  Inga / gemensamma nummer och gröna pilar = ordningen spelar ingen roll',
    '{}x{} Crimson platform  •  {} dispenser  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter':
        '{}x{} karmosinplattform  •  {} automat  •  {} cykler  •  Grupperat efter position  •  Inga / gemensamma nummer och gröna pilar = ordningen spelar ingen roll',
    '{}x{} Crimson platform  •  {} dispensers  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter':
        '{}x{} karmosinplattform  •  {} automater  •  {} cykel  •  Grupperat efter position  •  Inga / gemensamma nummer och gröna pilar = ordningen spelar ingen roll',
    '{}x{} Crimson platform  •  {} dispensers  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter':
        '{}x{} karmosinplattform  •  {} automater  •  {} cykler  •  Grupperat efter position  •  Inga / gemensamma nummer och gröna pilar = ordningen spelar ingen roll',
    '{}x{} Warped platform  •  {} dispenser  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter':
        '{}x{} förvrängd plattform  •  {} automat  •  {} cykel  •  Grupperat efter position  •  Inga / gemensamma nummer och gröna pilar = ordningen spelar ingen roll',
    '{}x{} Warped platform  •  {} dispenser  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter':
        '{}x{} förvrängd plattform  •  {} automat  •  {} cykler  •  Grupperat efter position  •  Inga / gemensamma nummer och gröna pilar = ordningen spelar ingen roll',
    '{}x{} Warped platform  •  {} dispensers  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter':
        '{}x{} förvrängd plattform  •  {} automater  •  {} cykel  •  Grupperat efter position  •  Inga / gemensamma nummer och gröna pilar = ordningen spelar ingen roll',
    '{}x{} Warped platform  •  {} dispensers  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter':
        '{}x{} förvrängd plattform  •  {} automater  •  {} cykler  •  Grupperat efter position  •  Inga / gemensamma nummer och gröna pilar = ordningen spelar ingen roll',
    '{} Unique Optimal Layout':
        '{} unik optimal layout',
    '{} Unique Optimal Layout  •  Optimal: {} Crimson Fungi':
        '{} unik optimal layout  •  Optimalt: {} karmosinsvampar',
    '{} Unique Optimal Layout  •  Optimal: {} Warped Fungi':
        '{} unik optimal layout  •  Optimalt: {} förvrängda svampar',
    '{} Unique Optimal Layout ({} Position)':
        '{} unik optimal layout ({} position)',
    '{} Unique Optimal Layout ({} Position)  •  Optimal: {} Crimson Fungi':
        '{} unik optimal layout ({} position)  •  Optimalt: {} karmosinsvampar',
    '{} Unique Optimal Layout ({} Position)  •  Optimal: {} Warped Fungi':
        '{} unik optimal layout ({} position)  •  Optimalt: {} förvrängda svampar',
    '{} Unique Optimal Layout ({} Positions)':
        '{} unik optimal layout ({} positioner)',
    '{} Unique Optimal Layout ({} Positions)  •  Optimal: {} Crimson Fungi':
        '{} unik optimal layout ({} positioner)  •  Optimalt: {} karmosinsvampar',
    '{} Unique Optimal Layout ({} Positions)  •  Optimal: {} Warped Fungi':
        '{} unik optimal layout ({} positioner)  •  Optimalt: {} förvrängda svampar',
    '{} Unique Optimal Layouts':
        '{} unika optimala layouter',
    '{} Unique Optimal Layouts  •  Optimal: {} Crimson Fungi':
        '{} unika optimala layouter  •  Optimalt: {} karmosinsvampar',
    '{} Unique Optimal Layouts  •  Optimal: {} Warped Fungi':
        '{} unika optimala layouter  •  Optimalt: {} förvrängda svampar',
    '{} Unique Optimal Layouts ({} Position)':
        '{} unika optimala layouter ({} position)',
    '{} Unique Optimal Layouts ({} Position)  •  Optimal: {} Crimson Fungi':
        '{} unika optimala layouter ({} position)  •  Optimalt: {} karmosinsvampar',
    '{} Unique Optimal Layouts ({} Position)  •  Optimal: {} Warped Fungi':
        '{} unika optimala layouter ({} position)  •  Optimalt: {} förvrängda svampar',
    '{} Unique Optimal Layouts ({} Positions)':
        '{} unika optimala layouter ({} positioner)',
    '{} Unique Optimal Layouts ({} Positions)  •  Optimal: {} Crimson Fungi':
        '{} unika optimala layouter ({} positioner)  •  Optimalt: {} karmosinsvampar',
    '{} Unique Optimal Layouts ({} Positions)  •  Optimal: {} Warped Fungi':
        '{} unika optimala layouter ({} positioner)  •  Optimalt: {} förvrängda svampar',
    'Position {}  •  {} layout':
        'Position {}  •  {} layout',
    'Position {}  •  {} firing-order layouts':
        'Position {}  •  {} varianter av avfyrningsordningen',
    'Position {}  •  {}  •  {} layout':
        'Position {}  •  {}  •  {} layout',
    'Position {}  •  {}  •  {} firing-order layouts':
        'Position {}  •  {}  •  {} varianter av avfyrningsordningen',
    'Position {} (cont.)  •  {} layout':
        'Position {} (forts.)  •  {} layout',
    'Position {} (cont.)  •  {} firing-order layouts':
        'Position {} (forts.)  •  {} varianter av avfyrningsordningen',
    'Position {} (cont.)  •  {}  •  {} layout':
        'Position {} (forts.)  •  {}  •  {} layout',
    'Position {} (cont.)  •  {}  •  {} firing-order layouts':
        'Position {} (forts.)  •  {}  •  {} varianter av avfyrningsordningen',
    'Optimises using Crimson calculations. Verifies top layouts with {}.':
        'Optimerar med karmosinberäkningar. Verifierar de bästa layouterna med {}.',
}

TRANSLATIONS.update({
    'Branch-and-Bound (Exact) does not support blocked blocks; please use Brute Force or Simulated Annealing.': 'Branch-and-Bound (Exact) stöder inte blockerade block; använd Brute Force eller Simulated Annealing.',
    'Light model is faster but slightly less accurate when dispensers overlap. Cleared dispensers only apply on 2+ cycles.': 'Light-modellen är snabbare men något mindre noggrann när automater överlappar. Rensade automater gäller bara vid 2+ cykler.',
    'Light model is faster but slightly less accurate when dispensers overlap. Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'Light-modellen är snabbare men något mindre noggrann när automater överlappar. Brute Force utvärderar varje layout och avfyrningsordning. Rensade automater gäller bara vid 2+ cykler.',
    'Kirkwood deals with multi-dispenser correlations accurately. Cleared dispensers only apply on 2+ cycles.': 'Kirkwood hanterar korrelationer mellan flera automater korrekt. Rensade automater gäller bara vid 2+ cykler.',
    'Kirkwood deals with multi-dispenser correlations accurately. Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'Kirkwood hanterar korrelationer mellan flera automater korrekt. Brute Force utvärderar varje layout och avfyrningsordning. Rensade automater gäller bara vid 2+ cykler.',
    'Exact Tracking works out all correlation sets (can be very slow). Cleared dispensers only apply on 2+ cycles.': 'Exact Tracking räknar ut alla korrelationsmängder (kan ta mycket lång tid). Rensade automater gäller bara vid 2+ cykler.',
    'Exact Tracking works out all correlation sets (can be very slow). Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'Exact Tracking räknar ut alla korrelationsmängder (kan ta mycket lång tid). Brute Force utvärderar varje layout och avfyrningsordning. Rensade automater gäller bara vid 2+ cykler.',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson). Cleared dispensers only apply on 2+ cycles.': 'Light använder nativa förvrängda beräkningar (det tar bara lite längre tid än med karmosin). Rensade automater gäller bara vid 2+ cykler.',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson). Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'Light använder nativa förvrängda beräkningar (det tar bara lite längre tid än med karmosin). Brute Force utvärderar varje layout och avfyrningsordning. Rensade automater gäller bara vid 2+ cykler.',
})

TEMPLATES.update({
    'Brute Force complete: {} layouts checked, best {}': 'Brute Force klar: {} layouter kontrollerade, bäst {}',
})

TRANSLATIONS.update({
    'Export Schematic...': 'Exportera Schematic...',
    'Export Schematic': 'Exportera Schematic',
    'Place at least one dispenser first.': 'Placera minst en automat först.',
})

TEMPLATES.update({
    'Exported schematic to {}': 'Exporterade Schematic till {}',
    'Could not save schematic:\n{}': 'Kunde inte spara Schematic:\n{}',
})

TRANSLATIONS.update({
    'Download': 'Ladda ner',
})

TEMPLATES.update({
    'Simulated Annealing runs timed cooling for {} (recommended: {}).': 'Simulated Annealing kör tidsstyrd avkylning i {} (rekommenderat: {}).',
    'Stemlight {} is available!': 'Stemlight {} finns att hämta!',
})

TRANSLATIONS.update({
    'Update available': 'Uppdatering finns',
    'Not now': 'Inte nu',
})

TEMPLATES.update({
    'You now have {}.': 'Du har nu {}.',
})

TRANSLATIONS.update({
    'Update Now': 'Uppdatera nu',
    'Skip this version': 'Hoppa över versionen',
})

TRANSLATIONS.update({
    'Coming soon™!': 'Kommer snart™!',
})

TRANSLATIONS.update({
    'Annealing complete — checking for other optimal layouts...': 'Annealing är klar — söker efter andra optimala layouter...',
})

TEMPLATES.update({
    'Search finished: {} unique optimal layout found.': 'Sökningen är klar: {} unik optimal layout hittades.',
    'Search finished: {} unique optimal layouts found.': 'Sökningen är klar: {} unika optimala layouter hittades.',
    'Searching for other optimal layouts ({}%): {} checked • {} unique layout found': 'Söker efter andra optimala layouter ({} %): {} kontrollerade • {} unik layout hittad',
    'Searching for other optimal layouts ({}%): {} checked • {} unique layouts found': 'Söker efter andra optimala layouter ({} %): {} kontrollerade • {} unika layouter hittade',
})

TRANSLATIONS.update({
    's': 's',
    'min': 'min',
    'hr': 'tim',
})

TRANSLATIONS.update({
    'Copy': 'Kopiera',
    'Copy All': 'Kopiera allt',
})

TRANSLATIONS.update({
    'Live': 'Live',
    'Live Search': 'Livesökning',
    'Trying now': 'Testas nu',
    'Best so far': 'Bäst hittills',
    'Score over time': 'Resultat över tid',
    'Past bests': 'Tidigare bästa',
    'Searching': 'Söker',
    'Finished': 'Klar',
    'Following search': 'Följer sökning',
    'Waiting for the first layout...': 'Väntar på den första layouten...',
    "Skipped: these positions can't beat the best": 'Hoppades över: de här positionerna kan inte slå den bästa',
    'Matches the best': 'Lika bra som den bästa',
    'behind the best': 'efter den bästa',
    'compared with your starting layout': 'jämfört med din startlayout',
    'your starting layout': 'din startlayout',
})

TRANSLATIONS.update({
    'Only layouts costing less bone meal per fungus than this can be the best:': 'Bara layouter som kostar mindre benmjöl per svamp än detta kan bli bäst:',
    'Bone meal per fungus:': 'Benmjöl per svamp:',
    'More fungi than the best, but over the bone meal limit': 'Fler svampar än den bästa, men över benmjölsgränsen',
    "Over the bone meal limit, so it doesn't count": 'Över benmjölsgränsen, så den räknas inte',
})

TRANSLATIONS.update({
    'Open Live View When Optimising': 'Öppna livevyn vid optimering',
    'Dots: layouts being tried': 'Punkter: layouter som testas',
    'Tried, within the limit': 'Testad, inom gränsen',
    'Tried, over the limit': 'Testad, över gränsen',
})

TRANSLATIONS.update({
    'Click Cancel again to stop (Shift+click skips this)': 'Klicka på Avbryt igen för att stoppa (Skift+klick hoppar över)',
})

TRANSLATIONS.update({
    'Brighter blocks are more likely to be filled.': 'Ljusare block fylls mer sannolikt.',
    'A blue dispenser is a cleared one: its block is emptied between cycles.': 'En blå automat är en rensad automat: dess block töms mellan cyklerna.',
    'Show all searches at once': 'Visa alla sökningar samtidigt',
})

TRANSLATIONS.update({
    'No VRM': 'Ingen VRM',
    'Not harvested': 'Skördas inte',
    'Each layer seen from above (X to the right, Z downwards), counted up from just above the nylium. The outlined centre is the trunk. Scroll, click or use the arrow keys to change layer.': 'Varje lager sett ovanifrån (X åt höger, Z nedåt), räknat uppåt från precis ovanför nyceln. Den inramade mitten är stammen. Byt lager genom att rulla, klicka eller använda piltangenterna.',
})

TEMPLATES.update({
    'Layer {} of {}': 'Lager {} av {}',
})

TRANSLATIONS.update({
    'Research': 'Forskning',
    'Starting Branch-and-Bound (Exact) on the GPU...': 'Branch-and-Bound (Exact) startar på GPU...',
    'Starting Brute Force on the GPU...': 'Brute Force startar på GPU...',
    'Using native Warped evaluation • Starting Brute Force...': 'Använder nativ förvrängd utvärdering • Startar Brute Force...',
    'Using native Warped evaluation • Starting Brute Force on the GPU...': 'Använder nativ förvrängd utvärdering • Brute Force startar på GPU...',
})

TEMPLATES.update({
    'GPU unavailable ({}), using the CPU': 'GPU inte tillgänglig ({}), använder CPU',
})

TEMPLATES.update({
    'GPU • {}\nChecked {} / {} positions ({}%)  •  {} elapsed, {}  •  Pruned: {}  •  Best: {}': 'GPU • {}\nKontrollerat {} / {} positioner ({} %)  •  {} har gått, {}  •  Beskurna: {}  •  Bäst: {}',
    'GPU • Checked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': 'GPU • Kontrollerat {} / ~{} layouter ({} %)  •  {} har gått, {}  •  Bäst: {}',
    'GPU • {}\nChecked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': 'GPU • {}\nKontrollerat {} / ~{} layouter ({} %)  •  {} har gått, {}  •  Bäst: {}',
})

TRANSLATIONS.update({
    'Optimisation complete. No other equally optimal placements were found; the best layout found has been applied on the grid.': 'Optimeringen är klar. Inga andra lika optimala placeringar hittades; den bästa funna layouten har tillämpats i rutnätet.',
})

TEMPLATES.update({
})

TRANSLATIONS.update({
    'Auto': 'Auto',
    'Slow': 'Långsam',
    'Fast': 'Snabb',
    'Rolling average': 'Glidande medelvärde',
    'Score over time trendline': 'Trendlinje för poäng över tid',
    'Roll-through speed': 'Växlingshastighet',
    'S-curve fit': 'S-kurvanpassning',
    'Log fit': 'Logaritmisk anpassning',
})

TRANSLATIONS.update({
    'Use NVIDIA GPU':
        'Använd NVIDIA-GPU',
    'Research Edition':
        'Forskningsutgåvan',
    'Use NVIDIA GPU (needs the Research Edition)':
        'Använd NVIDIA-GPU (kräver forskningsutgåvan)',
    'What Does the GPU Do?':
        'Vad gör GPU:n?',
    "Optimise looks for the dispenser positions and firing order that grow the most fungi. Even a small platform has millions of possible layouts, and each has to be worked out separately.\n\nNormally your processor (CPU) does this on a handful of cores. A graphics card (GPU) has thousands of small cores that can do the same sum on many layouts at once, so the Research Edition can hand it that part of the work.\n\nThe GPU scores every firing order for a large batch of dispenser positions together, using fast, slightly rounded numbers. The CPU then works out the few best again at full precision, so you get the same answer as without the GPU, only sooner on large searches.\n\nIt is used on large searches with Branch-and-Bound (Exact) or Brute Force, with the Light or Kirkwood foliage model and 2 to 10 dispensers (on Warped nylium, Brute Force only). Blocked blocks, cleared dispensers and the model options are all supported. Exact Tracking and Simulated Annealing run on the CPU as usual.\n\nYou need an NVIDIA graphics card and the Research Edition, and can turn it on or off with Config -> Use NVIDIA GPU. If the GPU can't be used, the progress line says why for a few seconds and the search carries on with the CPU.":
        'Optimera letar efter de automatpositioner och den avfyrningsordning som får flest svampar att växa. Även en liten plattform har miljontals möjliga layouter, och var och en måste räknas ut för sig.\n\nNormalt gör processorn (CPU) det med en handfull kärnor. Ett grafikkort (GPU) har tusentals små kärnor som kan göra samma uträkning på många layouter samtidigt, så forskningsutgåvan kan lämna över den delen av arbetet till det.\n\nGPU:n poängsätter alla avfyrningsordningar för en stor sats automatpositioner på en gång, med snabba, lätt avrundade tal. Sedan räknar CPU:n om de få bästa med full precision, så du får samma svar som utan GPU:n, bara tidigare vid stora sökningar.\n\nDen används vid stora sökningar med Branch-and-Bound (Exact) eller Brute Force, med Foliage-modellen Light eller Kirkwood och 2 till 10 automater (på Warped-nylium endast Brute Force). Blockerade block, rensade automater och modellalternativen stöds alla. Exact Tracking och Simulated Annealing körs som vanligt på CPU:n.\n\nDu behöver ett NVIDIA-grafikkort och forskningsutgåvan, och kan slå på eller av det under Inställningar -> Använd NVIDIA-GPU. Om GPU:n inte kan användas visar förloppsraden varför i några sekunder och sökningen fortsätter på CPU:n.',
})

TRANSLATIONS.update({
    'Ball on a hill':
        'Kula i en backe',
    'Ball on a hill (lower is better)':
        'Kula i en backe (lägre är bättre)',
    'Hot':
        'Varmt',
    'Cold':
        'Kallt',
})

TEMPLATES.update({
    'Searching with {} optimiser ({})':
        'Söker med optimeraren {} ({})',
    'Paused: {} optimiser ({})':
        'Pausad: optimeraren {} ({})',
    'Finished: {} optimiser ({})':
        'Klar: optimeraren {} ({})',
})

TRANSLATIONS.update({
    'Left-click any tool: Open inside the main window\nMiddle-click or Ctrl+Left-click any tool: Open in a separate window\nNumber keys 1 to 6: Open that tool, or with Ctrl in a separate window\nMouse back button or Alt+Left: Return to the menu\nMouse forward button or Alt+Right: Reopen the last tool':
        'Vänsterklicka på ett verktyg: öppna i huvudfönstret\nMittenklicka eller Ctrl+vänsterklicka på ett verktyg: öppna i ett separat fönster\nSiffertangenterna 1 till 6: öppna verktyget, eller håll Ctrl för ett eget fönster\nMusens bakåtknapp eller Alt+Vänsterpil: gå tillbaka till menyn\nMusens framåtknapp eller Alt+Högerpil: öppna det senaste verktyget igen',
})

TRANSLATIONS.update({
    'A blue dispenser is a cleared one: emptied between cycles, unless a stem jams it (edge only).':
        'En blå automat är rensad: den töms mellan cykler, om inte en stam blockerar den (bara på kanten).',
    "Exact Tracking can't hold this many overlapping dispensers; switch Foliage Model to Kirkwood.":
        'Exact Tracking klarar inte så många överlappande automater; byt Foliage-modell till Kirkwood.',
    "Exact Tracking can't hold this many overlapping cleared dispensers on the edge; switch Foliage Model to Kirkwood.":
        'Exact Tracking klarar inte så många överlappande rensade automater på kanten; byt Foliage-modell till Kirkwood.',
})

TRANSLATIONS.update({
    "A piston clears the foliage off a cleared dispenser's nylium between cycles.\nOn the edge (a side touching the border), a growth dispenser fits beside it. A fungus that generates there has a 40% chance to grow, and its stem then jams the clearing piston until the core resets.\nInside the platform there's no room for one, so it never jams, but its fungi never grow.":
        'En kolv rensar nyclet vid en rensad automat mellan cyklerna.\nPå kanten (en sida mot plattformens kant) får en odlingsautomat plats bredvid. En svamp som uppstår där har 40% chans att växa, och dess stjälk blockerar då rensningskolven tills kärnan återställs.\nInne på plattformen finns ingen plats för en, så den fastnar aldrig, men dess svampar växer aldrig.',
    "This tool evaluates and optimises dispenser placement and firing order on a platform of nylium to maximise fungus production while satisfying a bone meal efficiency threshold.\n\nCleared dispensers\n\nA piston clears the foliage off a cleared dispenser's nylium between cycles, so it can produce again.\n\nOn the edge (a side touching the platform's border), a growth dispenser fits beside it. A fungus that generates there has a 40% chance to grow each cycle, and its stem then jams the clearing piston, so that dispenser produces nothing more until the core resets after the last cycle.\n\nInside the platform there's no room for a growth dispenser, so it never jams, but its fungi never grow either. Everything it produces is composted.\n\nNot modelled yet: wart blocks from grown fungi filling nearby gaps, and blocked blocks beside a cleared dispenser. On Warped nylium, cleared dispensers are emptied between cycles but the growth dispenser isn't modelled yet.":
        'Det här verktyget utvärderar och optimerar automaternas placering och avfyrningsordning på en plattform av nycel för att maximera svampproduktionen och samtidigt uppfylla ett tröskelvärde för benmjölseffektivitet.\n\nRensade automater\n\nEn kolv rensar bort Foliage från en rensad automats nycel mellan cyklerna, så att den kan producera igen.\n\nPå kanten (en sida mot plattformens kant) får en odlingsautomat plats bredvid. En svamp som uppstår där har 40% chans att växa varje cykel, och dess stjälk blockerar då rensningskolven, så den automaten producerar inget mer förrän kärnan återställs efter sista cykeln.\n\nInne på plattformen finns ingen plats för en odlingsautomat, så den fastnar aldrig, men dess svampar växer heller aldrig. Allt den producerar komposteras.\n\nÄnnu inte modellerat: netherväxtblock från uppvuxna svampar som fyller luckor i närheten, och blockerade block bredvid en rensad automat. På förvrängd nycel töms rensade automater mellan cyklerna, men odlingsautomaten är ännu inte modellerad.',
})

TRANSLATIONS.update({
    'Dispenser range:':
        'Automatintervall:',
    'to':
        'till',
    'Shift+click a dispenser: Position Locked, Fully Locked, Unlocked':
        'Skift+klick på en automat: Position låst, Helt låst, Olåst',
    'Shift+click a placed dispenser to cycle its lock:\nUnlocked: nothing is fixed.\nPosition Locked (outline padlock): the block stays put, its firing order and, when cleared dispensers are searched, its cleared state can still change.\nFully Locked (solid padlock): the block and its cleared state stay put, only its firing order can change.':
        'Skift+klick på en placerad automat byter dess lås:\nOlåst: inget är fast.\nPosition låst (kontur av hänglås): blocket ligger kvar, men avfyrningsordningen och, när rensade automater söks, dess rensade läge kan ändras.\nHelt låst (fullt hänglås): blocket och det rensade läget ligger kvar, bara avfyrningsordningen kan ändras.',
    "Search every number of dispensers from the first to the second value and keep the single best layout. Equal to the number placed means no range. It can't go below the number of locked dispensers.":
        'Söker igenom varje antal automater från det första till det andra värdet och behåller den enda bästa layouten. Lika med antalet placerade automater betyder inget intervall. Det kan inte gå under antalet låsta automater.',
    'Shift-click a placed dispenser to lock it. It goes from Unlocked to Position Locked (outline padlock) to Fully Locked (solid padlock) and back. A Position Locked dispenser stays on its block, but its firing order (and its cleared state, when cleared dispensers are searched) can still change. A Fully Locked one keeps its block and its cleared state, and only its firing order can change.':
        'Skift-klicka på en placerad automat för att låsa den. Den går från Olåst till Position låst (kontur av hänglås) till Helt låst (fullt hänglås) och tillbaka. En positionslåst automat ligger kvar på sitt block, men dess avfyrningsordning (och dess rensade läge, när rensade automater söks) kan ändras. En helt låst automat behåller sitt block och sitt rensade läge, och bara avfyrningsordningen kan ändras.',
    "Dispenser range searches every number of dispensers from the first value to the second and keeps the one best layout. It can't start below the number of locked dispensers.":
        'Automatintervallet söker igenom varje antal automater från det första till det andra värdet och behåller den enda bästa layouten. Det kan inte börja under antalet låsta automater.',
    'Cleared Dispenser':
        'Rensad automat',
    'Edge: grows fungi, can jam':
        'Kant: odlar svampar, kan fastna',
    'Its Fungi':
        'Dess svampar',
    'Counted as grown':
        'Räknas som vuxna',
    'Inside: foliage only, never jams':
        'Inne: bara Foliage, fastnar aldrig',
    'Only compost, none grown':
        'Bara kompost, inget växer',
    'Emptied between cycles':
        'Töms mellan cyklerna',
    'Growth Dispenser':
        'Tillväxtautomat',
    'Not modelled yet on Warped':
        'Ännu inte modellerad på Warped',
    "On the edge (a side touching the platform's border) a growth dispenser fits beside a cleared dispenser. A fungus that generates there has a 40% chance to grow each cycle, and its stem then jams the clearing piston until the core resets. Inside the platform there's no room for one, so it never jams, but its fungi never grow and all its foliage is composted.":
        'På kanten (en sida mot plattformens kant) får en tillväxtautomat plats bredvid en rensad automat. En svamp som genereras där har 40 % chans att växa varje cykel, och dess stam fastnar sedan i rensningskolven tills kärnan återställs. Inne på plattformen finns inte plats för en, så den fastnar aldrig, men dess svampar växer aldrig och allt Foliage komposteras.',
    'A small gold square marks a Fully Locked dispenser, an outlined one a Position Locked dispenser.':
        'En liten guldfärgad ruta markerar en helt låst automat, en med kontur en positionslåst automat.',
    'More locked dispensers than the fewest dispensers searched.':
        'Fler låsta automater än det minsta antalet automater som söks.',
})

TEMPLATES.update({
    "A dispenser can't be placed on a blocked block, but this layout has one at ({}, {}).":
        'En automat kan inte placeras på ett blockerat block, men den här layouten har en vid ({}, {}).',
})

TRANSLATIONS.update({
    'Internal Region Heatmap\n(Shrooms)':
        'Värmekarta för inre regionen\n(svampljus)',
    'Internal Region Heatmap (Shrooms)':
        'Värmekarta för inre regionen (svampljus)',
    'Chance of a shroomlight generating in just the internal region':
        'Chans att ett svampljus genereras enbart i den inre regionen',
    'Chance of a shroomlight generating in just the internal region.':
        'Chans att ett svampljus genereras enbart i den inre regionen.',
    'External Region Heatmap\n(Warts)':
        'Värmekarta för yttre regionen\n(vårtor)',
    'External Region Heatmap (Warts)':
        'Värmekarta för yttre regionen (vårtor)',
    'Chance of a wart block generating in just the external region':
        'Chans att ett vårtblock genereras enbart i den yttre regionen',
    'Chance of a wart block generating in just the external region.':
        'Chans att ett vårtblock genereras enbart i den yttre regionen.',
    'Corners Region Heatmap\n(Warts)':
        'Värmekarta för hörnregionen\n(vårtor)',
    'Corners Region Heatmap (Warts)':
        'Värmekarta för hörnregionen (vårtor)',
    'Chance of a wart block generating in just the corners region':
        'Chans att ett vårtblock genereras enbart i hörnregionen',
    'Chance of a wart block generating in just the corners region.':
        'Chans att ett vårtblock genereras enbart i hörnregionen.',
    'Weeping Vines Heatmap':
        'Värmekarta för gråtande klätterväxter',
    'Chance of a weeping vine block generating around a grown crimson huge fungus':
        'Chans att ett block gråtande klätterväxter genereras runt en fullvuxen Crimson Huge Fungus',
    '3D spatial probability heatmap showing where weeping vines generate around a grown crimson huge fungus.':
        '3D-värmekarta över rumslig sannolikhet som visar var gråtande klätterväxter genereras runt en fullvuxen Crimson Huge Fungus.',
    'Optimal Multi-Block VRM Layout':
        'Optimal VRM-layout med flera block',
    'Provably optimal positions for pre-placed VRM wart blocks\nto maximise net wart blocks generated per huge fungus':
        'Bevisligen optimala positioner för förplacerade VRM-vårtblock\nför att maximera nettoantalet vårtblock per Huge Fungus',
    'Globally optimal 3D placement of pre-placed VRM wart blocks maximising net wart blocks per huge fungus (lifting mean yield from 62.97 to 76.96; colour-coded by marginal gain tier).':
        'Globalt optimal 3D-placering av förplacerade VRM-vårtblock som maximerar nettoantalet vårtblock per Huge Fungus (höjer medelutbytet från 62.97 till 76.96; färgkodad efter nivå på marginalvinst).',
})

TRANSLATIONS.update({
    'Min. Net Bone Meal': 'Min. nettostock benmjöl',
    "Type a minimum Net Bone Meal buffer (e.g. 0, 1.5, -2) or 'Off', then press Enter.": "Skriv en minsta nettobuffert för benmjöl (t.ex. 0, 1.5, -2) eller 'Av' och tryck på Enter.",
    'Highlighted band shows where changing Min. Net Bone Meal actually affects layouts:\n'
    '  • Left (red): higher fungi yield / lower net bone meal surplus\n'
    '  • Middle (orange): balanced efficiency vs yield\n'
    '  • Right (green): higher net bone meal surplus / more efficient\n'
    '  • Blue tick: current grid layout':
        'Det markerade bandet visar var ändring av min. netto-benmjöl faktiskt påverkar layouter:\n'
        '  • Vänster (röd): högre svamputbyte / lägre nettoöverskott av benmjöl\n'
        '  • Mitten (orange): balans mellan effektivitet och utbyte\n'
        '  • Höger (grön): högre nettoöverskott av benmjöl / effektivare\n'
        '  • Blått streck: nuvarande rutnätslayout',
    'Disable Net BM check': 'Stäng av netto-benmjölskontroll',
    'Place ≥1 dispenser to highlight active Net BM range':
        'Placera ≥1 automater för att markera aktivt netto-benmjölsintervall',
    'Only layouts with at least this much net bone meal can be the best:':
        'Bara layouter med minst så här mycket netto-benmjöl kan bli bäst:',
    'Tried, below the limit': 'Testad, under gränsen',
    'Net bone meal:': 'Netto-benmjöl:',
    'More fungi than the best, but below the net bone meal minimum':
        'Fler svampar än den bästa, men under netto-benmjölsgränsen',
    "Below the net bone meal minimum, so it doesn't count":
        'Under netto-benmjölsgränsen, så den räknas inte',
    'This tool evaluates and optimises dispenser placement and firing order on a platform of nylium '
    'to maximise fungus production while meeting a minimum Net Bone Meal buffer.':
        'Det här verktyget utvärderar och optimerar automaternas placering och avfyrningsordning på en nyliumplattform '
        'för att maximera svampproduktionen samtidigt som en minsta nettobuffert av benmjöl uppnås.',
})

TEMPLATES.update({
    'Minimum per-harvest Net Bone Meal surplus required for optimal layouts\n'
    '(0 = self-sustaining, 1–3 = safety buffer for blast chamber & collection losses).\n'
    'Double-click the slider to reset to {}.':
        'Minsta nettoöverskott av benmjöl per skörd som krävs för optimala layouter\n'
        '(0 = självförsörjande, 1–3 = säkerhetsmarginal för Blast Chamber- och insamlingsförluster).\n'
        'Dubbelklicka på reglaget för att återställa till {}.',
    'Active threshold: ~{} (max fungi ◀ ▶ efficient)': 'Aktiv gräns: ~{} (max svampar ◀ ▶ effektiv)',
    'Active range: {}–{} (max fungi ◀ ▶ efficient)': 'Aktivt intervall: {}–{} (max svampar ◀ ▶ effektiv)',
})

TRANSLATIONS.update({
    'Alternate Layout Tolerance': 'Tolerans för alternativa layouter',
    'GPU in use': 'GPU används',
    'GPU not in use (this search runs on the CPU)': 'GPU används inte (den här sökningen körs på CPU)',
    'GPU still starting up, using the CPU': 'GPU startar fortfarande, CPU används',
    'GPU: not checked yet': 'GPU: inte kontrollerad än',
    "Another optimisation is running, so this one can't resume yet.\n\nPause it, cancel it or wait for it to finish first.":
        'En annan optimering körs, så den här kan inte återupptas än.\n\nPausa eller avbryt den, eller vänta tills den är klar.',
})

TEMPLATES.update({
    'GPU in use ({})': 'GPU används ({})',
    'GPU in use • {}% busy': 'GPU används • {} % belastning',
    'GPU in use ({}) • {}% busy': 'GPU används ({}) • {} % belastning',
    'GPU ready ({})': 'GPU redo ({})',
    'GPU off in Config ({})': 'GPU av i Inställningar ({})',
    'GPU unavailable ({})': 'GPU inte tillgänglig ({})',
})


TRANSLATIONS.update({
    'The file does not look like a Stemlight layout (a field is missing, unknown or of the wrong type).': 'Filen ser inte ut som en Stemlight-layout (ett fält saknas, är okänt eller har fel typ).',
    "The blast chamber efficiency and run time can't be negative.": 'Effektiviteten och körtiden för Blast Chamber får inte vara negativa.',
    'The platform size is not valid.': 'Plattformens storlek är ogiltig.',
    'That file could not be found.': 'Filen hittades inte.',
    'That file could not be opened (permission denied).': 'Filen kunde inte öppnas (åtkomst nekad).',
    "That file isn't a valid .litematic schematic. The file looks truncated or corrupted.": 'Filen är inte en giltig .litematic-Schematic. Filen verkar vara avkortad eller skadad.',
    "That file isn't a valid .litematic schematic. It isn't a compressed Litematica file.": 'Filen är inte en giltig .litematic-Schematic. Det är inte en komprimerad Litematica-fil.',
    "That file isn't a valid .litematic schematic. The file could not be read.": 'Filen är inte en giltig .litematic-Schematic. Filen kunde inte läsas.',
    "That file isn't a valid .litematic schematic. It doesn't contain readable Litematica data.": 'Filen är inte en giltig .litematic-Schematic. Den innehåller inga läsbara Litematica-data.',
    'Copy Image': 'Kopiera bild',
    'Copied!': 'Kopierat!',
    'Zoom:': 'Zoom:',
    'Saves the view as it is now: current zoom, angle and slice.': 'Sparar vyn som den är nu: aktuell zoom, vinkel och snitt.',
    'Copies the view as it is now (current zoom, angle and slice) to the clipboard as an image.': 'Kopierar vyn som den är nu (aktuell zoom, vinkel och snitt) till urklipp som en bild.',
    'Zoom the 3D view out (or scroll down over it).': 'Zooma ut 3D-vyn (eller scrolla nedåt över den).',
    'Zoom the 3D view in (or scroll up over it).': 'Zooma in 3D-vyn (eller scrolla uppåt över den).',
    'Show the whole platform again.': 'Visa hela plattformen igen.',
    'Copying images to the clipboard is not supported on macOS yet. Use Save Image instead.': 'Det går inte att kopiera bilder till urklipp i macOS än. Använd Spara bild i stället.',
    'Install wl-clipboard (Wayland) or xclip (X11) to copy images.': 'Installera wl-clipboard (Wayland) eller xclip (X11) för att kopiera bilder.',
    'Copy Error': 'Kopieringsfel',
    'No-clear brush': 'Rensa-inte-pensel',
    "A blocked block can't be marked.": 'Ett blockerat block kan inte markeras.',
    "A block holding a cleared dispenser can't be marked as unable to be cleared.": 'Ett block med en rensad automat kan inte markeras som omöjligt att rensa.',
    "A block marked as unable to be cleared can't hold a cleared dispenser.": 'Ett block som markerats som omöjligt att rensa kan inte rymma en rensad automat.',
    'No-clear brush: click or drag over blocks to mark them as unable to support a cleared dispenser (click a marked block to unmark it). Searches never make a dispenser there cleared; an uncleared one can still go there. Alt+click marks one block without the brush.\nEvery optimiser avoids marked blocks.': 'Rensa-inte-pensel: klicka eller dra över block för att markera dem som oförmögna att bära en rensad automat (klicka på ett markerat block för att avmarkera det). Sökningar gör aldrig en automat där rensad; en orensad kan ändå placeras där. Alt+klick markerar ett enskilt block utan penseln.\nAlla optimerare undviker markerade block.',
    'Left-click: Dispenser • Right-click: Inspect Block': 'Vänsterklick: automat • Högerklick: inspektera block',
    'Clear placed dispensers, blocked blocks & no-clear marks.\nShift-click: reset all parameters too.': 'Ta bort placerade automater, blockerade block och Rensa-inte-markeringar.\nSkift-klick: återställ även alla parametrar.',
    'Clear placed dispensers and blocked blocks.\nShift-click: reset all parameters too.': 'Ta bort placerade automater och blockerade block.\nSkift-klick: återställ även alla parametrar.',
    "Middle-click or Ctrl+Left-click a dispenser to toggle a clearing dispenser, or on nylium to toggle a blocked block.\n\nA cleared dispenser inside the platform only produces foliage. One on the edge also grows fungi (40% per cycle) and a grown stem jams it. Details are under Help -> What's this Tool For?\n\nWith 2+ cycles, switch on the No-clear brush under the grid (or Alt+click a tile) and click or drag over blocks that can't support a cleared dispenser to mark them. All three optimisers then never clear a dispenser there.\n\nRight-click any tile to inspect block and dispenser stats.\n\nClick the bottom-right corner badge of a placed dispenser (when 2+ dispensers are placed) to swap its firing order.\n\nShift-click Reset Grid (or use Reset All) to restore Crimson defaults.\n\nShift-click Export YAML / Import YAML to copy or paste layout YAML via clipboard.\n\nDouble-click the Min. Net Bone Meal or Blast Chamber Eff. slider to reset it to its default.": 'Mittenklicka eller Ctrl+vänsterklicka på en automat för att växla mellan vanlig och rensad automat, eller på nycel för att blockera eller frigöra ett block.\n\nEn rensad automat inne på plattformen producerar bara Foliage. En på kanten odlar också svampar (40% per cykel), och en uppvuxen stam blockerar den. Detaljer finns under Hjälp -> Vad är verktyget till för?\n\nMed 2+ cykler: slå på Rensa-inte-penseln under rutnätet (eller Alt+klicka på en ruta) och klicka eller dra över block som inte kan bära en rensad automat för att markera dem. Alla tre optimerare rensar sedan aldrig en automat där.\n\nHögerklicka på en ruta för att inspektera block- och automatstatistik.\n\nKlicka på numret i nedre högra hörnet på en placerad automat (när 2+ automater är placerade) för att byta dess plats i avfyrningsordningen.\n\nSkift-klicka på Återställ rutnät (eller använd Återställ allt) för att återställa standardvärdena för karmosin.\n\nSkift-klicka på Exportera YAML / Importera YAML för att kopiera eller klistra in layout-YAML via urklipp.\n\nDubbelklicka på reglaget Min. nettostock benmjöl eller Blast Chamber-eff. för att återställa det till standardvärdet.',
    "Middle-click or Ctrl+Left-click a dispenser to toggle a clearing dispenser, or on nylium to toggle a blocked block.\n\nA cleared dispenser inside the platform only produces foliage. One on the edge also grows fungi (40% per cycle) and a grown stem jams it. Details are under Help -> What's this Tool For?\n\nRight-click any tile to inspect block and dispenser stats.\n\nClick the bottom-right corner badge of a placed dispenser (when 2+ dispensers are placed) to swap its firing order.\n\nShift-click Reset Grid (or use Reset All) to restore Crimson defaults.\n\nShift-click Export YAML / Import YAML to copy or paste layout YAML via clipboard.\n\nDouble-click the Min. Net Bone Meal or Blast Chamber Eff. slider to reset it to its default.": 'Mittenklicka eller Ctrl+vänsterklicka på en automat för att växla mellan vanlig och rensad automat, eller på nycel för att blockera eller frigöra ett block.\n\nEn rensad automat inne på plattformen producerar bara Foliage. En på kanten odlar också svampar (40% per cykel), och en uppvuxen stam blockerar den. Detaljer finns under Hjälp -> Vad är verktyget till för?\n\nHögerklicka på en ruta för att inspektera block- och automatstatistik.\n\nKlicka på numret i nedre högra hörnet på en placerad automat (när 2+ automater är placerade) för att byta dess plats i avfyrningsordningen.\n\nSkift-klicka på Återställ rutnät (eller använd Återställ allt) för att återställa standardvärdena för karmosin.\n\nSkift-klicka på Exportera YAML / Importera YAML för att kopiera eller klistra in layout-YAML via urklipp.\n\nDubbelklicka på reglaget Min. nettostock benmjöl eller Blast Chamber-eff. för att återställa det till standardvärdet.',
})

TEMPLATES.update({
    "The file is missing the required field '{}'.": "Filen saknar det obligatoriska fältet '{}'.",
    "Unknown nylium type '{}' (expected 0 = Warped or 1 = Crimson).": "Okänd nyceltyp '{}' (förväntade 0 = förvrängd eller 1 = karmosin).",
    "The value of '{}' is not a number.": "Värdet för '{}' är inte ett tal.",
    "The value of '{}' is not a finite number.": "Värdet för '{}' är inte ett ändligt tal.",
    'Imported layout ({} dispensers outside the grid were skipped)': 'Layout importerad ({} automater utanför rutnätet hoppades över)',
    'Limited to layers 1-{}': 'Begränsad till lager 1-{}',
    'Could not copy the image:\n{}': 'Bilden kunde inte kopieras:\n{}',
})

TRANSLATIONS.update({
})
TEMPLATES.update({
    'Imported layout ({} no-clear marks were skipped)': 'Layout importerad ({} markeringar för ej rensning hoppades över)',
    'Imported layout ({} dispensers outside the grid and {} no-clear marks were skipped)': 'Layout importerad ({} automater utanför rutnätet och {} markeringar för ej rensning hoppades över)',
})

TRANSLATIONS.update({
    'Wart Occlusion & Jamming': 'Vårtocklusion och blockering',
    "Cleared dispensers\n\nA piston clears the foliage off a cleared dispenser's nylium between cycles, so it can produce again.\n\nOn the edge (a side touching the platform's border), a growth dispenser fits beside it. A fungus that generates there has a 40% chance to grow each cycle, and its stem then jams the clearing piston, so that dispenser produces nothing more until the core resets after the last cycle.\n\nInside the platform there's no room for a growth dispenser, so it never jams, but its fungi never grow either. Everything it produces is composted.\n\nWart blocks from grown fungi filling nearby gaps are covered by the Wart Occlusion & Jamming option in the Config menu. Not modelled yet: blocked blocks beside a cleared dispenser.\n\nOn Warped nylium, cleared dispensers follow the same rule: no fungus stays on the block, inside ones add nothing, and edge ones get a 40% growth chance each cycle.": 'Rensade automater\n\nEn kolv rensar bort Foliage från en rensad automats nycel mellan cyklerna, så att den kan producera igen.\n\nPå kanten (en sida mot plattformens kant) får en odlingsautomat plats bredvid. En svamp som uppstår där har 40% chans att växa varje cykel, och dess stjälk blockerar då rensningskolven, så den automaten producerar inget mer förrän kärnan återställs efter sista cykeln.\n\nInne på plattformen finns ingen plats för en odlingsautomat, så den fastnar aldrig, men dess svampar växer heller aldrig. Allt den producerar komposteras.\n\nNetherväxtblock från uppvuxna svampar som fyller luckor i närheten täcks av alternativet Vårtocklusion och blockering i Config-menyn. Ännu inte modellerat: blockerade block bredvid en rensad automat.\n\nPå förvrängd nycel följer rensade automater samma regel: ingen svamp blir kvar på blocket, inre automater tillför inget och kantautomater har 40% växtchans per cykel.',
    'Shows Outputs, Block Stats and the heatmap preview as if Wart Occlusion & Jamming and Air-Space Root Popping were both on, even if you searched with them off. Searches, exports and saved layouts keep your own settings.': 'Visar Outputs, Block Stats och värmekartans förhandsvisning som om Vårtocklusion och blockering och Rotsprängning i luftrum båda vore på, även om du sökte med dem av. Sökningar, exporter och sparade layouter behåller dina egna inställningar.',
    'Counts wart blocks and stems that grown fungi put in the layer above the platform: they can block foliage and jam dispensers in later cycles. On by default; Crimson only.': 'Räknar vårtblock och stjälkar som uppvuxna svampar placerar i lagret ovanför plattformen: de kan blockera Foliage och blockera automater i senare cykler. På som standard; endast Crimson.',
    'Counts roots and foliage destroyed when a growing fungus takes the air space above them. On by default; Crimson only.': 'Räknar rötter och Foliage som förstörs när en växande svamp tar luftrummet ovanför dem. På som standard; endast Crimson.',
    'How many layers of the core above the platform (growth dispensers on layer 2, feeder hoppers on layer 3) block fungi from growing upwards.': 'Hur många lager av kärnan ovanför plattformen (odlingsautomater på lager 2, matartrattar på lager 3) som hindrar svampar från att växa uppåt.',
    'How much of the leftover foliage you collect and compost back into bone meal (default 82.5%). Used by every Net Bone Meal figure.': 'Hur mycket av den överblivna Foliagen du samlar in och komposterar tillbaka till benmjöl (standard 82,5%). Används av alla netto-benmjölssiffror.',
    'How close to the best score (in %) a Simulated Annealing layout must be to be listed as an alternative. Branch-and-Bound lists exact ties only.': 'Hur nära bästa poäng (i %) en Simulated Annealing-layout måste ligga för att visas som alternativ. Branch-and-Bound listar bara exakta delade resultat.',
    'Air-Space Root Popping': 'Rotsprängning i luftrum',
    'Overhead Core Occlusion': 'Ocklusion från kärna ovanför',
    'None (0 layers)': 'Ingen (0 lager)',
    'Layer 2 (Growth Dispensers)': 'Lager 2 (tillväxtautomater)',
    'Layers 2 & 3 (+ Feeder Hoppers)': 'Lager 2 och 3 (+ matartrattar)',
    'Post-Round Growth': 'Tillväxt efter rundan',
    'Reset Duration (gt)': 'Återställningstid (gt)',
    'Unlim': 'Obegr.',
    '  • Stems / hr': '  • Stamblock / h',
    'Expected huge-fungus stems harvested per hour.': 'Förväntat antal skördade stamblock från jättesvampar per timme.', "Extra 4gt growth cycles after the K foliage cycles before reset activates.\nLeftmost ('Unlim') assumes unlimited growth attempts (gamma_fin = 1).\nFinite values (0..10) apply cycle-indexed growth efficiencies gamma_c(x).\nOn 'Unlim', Stems/hr counts only what grows before a reset straight after the last cycle.": "Extra tillväxtcykler på 4 gt efter de K Foliage-cyklerna, innan återställningen aktiveras.\nLängst till vänster ('Obegr.') antas obegränsade tillväxtförsök (gamma_fin = 1).\nÄndliga värden (0..10) använder cykelberoende tillväxteffektiviteter gamma_c(x).\nMed 'Obegr.' räknar stamblock/h bara det som växer före en återställning direkt efter den sista cykeln.", 'Stage-2 piston reset duration in game ticks (0..60 gt; 1 gt = 0.05 s).\nDetermines full core rounds/hr = 72000 / (4K + 4*post_growth + reset_gt) and Stems/hr.': 'Återställningstid för kolven i steg 2 i speltick (0..60 gt; 1 gt = 0,05 s).\nBestämmer fulla kärnrundor/h = 72000 / (4K + 4*post_growth + reset_gt) och stamblock/h.',
    'Branch-and-Bound does not support 3D y+1 wart occlusion or root popping yet; use Brute Force or Simulated Annealing.': 'Branch-and-Bound stöder ännu inte 3D-vårtocklusion (y+1) eller rotsprängning; använd Brute Force eller Simulated Annealing.',
    'Branch-and-Bound does not support finite post-round growth cycles yet; use Simulated Annealing.': 'Branch-and-Bound stöder ännu inte ändligt antal tillväxtcykler efter rundan; använd Simulated Annealing.'})
TEMPLATES.update({
    '{} cyc': '{} cykl.',
    'Round = {} gt ({} rounds/hr) x {} 3D stems/round.': 'Runda = {} gt ({} rundor/h) x {} 3D-stamblock/runda.'})

TRANSLATIONS.update({
    'Save Alternate Placements...': 'Spara alternativa placeringar...',
    'Save Alternate Placements': 'Spara alternativa placeringar',
    'No alternate placements to save yet. Run Optimise first.': 'Det finns inga alternativa placeringar att spara än. Kör Optimera först.',
    'Text file': 'Textfil',
    'needs 2+ cycles': 'kräver 2+ cykler',
    'not modelled on Warped': 'inte modellerad på förvrängd nycel',
})
TEMPLATES.update({
    '{} ({})': '{} ({})',
    'Alternate placements saved to:\n{}': 'Alternativa placeringar sparade i:\n{}',
})

TRANSLATIONS.update({
    "Middle-click (or Ctrl+click): toggle a dispenser's cleared state, or a nylium block's blocked state.\nCtrl+MouseWheel: zoom the grid.\nAlt+click: mark a block as unable to hold a cleared dispenser (or use the No-clear brush).": 'Mittenklick (eller Ctrl+klick): växla en automats rensade läge eller ett nycelblocks blockerade läge.\nCtrl+mushjul: zooma rutnätet.\nAlt+klick: markera ett block som oförmöget att bära en rensad automat (eller använd Rensa-inte-penseln).',
    "Middle-click (or Ctrl+click): toggle a dispenser's cleared state, or a nylium block's blocked state.\nCtrl+MouseWheel: zoom the grid.": 'Mittenklick (eller Ctrl+klick): växla en automats rensade läge eller ett nycelblocks blockerade läge.\nCtrl+mushjul: zooma rutnätet.',
})

TEMPLATES.update({
    "The text is not a valid layout (problem near line {}).": "Texten är inte en giltig layout (problem nära rad {}).",
})

TRANSLATIONS.update({
    "The text is not a valid layout.": "Texten är inte en giltig layout.",
})

TRANSLATIONS.update({
    'Show Results With Full Realism': 'Visa resultat med full realism',
    "Shown with full realism: wart occlusion and root popping on. The optimiser's best score used your current settings.": 'Visas med full realism: vårtocklusion och rotsprängning på. Optimerarens bästa poäng använde dina nuvarande inställningar.',
    'View > Show Results With Full Realism: the numbers in Outputs, Block Stats and the heatmap preview are worked out with wart occlusion and root popping on, even if you searched without them. Searches, exports and saved layouts still use your own settings.': 'Visa > Visa resultat med full realism: Siffrorna under Utdata, Blockstatistik och värmekartans förhandsvisning beräknas med vårtocklusion och rotsprängning på, även om du sökte utan dem. Sökningar, exporter och sparade layouter använder fortfarande dina egna inställningar.',
})

TEMPLATES.update({
    'Optimisation complete: found {} optimal layouts in 1 position within 0.01% of the best.': 'Optimeringen är klar: hittade {} optimala layouter på 1 position inom 0.01 % av den bästa.',
    'Optimisation complete: found {} optimal layouts in 1 position.': 'Optimeringen är klar: hittade {} optimala layouter på 1 position.',
    'Optimisation complete: found {} optimal layouts in {} positions within 0.01% of the best.': 'Optimeringen är klar: hittade {} optimala layouter på {} positioner inom 0.01 % av den bästa.',
    'Optimisation complete: found {} optimal layouts in {} positions.': 'Optimeringen är klar: hittade {} optimala layouter på {} positioner.',
})

# Foliage Model and Annealing Run Time tooltips
TRANSLATIONS.update({
    'Kirkwood (recommended) tracks overlaps between pairs of dispensers.\nExact Tracking tracks every combination and gets slow with many overlapping dispensers.\nLight treats dispensers as independent and is the fastest.':
        'Kirkwood (rekommenderas) tar hänsyn till överlapp mellan par av automater.\nExact Tracking följer varje kombination och blir långsam med många överlappande automater.\nLight behandlar automaterna som oberoende och är snabbast.',
    'How long Simulated Annealing searches. Other optimisers ignore it.\nA suggested time follows your settings until you pick one.':
        'Hur länge Simulated Annealing söker. Övriga optimerare bryr sig inte om den.\nEn föreslagen tid följer dina inställningar tills du själv väljer en.',
})
