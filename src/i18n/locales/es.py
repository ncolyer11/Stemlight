"""Spanish (es_es) catalog. See src/i18n/__init__.py for the format.

Conventions: instructions use informal "tu" imperative; buttons/menus use short nouns or infinitives.
Minecraft terms follow the official es_es lang file (see GLOSSARY.md).
"""

TRANSLATIONS: dict[str, str] = {
    'C = number of cycles\nB = number of blocks (length × width − blocked)\nN = number of dispensers\nP(B,N) = permutations: B! / (B−N)!': 'C = número de ciclos\nB = número de bloques (largo × ancho − bloqueados)\nN = número de dispensadores\nP(B,N) = permutaciones: B! / (B−N)!',
    'C = number of cycles\nB = number of blocks (length × width − blocked)\nN = number of dispensers\nP(B,N) = permutations: B! / (B−N)!\n2^N = each dispenser cleared or not': 'C = número de ciclos\nB = número de bloques (largo × ancho − bloqueados)\nN = número de dispensadores\nP(B,N) = permutaciones: B! / (B−N)!\n2^N = cada dispensador despejado o no',
    "Branch-and-Bound (Exact) (Recommended)": "Branch-and-Bound (Exact) (recomendado)",
    "Simulated Annealing (Versatile)": "Simulated Annealing (versátil)",
    "Brute Force (C·P(B,N))": "Brute Force (C·P(B,N))",
    "Brute Force (C·2^N·P(B,N))": "Brute Force (C·2^N·P(B,N))",
    "Estimated optimisation time for current layout: ≥ 50 hours (too long!!)": "Tiempo estimado de optimización para el diseño actual: ≥ 50 horas (¡¡demasiado!!)",
    'Brute Force checks every layout and firing order.': 'Brute Force revisa todos los diseños y órdenes de disparo.',
    'Brute Force evaluates every layout and firing order.': 'Brute Force evalúa todos los diseños y órdenes de disparo.',
    'Brute Force evaluates every layout and firing order. Light model enabled (slightly less accurate when dispensers overlap).': 'Brute Force evalúa todos los diseños y órdenes de disparo. Modelo Light activado (algo menos preciso cuando los dispensadores se solapan).',
    'Brute Force evaluates every layout and firing order. Light model enabled (slightly less accurate when dispensers overlap). Cleared dispensers only apply on 2+ cycles.': 'Brute Force evalúa todos los diseños y órdenes de disparo. Modelo Light activado (algo menos preciso cuando los dispensadores se solapan). Los dispensadores despejadores solo se aplican con 2 o más ciclos.',
    'Brute Force evaluates every layout and firing order. Exact Tracking model enabled for every layout.': 'Brute Force evalúa todos los diseños y órdenes de disparo. Modelo Exact Tracking activado para todos los diseños.',
    'Brute Force evaluates every layout and firing order. Exact Tracking model enabled for every layout. Cleared dispensers only apply on 2+ cycles.': 'Brute Force evalúa todos los diseños y órdenes de disparo. Modelo Exact Tracking activado para todos los diseños. Los dispensadores despejadores solo se aplican con 2 o más ciclos.',
    'Brute Force evaluates every layout and firing order. Kirkwood model enabled (accurate for overlapping dispensers).': 'Brute Force evalúa todos los diseños y órdenes de disparo. Modelo de Kirkwood activado (preciso con dispensadores solapados).',
    'Brute Force evaluates every layout and firing order. Kirkwood model enabled (accurate for overlapping dispensers). Cleared dispensers only apply on 2+ cycles.': 'Brute Force evalúa todos los diseños y órdenes de disparo. Modelo de Kirkwood activado (preciso con dispensadores solapados). Los dispensadores despejadores solo se aplican con 2 o más ciclos.',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Light model enabled (slightly less accurate when dispensers overlap).': 'Brute Force evalúa todos los diseños y órdenes de disparo. Optimiza usando los cálculos de Crimson. Modelo Light activado (algo menos preciso cuando los dispensadores se solapan).',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Light model enabled (slightly less accurate when dispensers overlap). Cleared dispensers only apply on 2+ cycles.': 'Brute Force evalúa todos los diseños y órdenes de disparo. Optimiza usando los cálculos de Crimson. Modelo Light activado (algo menos preciso cuando los dispensadores se solapan). Los dispensadores despejadores solo se aplican con 2 o más ciclos.',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Exact Tracking model enabled for every layout.': 'Brute Force evalúa todos los diseños y órdenes de disparo. Optimiza usando los cálculos de Crimson. Modelo Exact Tracking activado para todos los diseños.',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Exact Tracking model enabled for every layout. Cleared dispensers only apply on 2+ cycles.': 'Brute Force evalúa todos los diseños y órdenes de disparo. Optimiza usando los cálculos de Crimson. Modelo Exact Tracking activado para todos los diseños. Los dispensadores despejadores solo se aplican con 2 o más ciclos.',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Kirkwood model enabled (accurate for overlapping dispensers).': 'Brute Force evalúa todos los diseños y órdenes de disparo. Optimiza usando los cálculos de Crimson. Modelo de Kirkwood activado (preciso con dispensadores solapados).',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Kirkwood model enabled (accurate for overlapping dispensers). Cleared dispensers only apply on 2+ cycles.': 'Brute Force evalúa todos los diseños y órdenes de disparo. Optimiza usando los cálculos de Crimson. Modelo de Kirkwood activado (preciso con dispensadores solapados). Los dispensadores despejadores solo se aplican con 2 o más ciclos.',
    'Foliage Collected...': 'Foliage recogido...',
    'Foliage Collected': 'Foliage recogido',
    'Percentage of excess foliage collected and composted (0-100):': 'Porcentaje del exceso de foliage que se recoge y se composta (0-100):',
    'Enter a number from 0 to 100.': 'Introduce un número de 0 a 100.',
    'Wait for the current optimisation to finish, or cancel it, before changing this.': 'Espera a que termine la optimización actual, o cancélala, antes de cambiar esto.',
    'Reset to 82.5%': 'Restablecer a 82.5 %',
    'Restart Now': 'Reiniciar ahora',
    'OK': 'Aceptar',
    'Restart': 'Reiniciar',
    'An optimisation is still running. Restart anyway and cancel it?': 'Todavía hay una optimización en curso. ¿Reiniciar de todos modos y cancelarla?',
    'This tool evaluates and optimises dispenser placement and firing order on a platform of nylium to maximise fungus production while satisfying a bone meal efficiency threshold.\n\nKnown limitation (cleared dispensers): over 2+ cycles the growth dispensers fire an instant before the clearing pistons every cycle, so fungi can grow at the end of every cycle, not just the last. A fungus that grows can also generate wart blocks in nearby air gaps, which blocks later foliage from generating in those spots. This is not modelled yet, so results for multi-cycle layouts with cleared dispensers are approximate. Foliage on a cleared block is currently only counted from the final cycle, whereas in reality it is cleared directly after each growth attempt and still counts towards the composted foliage pool.': 'Esta herramienta evalúa y optimiza la colocación y el orden de disparo de los dispensadores sobre una plataforma de necelio para maximizar la producción de hongos cumpliendo un umbral de eficiencia de polvo de hueso.\n\nLimitación conocida (dispensadores despejadores): con 2 o más ciclos, los dispensadores de crecimiento disparan un instante antes que los pistones de despeje en cada ciclo, así que los hongos pueden crecer al final de todos los ciclos, no solo del último. Un hongo que crece también puede generar bloques de verrugas en huecos de aire cercanos, lo que impide que se genere foliage en esos lugares en ciclos posteriores. Esto aún no está modelado, por lo que los resultados de diseños de varios ciclos con dispensadores despejadores son aproximados. Actualmente el foliage de un bloque despejado solo se cuenta desde el último ciclo, mientras que en la realidad se despeja justo después de cada intento de crecimiento y sigue contando para el foliage que se composta.',
    "Brute Force": "Brute Force",
    "Font size updated. Reopen this tool (or restart Stemlight) to apply it to open windows.": "Tamaño de fuente actualizado. Vuelve a abrir esta herramienta (o reinicia Stemlight) para aplicarlo.",
    "Starting Brute Force...": "Iniciando Brute Force...",
    "Simulated Annealing": "Simulated Annealing",
    "Brute Force unavailable with blocked blocks": "Brute Force no está disponible con bloques bloqueados",
    "Brute Force does not support blocked blocks; switch Optimiser to Simulated Annealing.": "Brute Force no admite bloques bloqueados; cambia el optimizador a Simulated Annealing.",
    # ------------------------------------------------------------------ Main menu / shared
    "STEMLIGHT": "STEMLIGHT",
    "Stemlight": "Stemlight",
    "File": "Archivo",
    "Config": "Configuración",
    "Help": "Ayuda",
    "View": "Ver",
    "Exit": "Salir",
    "Close": "Cerrar",
    "Close (Esc)": "Cerrar (Esc)",
    "Close Window": "Cerrar ventana",
    "Cancel": "Cancelar",
    "Pause": "Pausar",
    "Resume": "Reanudar",
    "Dismiss": "Descartar",
    "Open Tool": "Abrir herramienta",
    "Open File": "Abrir archivo",
    "View Results": "Ver resultados",
    "Error": "Error",
    "Success": "Éxito",
    "Saved": "Guardado",
    "Information": "Información",
    "Back to Main Menu": "Volver al menú principal",
    "← Back to Menu": "← Volver al menú",
    "Main Menu": "Menú principal",
    "Font Size": "Tamaño de fuente",
    "Small": "Pequeño",
    "Medium": "Mediano",
    "Large": "Grande",
    "Language": "Idioma",
    "Language updated. Restart Stemlight to apply it to windows that are already open.":
        "Idioma actualizado. Reinicia Stemlight para aplicarlo a las ventanas que ya están abiertas.",
    "Hide Wart Blocks in Output": "Ocultar bloques de verrugas en los resultados",
    "Controls & Navigation": "Controles y navegación",
    "Left-click any tool: Open inside the main window\nMiddle-click or Ctrl+Left-click any tool: Open in a separate window":
        "Clic izquierdo en una herramienta: abrirla dentro de la ventana principal\nClic central o Ctrl+clic izquierdo en una herramienta: abrirla en una ventana aparte",
    "Farm Rates & Efficiency": "Tasas y eficiencia de la granja",
    "Hourly drops, bonemeal balance, and layout efficiency":
        "Objetos por hora, balance de polvo de hueso y eficiencia del diseño",
    "Chart Viewer": "Visor de gráficos",
    "Reference heatmaps and nether fungus distributions":
        "Mapas de calor de referencia y distribuciones de hongos del Nether",
    "Playerless Core Tools": "Playerless Core Tools",
    "Dispenser layout solver, optimiser, and heatmap export":
        "Solucionador y optimizador de diseños de dispensadores, y exportación de mapas de calor",
    "VRM Decoder": "Decodificador de VRM",
    "Analyse encoded .litematic layouts and VRM counts":
        "Analiza diseños .litematic codificados y recuentos de VRM",
    "Trunk Distribution": "Distribución del tronco",
    "Stem yield and efficiency across harvested layers":
        "Rendimiento y eficiencia de tallos según las capas cosechadas",
    "Credits": "Créditos",
    "Version details and project attribution": "Detalles de la versión y atribución del proyecto",
    "Background Optimisation": "Optimización en segundo plano",
    "Cancelled": "Cancelada",
    "Made by ncolyer": "Hecho por ncolyer",

    # Tool-card descriptions (module docstrings, whitespace-normalised by stemlight._clean_docstring)
    "A program that calculates the rates of a nether tree farm from basic info or an encoded ntf layout schematic file":
        "Un programa que calcula las tasas de una granja de árboles del Nether a partir de datos básicos o de un archivo de esquema con un diseño NTF codificado",
    "Displays charts on various nether tree farm related statistics and phenomena.":
        "Muestra gráficos sobre diversas estadísticas y fenómenos de las granjas de árboles del Nether.",
    "Calculates distribution of fungus, and bone meal usage, for a given grid of nylium, and placement and fire order of dispensers.":
        "Calcula la distribución de hongos y el uso de polvo de hueso para una cuadrícula de necelio dada, con la colocación y el orden de disparo de los dispensadores.",
    "A program that outputs the efficiency and VRM count information for a given encoded ntf layout schematic file":
        "Un programa que muestra la eficiencia y el recuento de VRM de un archivo de esquema con un diseño NTF codificado",
    "Calculates the number of stems and stem efficiency for a given trunk distribution.":
        "Calcula el número de tallos y la eficiencia de tallos para una distribución de tronco dada.",
    "Shows credits": "Muestra los créditos",


    # ------------------------------------------------------------------ Rates calculator
    "Nether Tree Farm Rates Calculator": "Calculadora de tasas de granjas de árboles del Nether",
    "Nether Tree Farm Layout Efficiency Calculator": "Calculadora de eficiencia de diseños de granjas de árboles del Nether",
    "Trunk Distribution Calculator": "Calculadora de distribución del tronco",
    "How to Use This Tool": "Cómo usar esta herramienta",
    "How to Use this Tool": "Cómo usar esta herramienta",
    "Decimal Places": "Decimales",
    " Advanced Options ": " Opciones avanzadas ",
    "Enabled": "Activado",
    "Layer 2 Dispenser": "Dispensador de la capa 2",
    "Infinite Dispensers": "Dispensadores infinitos",
    "Dispensers": "Dispensadores",
    "Dispenser Fire Period": "Periodo de disparo del dispensador",
    "Hat Harvesting Period": "Periodo de cosecha del Hat",
    "Trunk Harvesting Period": "Periodo de cosecha del tronco",
    "Trunk Harvesting Top Layer": "Capa superior de cosecha del tronco",
    "Trunk Harvesting Bottom Layer": "Capa inferior de cosecha del tronco",
    "Calculate!": "¡Calcular!",
    "Calculation Error": "Error de cálculo",
    "Estimated Farm Output": "Producción estimada de la granja",
    "Wart Blocks/h": "Bloques de verrugas/h",
    "Fungus Used/h": "Hongos usados/h",
    "Bone Meal Produced/h": "Polvo de hueso producido/h",
    "Bone Meal Used/h": "Polvo de hueso usado/h",
    "Bone Meal Required/h": "Polvo de hueso necesario/h",
    "Stems/h": "Tallos/h",
    "Shrooms/h": "Brillongos/h",
    "Stem Efficiency": "Eficiencia de tallos",
    "Shroomlight Efficiency": "Eficiencia de brillongos",
    "Wart Block Efficiency": "Eficiencia de bloques de verrugas",
    "Total Drops/h": "Objetos totales/h",
    "Click to browse or drop a .litematic layout schematic here.":
        "Haz clic para buscar o suelta aquí un esquema de diseño .litematic.",
    "Please drop a .litematic schematic file.": "Suelta un archivo de esquema .litematic.",
    "Invalid File": "Archivo no válido",
    "Invalid Input": "Entrada no válida",
    "Invalid Schematic": "Esquema no válido",
    "Please enter whole numbers for all fields.": "Introduce números enteros en todos los campos.",
    "Dispenser fire period must be greater than 0.": "El periodo de disparo del dispensador debe ser mayor que 0.",
    "Hat and trunk harvesting periods must be greater than 0.":
        "Los periodos de cosecha del Hat y del tronco deben ser mayores que 0.",
    "Dispensers cannot be negative.": "El número de dispensadores no puede ser negativo.",
    "These periods take too long to line up to calculate. Try periods with a common factor.": "Estos periodos tardan demasiado en coincidir como para calcularlos. Prueba con periodos que tengan un factor común.",
    "Encoded Layout .litematic": "Diseño codificado .litematic",
    "Schematic: None": "Esquema: ninguno",
    "Schematic: None (drop or click .litematic)": "Esquema: ninguno (suelta o haz clic en un .litematic)",
    "Schematic: Failed to load": "Esquema: error al cargar",
    "Schematic Error": "Error de esquema",
    "Select Schematic": "Seleccionar esquema",
    "Select Encoded Layout Schematic": "Seleccionar esquema de diseño codificado",
    "Litematic files": "Archivos Litematic",
    "All files": "Todos los archivos",
    "Analysing...": "Analizando...",
    "Schematics should be created and imported with the following format:\n - No VRM: Red concrete (a position such as the trunk region or any spot not 3 blocks above a pre-placed wart block).\n - VRM1: Dark blue concrete (1 block above a pre-placed wart block).\n - VRM2: Cyan concrete (2 blocks above a pre-placed wart block).\n - VRM3: Light blue concrete (3 blocks above a pre-placed wart block).\n\nNote in some layouts there may be intermediary types of VRM which can generally be approximated by selecting the closest integer VRM.\n\nOnce you've encoded all your layout with concrete, take either a 7x27x7 schematic centred just above the base nylium block, or a 7x28x7 schematic including the center Crimson/Warped nylium at the bottom (3, 0, 3).":
        "Los esquemas deben crearse e importarse con el siguiente formato:\n - Sin VRM: hormigón rojo (una posición como la región del tronco o cualquier lugar que no esté a 3 bloques sobre un bloque de verrugas colocado previamente).\n - VRM1: hormigón azul (1 bloque sobre un bloque de verrugas colocado previamente).\n - VRM2: hormigón cian (2 bloques sobre un bloque de verrugas colocado previamente).\n - VRM3: hormigón azul claro (3 bloques sobre un bloque de verrugas colocado previamente).\n\nNota: en algunos diseños puede haber tipos intermedios de VRM, que por lo general se pueden aproximar eligiendo el VRM entero más cercano.\n\nCuando hayas codificado todo tu diseño con hormigón, toma un esquema de 7x27x7 centrado justo encima del bloque de necelio de la base, o un esquema de 7x28x7 que incluya el necelio carmesí/distorsionado central de abajo (3, 0, 3).",

    # ------------------------------------------------------------------ Trunk distribution
    "Outputs": "Resultados",
    "From Layer:": "Desde la capa:",
    "...To Layer:": "...hasta la capa:",
    "2nd Layer Dispenser:": "Dispensador de la 2.ª capa:",
    "Exclude layer 2": "Excluir la capa 2",
    "Layer values must be integers.": "Los valores de capa deben ser números enteros.",

    # ------------------------------------------------------------------ Playerless: menus & buttons
    "Reset All": "Restablecer todo",
    "Export YAML": "Exportar YAML",
    "Import YAML": "Importar YAML",
    "Import Layout...": "Importar diseño...",
    "Export Layout...": "Exportar diseño...",
    "Preview Heatmap...": "Ver mapa de calor...",
    'Export Heatmap...': 'Exportar mapa de calor...',
    "Optimal Layouts...": "Diseños óptimos...",
    "Import Layout": "Importar diseño",
    "Export Layout": "Exportar diseño",
    "Import Error": "Error de importación",
    "Export Error": "Error de exportación",
    "Export Heatmap": "Exportar mapa",
    "Preview Heatmap": "Ver mapa de calor",
    "Heatmap Preview Error": "Error en la vista previa del mapa de calor",
    "Excel Workbook": "Libro de Excel",
    "YAML files": "Archivos YAML",
    "Show Warped Notice": "Mostrar aviso del necelio distorsionado",
    "Hide": "Ocultar",
    "Don't show again": "No volver a mostrar",
    "What's this Tool For?": "¿Para qué sirve esta herramienta?",
    "Advanced Features": "Funciones avanzadas",
    "Show firing order arrows": "Mostrar flechas del orden de disparo",
    "Parameters & Model": "Parámetros y modelo",
    "Foliage Model": "Modelo de Foliage",
    "Optimiser Mode": "Modo del optimizador",
    "Optimiser": "Optimizador",
    "Optimise": "Optimizar",
    "Annealing Run Time": "Tiempo de Annealing",
    "Annealing": "Annealing",
    "Length:": "Largo:",
    "Width:": "Ancho:",
    "Cycles:": "Ciclos:",
    "Reset Grid": "Restablecer cuadrícula",
    "Nylium Platform:": "Plataforma de necelio:",
    "Crimson": "Carmesí",
    "Warped": "Distorsionado",
    "Off": "Desactivado",
    "Yes": "Sí",
    "No": "No",
    "Position": "Posición",
    "Cleared": "Despejado",
    "Disable BM efficiency check": "Desactivar límite de polvo de hueso",
    "Include cleared in search": "Incluir despejados en la búsqueda",
    "Blast Chamber Eff.": "Efic. Blast Chamber",
    "Bone Meal Used": "Polvo de hueso usado",
    "Bone Meal per Fungi": "Polvo de hueso por hongo",
    "Block Stats": "Estadísticas del bloque",
    "Net Bone Meal": "Polvo de hueso neto",
    "Total:": "Total:",
    "Bone Meal (Wart Blocks):": "Polvo de hueso (bloques de verrugas):",
    "Bone Meal:": "Polvo de hueso:",
    "  • Crimson Fungi": "  • Hongos carmesí",
    "  • Warped Fungi": "  • Hongos distorsionados",
    "  • Foliage": "  • Foliage",
    "  • Wart Blocks": "  • Bloques de verrugas",
    "  • to Produce a Fungus": "  • para producir un hongo",
    "  • for Production": "  • para producción",
    "  • for Growth": "  • para crecimiento",
    "Ready.": "Listo.",
    "Alt+Left": "Alt+Izquierda",
    "Optimal Layouts": "Diseños óptimos",
    "Unique Optimal Layouts": "Diseños óptimos únicos",
    "View Unique Layouts": "Ver diseños únicos",
    "Positions": "Posiciones",
    "< Prev": "< Ant.",
    "Next >": "Sig. >",
    "Page 1 / 1 (0 layouts)": "Página 1 / 1 (0 diseños)",

    # words slotted into templates (translate before interpolating if the call site uses tr())
    "layout": "diseño",
    "layouts": "diseños",
    "firing-order layouts": "diseños de orden de disparo",
    "positions": "posiciones",
    "version": "versión",
    "versions": "versiones",
    "Dispenser": "Dispensador",
    "Cycle": "Ciclo",
    "Cycles": "Ciclos",

    # ------------------------------------------------------------------ Playerless: tooltips
    "Number of dispenser activation cycles before reset (1-20).":
        "Número de ciclos de activación de los dispensadores antes del reinicio (1-20).",
    "Nylium platform length (1-11 blocks).": "Largo de la plataforma de necelio (1-11 bloques).",
    "Nylium platform width (1-11 blocks).": "Ancho de la plataforma de necelio (1-11 bloques).",
    "Clear placed dispensers & blocked blocks.\nShift-click: reset all parameters too.":
        "Elimina los dispensadores colocados y los bloques bloqueados.\nMayús+clic: restablece también todos los parámetros.",
    "Click: save layout to a YAML file.\nShift+Click: copy layout YAML to clipboard.":
        "Clic: guarda el diseño en un archivo YAML.\nMayús+clic: copia el YAML del diseño al portapapeles.",
    "Click: load layout from a YAML file.\nShift+Click: paste layout YAML from clipboard.":
        "Clic: carga un diseño desde un archivo YAML.\nMayús+clic: pega el YAML del diseño desde el portapapeles.",
    'Left-click: place dispenser': 'Clic izq.: poner dispensador',
    'Middle-click: cleared / blocked': 'Clic central: despejado / bloqueado',
    'Right-click: inspect block': 'Clic der.: inspeccionar bloque',
    "Grid zoom. Click to reset to 100%.": "Zoom de la cuadrícula. Haz clic para restablecerlo al 100 %.",
    "Zoom grid in (or Ctrl+MouseWheel up).": "Acerca la cuadrícula (o Ctrl+rueda del ratón hacia arriba).",
    "Zoom grid out (or Ctrl+MouseWheel down).": "Aleja la cuadrícula (o Ctrl+rueda del ratón hacia abajo).",
    "Right-click any tile in the grid to inspect block & dispenser stats.":
        "Haz clic derecho en cualquier casilla de la cuadrícula para inspeccionar las estadísticas del bloque y del dispensador.",
    "Click to collapse or expand layouts for this position.":
        "Haz clic para contraer o expandir los diseños de esta posición.",
    "Highlighted band shows where changing Bone Meal / Fungus actually affects layouts:\n  • Left (green): higher bone-meal efficiency\n  • Middle (orange): balanced efficiency vs yield\n  • Right (red): higher fungi yield / lower bone-meal efficiency\n  • Blue tick: current grid layout":
        "La banda resaltada muestra dónde cambiar Polvo de hueso / hongo afecta realmente a los diseños:\n  • Izquierda (verde): mayor eficiencia de polvo de hueso\n  • Centro (naranja): equilibrio entre eficiencia y rendimiento\n  • Derecha (rojo): mayor rendimiento de hongos / menor eficiencia de polvo de hueso\n  • Marca azul: diseño actual de la cuadrícula",
    "Type a Bone Meal / Fungus threshold (2.5–10.0) or 'Off', then press Enter.":
        "Escribe un umbral de polvo de hueso / hongo (2.5–10.0) o 'Off' y pulsa Intro.",
    "Percentage of wart blocks recovered by the blast chamber (0-100%).\nDouble-click the slider to reset to 100%.":
        "Porcentaje de bloques de verrugas recuperados por la Blast Chamber (0-100 %).\nHaz doble clic en el control deslizante para restablecerlo al 100 %.",
    "Type Blast Chamber efficiency percentage (0–100%), then press Enter.":
        "Escribe el porcentaje de eficiencia de la Blast Chamber (0–100 %) y pulsa Intro.",
    "Average bone meal required to grow the generated desired fungi into huge fungi.":
        "Polvo de hueso medio necesario para convertir los hongos deseados generados en hongos gigantes.",
    "Total compostable foliage produced excluding sprouts and desired fungi.":
        "Foliage compostable total producido, sin contar rastrojo ni hongos deseados.",
    "Surplus bone meal after 1 global cycle of the core and harvest.\nTakes bone meal from composted wart blocks minus production and growth bone meal.":
        "Polvo de hueso sobrante tras 1 ciclo global del núcleo y la cosecha.\nToma el polvo de hueso de los bloques de verrugas compostados menos el polvo de hueso de producción y crecimiento.",
    "All other foliage generated at this position (excluding desired fungi).":
        "Todo el resto del foliage generado en esta posición (excluyendo los hongos deseados).",
    "Branch-and-Bound proves optimality automatically (ignores Run Time).":
        "Branch-and-Bound demuestra la optimalidad automáticamente (ignora el tiempo de Annealing).",
    "Simulated Annealing (Timed Cooling)": "Simulated Annealing (enfriamiento temporizado)",
    "Branch-and-Bound (Exact)": "Branch-and-Bound (Exact)",
    "Kirkwood (Recommended)": "Kirkwood (recomendado)",
    "Exact Tracking (2^N, Very Slow)": "Exact Tracking (2^N, muy lento)",
    "Light (Uncorrelated Fast)": "Light (rápido, sin correlación)",
    "Wart Blocks (VRM 0)": "Bloques de verrugas (VRM 0)",
    "Stems": "Tallos",
    "Shroomlights": "Brillongos",
    "Wart Blocks": "Bloques de verrugas",
    "All Foliage": "Todo el foliage",
    "Native Warped uses Simulated Annealing (which tries different firing orders across runs), so it shows a subset of optimal layouts rather than all optimal layouts like Branch-and-Bound (Exact) (which uses Crimson). Crimson also produces more fungi for most multi-dispenser/multi-cycle layouts.":
        "El cálculo nativo para necelio distorsionado usa Simulated Annealing (que prueba distintos órdenes de disparo en cada ejecución), por lo que muestra un subconjunto de los diseños óptimos en lugar de todos, como hace Branch-and-Bound (Exact) (que usa necelio carmesí). Además, el necelio carmesí produce más hongos en la mayoría de los diseños con varios dispensadores o varios ciclos.",
    "Warped Nylium Optimisation Note": "Nota sobre la optimización con necelio distorsionado",

    # ------------------------------------------------------------------ Playerless: estimates (headline / detail pieces)
    "Place ≥1 dispenser to see estimated optimisation time.":
        "Coloca ≥1 dispensador para ver el tiempo de optimización estimado.",
    "Place ≥1 dispenser to highlight active BM range":
        "Coloca ≥1 dispensador para ver el rango activo",
    "Place at least 1 dispenser on the grid to specify how many dispensers to optimise.":
        "Coloca al menos 1 dispensador en la cuadrícula para indicar cuántos dispensadores optimizar.",
    "No Dispensers": "Sin dispensadores",
    "Too many dispensers for platform": "Demasiados dispensadores para la plataforma",
    "More dispensers than available platform cells.": "Más dispensadores que casillas disponibles en la plataforma.",
    "Branch-and-Bound unavailable with blocked blocks": "Branch-and-Bound no disponible con bloques bloqueados",
    "Branch-and-Bound does not support blocked blocks; switch Optimiser to Simulated Annealing.":
        "Branch-and-Bound no admite bloques bloqueados; cambia el optimizador a Simulated Annealing.",
    "Branch-and-Bound Not Applicable": "Branch-and-Bound no aplicable",
    "Branch-and-Bound finds the guaranteed best layout using Light math (fast; slightly less accurate when dispensers overlap).":
        "Branch-and-Bound encuentra el mejor diseño garantizado usando cálculo Light (rápido; algo menos preciso cuando los dispensadores se solapan).",
    "Branch-and-Bound finds the guaranteed best layout using the Kirkwood model.":
        "Branch-and-Bound encuentra el mejor diseño garantizado usando el modelo de Kirkwood.",
    "Optimises using Crimson calculations.": "Optimiza usando cálculos de necelio carmesí.",
    " Optimises using Crimson calculations.": " Optimiza usando cálculos de necelio carmesí.",
    " Uses Light search (fast; slightly less accurate when dispensers overlap).":
        " Usa búsqueda Light (rápida; algo menos precisa cuando los dispensadores se solapan).",
    "Light model enabled (fast Branch-and-Bound; slightly less accurate when dispensers overlap).":
        "Modelo Light activado (Branch-and-Bound rápido; algo menos preciso cuando los dispensadores se solapan).",
    "Kirkwood model enabled (accurate for overlapping dispensers).":
        "Modelo de Kirkwood activado (preciso con dispensadores solapados).",
    " Cleared dispensers only apply on 2+ cycles.": " Los dispensadores despejados solo se aplican con 2+ ciclos.",
    " Uses native Warped calculations; optimisation uses Crimson calculations.":
        " Usa cálculos nativos de necelio distorsionado; la optimización usa cálculos de necelio carmesí.",
    "Uses native Warped calculations; optimisation uses Crimson calculations.":
        "Usa cálculos nativos de necelio distorsionado; la optimización usa cálculos de necelio carmesí.",
    "Uses native Warped calculations (it just takes a bit longer versus Crimson).":
        "Usa cálculos nativos de necelio distorsionado (solo tarda un poco más que con carmesí).",
    "(it just takes a bit longer versus Crimson)": "(solo tarda un poco más que con carmesí)",
    "Place dispensers on the grid to see timing. Light is the fastest baseline model (1x).":
        "Coloca dispensadores en la cuadrícula para ver los tiempos. Light es el modelo base más rápido (1x).",
    "Place dispensers on the grid to see timing. Kirkwood is ~5-30x slower than Light.":
        "Coloca dispensadores en la cuadrícula para ver los tiempos. Kirkwood es ~5-30x más lento que Light.",
    "Place dispensers on the grid to see timing. Exact Tracking runs full 2^N overlap math (exponential in cluster size; ~2-10x slower than Light for small clusters).":
        "Coloca dispensadores en la cuadrícula para ver los tiempos. Exact Tracking ejecuta el cálculo completo de solapamientos 2^N (exponencial según el tamaño del grupo; ~2-10x más lento que Light en grupos pequeños).",
    "Light (Fast)": "Light (rápido)",
    "Fastest baseline model (1x speed).": "Modelo base más rápido (velocidad 1x).",
    "Captures overlapping foliage correlations; ~5-30x slower than Light.":
        "Capta las correlaciones de foliage solapado; ~5-30x más lento que Light.",
    "Exact Tracking (2^N, exponential in overlap size; compare with Light/Kirkwood).":
        "Exact Tracking (2^N, exponencial según el tamaño del solapamiento; compáralo con Light/Kirkwood).",
    "Foliage Model: Native Warped": "Modelo de Foliage: distorsionado nativo",
    "Foliage Model: Light (Fast)": "Modelo de Foliage: Light (rápido)",
    "Foliage Model: Kirkwood": "Modelo de Foliage: Kirkwood",
    "Fastest updates; slightly less accurate when dispensers overlap.":
        "Actualizaciones más rápidas; algo menos preciso cuando los dispensadores se solapan.",
    "Captures multi-dispenser overlap correlations accurately.":
        "Capta con precisión las correlaciones de solapamiento entre varios dispensadores.",
    "100% exact foliage math (exponential in overlap size; check estimated time above).":
        "Cálculo de foliage 100 % exacto (exponencial según el tamaño del solapamiento; consulta el tiempo estimado arriba).",

    # ------------------------------------------------------------------ Playerless: progress / dialogs
    "Using native Warped evaluation • ": "Usando evaluación nativa de necelio distorsionado • ",
    "Paused • ": "En pausa • ",
    "Paused • Optimisation paused...": "En pausa • Optimización en pausa...",
    "Starting optimisation...": "Iniciando optimización...",
    "Resuming optimisation...": "Reanudando optimización...",
    "Cancelling optimisation...": "Cancelando optimización...",
    " (Crimson objective used; Warped metrics shown)": " (se usó el objetivo de carmesí; se muestran métricas de distorsionado)",
    "Cancelled before a feasible layout was found.": "Cancelado antes de encontrar un diseño viable.",
    "No layout found that meets the minimum Net Bone Meal.":
        "No se encontró ningún diseño que alcance el mínimo de polvo de hueso neto.",
    "Optimisation Notice": "Aviso de optimización",
    "Optimisation Error": "Error de optimización",
    "Optimisation Already Running": "Ya hay una optimización en curso",
    "No optimal layout results are available yet. Run Optimise first.":
        "Aún no hay resultados de diseños óptimos. Ejecuta Optimizar primero.",
    "Optimisation complete. No additional matching placements within 0.01% of the best were found; the best layout found has been applied on the grid.":
        "Optimización completada. No se encontraron colocaciones adicionales dentro del 0,01 % del mejor resultado; el mejor diseño encontrado se ha aplicado a la cuadrícula.",
    "Clipboard is empty or does not contain text.": "El portapapeles está vacío o no contiene texto.",
    "Copied layout YAML to clipboard": "YAML del diseño copiado al portapapeles",

    # ------------------------------------------------------------------ Playerless: help dialogs
    "This tool evaluates and optimises dispenser placement and firing order on a platform of nylium to maximise fungus production while satisfying a bone meal efficiency threshold.":
        "Esta herramienta evalúa y optimiza la colocación y el orden de disparo de los dispensadores sobre una plataforma de necelio para maximizar la producción de hongos cumpliendo un umbral de eficiencia de polvo de hueso.",

    # ------------------------------------------------------------------ Heatmap preview
    "Block:": "Bloque:",
    "3D Slice:": "Corte 3D:",
    "3D View:": "Vista 3D:",
    "All": "Todos",
    "All X Slices": "Todos los cortes X",
    "Hide Empty Air (<0.8%)": "Ocultar aire vacío (<0,8 %)",
    "Export Excel...": "Exportar Excel...",
    "Save Image...": "Guardar imagen...",
    "Save Heatmap Preview Image": "Guardar imagen de la vista previa del mapa de calor",
    "Save Error": "Error al guardar",
    "PNG Image": "Imagen PNG",
    "PDF Document": "Documento PDF",
    "SVG Vector": "Vector SVG",
    "Isometric": "Isométrica",
    "Front (Z-Y)": "Frontal (Z-Y)",
    "Side (X-Y)": "Lateral (X-Y)",
    "Top-Down": "Cenital",
    "X Slice Offset (Length)": "Desplazamiento del corte X (largo)",
    "Z Offset (Width)": "Desplazamiento Z (ancho)",
    "Height Y (1-27)": "Altura Y (1-27)",
    "Blocks": "Bloques",
    "Cell Block Chance per Activation": "Probabilidad de bloque por celda y activación",
    "Width Z (Platform 0..W-1)": "Ancho Z (plataforma 0..W-1)",
    "Length X": "Largo X",
    "Height Y": "Altura Y",
    "Height Y Above Nylium": "Altura Y sobre el necelio",
    "No yield": "Sin rendimiento",
    " [Kirkwood approx]": " [aprox. de Kirkwood]",
    "Huge Fungus Heatmap Preview": "Vista previa del mapa de calor de hongo gigante",
    "No active dispensers placed\nClick the grid to place dispensers":
        "No hay dispensadores activos colocados\nHaz clic en la cuadrícula para colocar dispensadores",
    " (Platform)": " (plataforma)",
    " (Overhang)": " (voladizo)",

    # ------------------------------------------------------------------ Chart viewer
    "Actual Size 100%": "Tamaño real 100 %",
    "Fit to Window": "Ajustar a la ventana",
    "Zoom In": "Acercar",
    "Zoom Out": "Alejar",
    "Rotate 90° CW": "Girar 90° a la derecha",
    "Rotate 90°": "Girar 90°",
    "Save As...": "Guardar como...",
    "Next Chart": "Gráfico siguiente",
    "Previous Chart": "Gráfico anterior",
    "Close Viewer": "Cerrar visor",
    "Open in System Viewer": "Abrir en el visor del sistema",
    "Open Photo Window": "Abrir ventana de imagen",
    "Open Selected Chart": "Abrir gráfico seleccionado",
    "Save Copy As...": "Guardar copia como...",
    "Save Copy...": "Guardar copia...",
    "Save Selected Copy...": "Guardar copia seleccionada...",
    "Save Chart Copy As": "Guardar copia del gráfico como",
    "Error Opening Chart": "Error al abrir el gráfico",
    "Error Opening Viewer": "Error al abrir el visor",
    "Error Saving Chart": "Error al guardar el gráfico",
    "Image has invalid dimensions.": "La imagen tiene dimensiones no válidas.",
    "PNG image": "Imagen PNG",
    "JPEG image": "Imagen JPEG",
    "Chart Viewer Help": "Ayuda del visor de gráficos",
    "Chart Viewer Shortcuts": "Atajos del visor de gráficos",
    "Gallery Navigation:\n• Click any chart card to inspect it on the right.\n• Double-click a card or press Enter to open the Photo Window.\n• Filter by category or search captions and notes.\n\nPop-Out Photo Window Shortcuts:\n• Drag image to pan, mousewheel to zoom\n• Left / Right: Previous / Next chart\n• + / -: Zoom in / out\n• 0 / 1: Fit to window / Actual size (100%)\n• R: Rotate 90° clockwise\n• Ctrl+S: Save copy as...\n• Esc: Close viewer":
        "Navegación por la galería:\n• Haz clic en cualquier tarjeta de gráfico para inspeccionarla a la derecha.\n• Haz doble clic en una tarjeta o pulsa Intro para abrir la ventana de imagen.\n• Filtra por categoría o busca en los títulos y las notas.\n\nAtajos de la ventana de imagen emergente:\n• Arrastra la imagen para desplazarla; usa la rueda del ratón para hacer zoom\n• Izquierda / Derecha: gráfico anterior / siguiente\n• + / -: acercar / alejar\n• 0 / 1: ajustar a la ventana / tamaño real (100 %)\n• R: girar 90° a la derecha\n• Ctrl+S: guardar copia como...\n• Esc: cerrar el visor",
    "Filter:": "Filtro:",
    "Filter charts...": "Filtrar gráficos...",
    "Clear": "Borrar",
    "Clear Filters": "Borrar filtros",
    "Notes": "Notas",
    "No chart selected": "Ningún gráfico seleccionado",
    "No preview available": "Vista previa no disponible",
    "No additional notes.": "Sin notas adicionales.",
    "Select a chart from the gallery or adjust your filter.":
        "Selecciona un gráfico de la galería o ajusta el filtro.",
    "No charts match the active category or search filter.":
        "Ningún gráfico coincide con la categoría o el filtro de búsqueda activos.",
    "Different Regions": "Regiones diferentes",
    "Growth & Heights": "Crecimiento y alturas",
    "Regions & VRM": "Regiones y VRM",
    "Spread & Rates": "Dispersión y tasas",
    "Overview of the 7 nether fungus generation regions. Note that the 3rd (light blue) vines layer for the far left tree should be VL1 (dark blue).":
        "Resumen de las 7 regiones de generación de los hongos del Nether. Ten en cuenta que la 3.ª capa de enredaderas (azul claro) del árbol de la izquierda del todo debería ser VL1 (azul oscuro).",
    "Note that the 3rd (light blue), vines layer\nfor the far left tree should be VL1 (dark blue)":
        "Ten en cuenta que la 3.ª capa de enredaderas\n(azul claro) del árbol de la izquierda del todo\ndebería ser VL1 (azul oscuro)",
    "Note that the 3rd (light blue), vines layer for the far left tree should be VL1 (dark blue)":
        "Ten en cuenta que la 3.ª capa de enredaderas (azul claro) del árbol de la izquierda del todo debería ser VL1 (azul oscuro)",
    "Fungus Growth Chance": "Probabilidad de crecimiento del hongo",
    "Growth probability for nether fungi across successive bone-meal attempts.":
        "Probabilidad de crecimiento de los hongos del Nether en intentos sucesivos con polvo de hueso.",
    "Trunk Height Chances": "Probabilidades de altura del tronco",
    "Chance of a certain trunk height being picked after a fungus grows":
        "Probabilidad de que se elija una cierta altura de tronco cuando crece un hongo",
    "Chance of a certain trunk height being picked after a fungus grows.":
        "Probabilidad de que se elija una cierta altura de tronco cuando crece un hongo.",
    "Hat Height Chances": "Probabilidades de altura del Hat",
    "Note the hat height seen in-game is 1 block higher\nthan what's shown in the graph":
        "Ten en cuenta que la altura del Hat que se ve en el juego\nes 1 bloque mayor que la que muestra el gráfico",
    "Probability distribution of fungus hat heights. Note that the hat height seen in-game is 1 block higher than what is shown in the graph.":
        "Distribución de probabilidad de las alturas del Hat del hongo. Ten en cuenta que la altura del Hat que se ve en el juego es 1 bloque mayor que la que muestra el gráfico.",
    "Trunk-Hat Pair Height Chances": "Probabilidades de pares de alturas tronco-Hat",
    "Chance of growing a fungus with a certain trunk and hat height.\nMultiply the hat height chance by the trunk height\nchance on the right to get the total probability":
        "Probabilidad de que crezca un hongo con una cierta altura de tronco y de Hat.\nMultiplica la probabilidad de la altura del Hat por la\nprobabilidad de la altura del tronco de la derecha\npara obtener la probabilidad total",
    "Chance of growing a fungus with a certain trunk and hat height. Multiply the hat height chance by the trunk height chance on the right to get the total probability":
        "Probabilidad de que crezca un hongo con una cierta altura de tronco y de Hat. Multiplica la probabilidad de la altura del Hat por la probabilidad de la altura del tronco de la derecha para obtener la probabilidad total",
    "Chance of growing a fungus with a specific trunk and hat height. Multiply the hat height chance by the trunk height chance on the right to get total probability.":
        "Probabilidad de que crezca un hongo con una altura concreta de tronco y de Hat. Multiplica la probabilidad de la altura del Hat por la probabilidad de la altura del tronco de la derecha para obtener la probabilidad total.",
    "Trunk Efficiency": "Eficiencia del tronco",
    "Percentage of stems harvested per fungi\nas you harvest more layers":
        "Porcentaje de tallos cosechados por hongo\nal cosechar más capas",
    "Percentage of stems harvested per fungus as you harvest more trunk layers.":
        "Porcentaje de tallos cosechados por hongo al cosechar más capas del tronco.",
    "Shroomlight Distribution": "Distribución de brillongos",
    "Probability distribution of total shroomlights generated per huge fungus.":
        "Distribución de probabilidad del total de brillongos generados por hongo gigante.",
    "Shroomlights per Layer": "Brillongos por capa",
    "Average number of shroomlights generated at each vertical Y-layer.":
        "Número medio de brillongos generados en cada capa vertical Y.",
    "Wart Blocks per Layer": "Bloques de verrugas por capa",
    "Average number of wart blocks generated at each vertical Y-layer.":
        "Número medio de bloques de verrugas generados en cada capa vertical Y.",
    "Shroomlight Heatmap": "Mapa de calor de brillongos",
    "3D spatial probability heatmap showing where shroomlights generate around a grown fungus.":
        "Mapa de calor 3D de probabilidad espacial que muestra dónde se generan los brillongos alrededor de un hongo crecido.",
    "Wart Block Heatmap": "Mapa de calor de bloques de verrugas",
    "3D spatial probability heatmap showing where nether wart blocks generate around a grown fungus.":
        "Mapa de calor 3D de probabilidad espacial que muestra dónde se generan los bloques de verrugas del Nether alrededor de un hongo crecido.",
    "Internal Region Heatmap\n(Warts)": "Mapa de calor de la región interna\n(verrugas)",
    "Internal Region Heatmap (Warts)": "Mapa de calor de la región interna (verrugas)",
    "Chance of a wart block generating in just the internal region":
        "Probabilidad de que se genere un bloque de verrugas solo en la región interna",
    "Chance of a wart block generating in just the internal region.":
        "Probabilidad de que se genere un bloque de verrugas solo en la región interna.",
    "External Region Heatmap\n(Shrooms)": "Mapa de calor de la región externa\n(brillongos)",
    "External Region Heatmap (Shrooms)": "Mapa de calor de la región externa (brillongos)",
    "Chance of a shroomlight generating in just the external region":
        "Probabilidad de que se genere un brillongo solo en la región externa",
    "Chance of a shroomlight generating in just the external region.":
        "Probabilidad de que se genere un brillongo solo en la región externa.",
    "Corners Region Heatmap\n(Shrooms)": "Mapa de calor de la región de las esquinas\n(brillongos)",
    "Corners Region Heatmap (Shrooms)": "Mapa de calor de la región de las esquinas (brillongos)",
    "Chance of a shroomlight generating in just the corners region":
        "Probabilidad de que se genere un brillongo solo en la región de las esquinas",
    "Chance of a shroomlight generating in just the corners region.":
        "Probabilidad de que se genere un brillongo solo en la región de las esquinas.",
    "Vines Region Heatmap\n(Warts)": "Mapa de calor de la región de enredaderas\n(verrugas)",
    "Vines Region Heatmap (Warts)": "Mapa de calor de la región de enredaderas (verrugas)",
    "Chance of a wart block generating in just the vines region (no VRM)":
        "Probabilidad de que se genere un bloque de verrugas solo en la región de enredaderas (sin VRM)",
    "Chance of a wart block generating in just the vines region (without VRM).":
        "Probabilidad de que se genere un bloque de verrugas solo en la región de enredaderas (sin VRM).",
    "Wart Blocks per VRM": "Bloques de verrugas por VRM",
    "Additional wart blocks generated per cycle for a\npre-placed VRM wart block placed at that given position":
        "Bloques de verrugas adicionales generados por ciclo para un\nbloque de verrugas VRM colocado previamente en esa posición",
    "Additional wart blocks generated per cycle for a pre-placed VRM wart block at that position.":
        "Bloques de verrugas adicionales generados por ciclo para un bloque de verrugas VRM colocado previamente en esa posición.",
    "Raw Wart Blocks per VRM": "Bloques de verrugas brutos por VRM",
    "Additional wart blocks generated from VRM,\nnot taking into account the wart blocks lost\nvia blocking from the pre-placed wart block":
        "Bloques de verrugas adicionales generados por VRM,\nsin tener en cuenta los bloques de verrugas perdidos\npor el bloqueo del bloque de verrugas colocado previamente",
    "Additional wart blocks generated from VRM without accounting for wart blocks lost via blocking from the pre-placed wart block.":
        "Bloques de verrugas adicionales generados por VRM sin tener en cuenta los bloques de verrugas perdidos por el bloqueo del bloque de verrugas colocado previamente.",
    "Warped Fungi Spread (%)": "Dispersión de hongos distorsionados (%)",
    "Crimson Fungi Spread (%)": "Dispersión de hongos carmesí (%)",
    "Fungus distribution after bone-mealing a 5x5 platform of warped nylium":
        "Distribución de hongos tras aplicar polvo de hueso a una plataforma de 5x5 de necelio distorsionado",
    "Fungus distribution after bone-mealing a 5x5 platform of warped nylium.":
        "Distribución de hongos tras aplicar polvo de hueso a una plataforma de 5x5 de necelio distorsionado.",
    "Fungus distribution after bone-mealing a 5x5 platform of crimson nylium":
        "Distribución de hongos tras aplicar polvo de hueso a una plataforma de 5x5 de necelio carmesí",
    "Fungus distribution after bone-mealing a 5x5 platform of crimson nylium.":
        "Distribución de hongos tras aplicar polvo de hueso a una plataforma de 5x5 de necelio carmesí.",
    "Fungi after X Bone Meals": "Hongos tras X usos de polvo de hueso",
    "Total fungi generated after bone-mealing a 5x5 platform\nof warped vs crimson nylium a repeated amount of times":
        "Total de hongos generados tras aplicar polvo de hueso varias veces\na una plataforma de 5x5 de necelio distorsionado frente a carmesí",
    "Total fungi generated after bone-mealing a 5x5 platform of warped versus crimson nylium a repeated number of times.":
        "Total de hongos generados tras aplicar polvo de hueso varias veces a una plataforma de 5x5 de necelio distorsionado frente a carmesí.",

    # ------------------------------------------------------------------ Misc / optimiser manager
    "Avg Fungi Generated": "Media de hongos generados",
    "Invalid schematic: no regions found in the .litematic file.":
        "Esquema no válido: no se encontraron regiones en el archivo .litematic.",
    "Invalid schematic: empty region bounds.": "Esquema no válido: límites de región vacíos.",
    "Invalid schematic: missing encoded concrete blocks (red, blue, cyan, or light blue concrete) in the 7x27x7 encoding volume.":
        "Esquema no válido: faltan bloques de hormigón de codificación (hormigón rojo, azul, cian o azul claro) en el volumen de codificación de 7x27x7.",
    "Invalid 7x28x7 schematic: missing Crimson or Warped Nylium at center base position (3, 0, 3).":
        "Esquema 7x28x7 no válido: falta necelio carmesí o distorsionado en la posición central de la base (3, 0, 3).",
    "Invalid schematic: unexpected Nylium inside the 7x27x7 concrete encoding volume (check bottom Y alignment).":
        "Esquema no válido: hay necelio inesperado dentro del volumen de codificación de hormigón de 7x27x7 (comprueba la alineación Y inferior).",
    "Cycles must be at least 1.": "Los ciclos deben ser al menos 1.",
    "Branch-and-Bound (Exact) requires at least 1 dispenser.": "Branch-and-Bound (Exact) requiere al menos 1 dispensador.",
    "Platform dimensions must be positive.": "Las dimensiones de la plataforma deben ser positivas.",
    "Branch-and-Bound (Exact) does not support blocked blocks; please use Simulated Annealing.":
        "Branch-and-Bound (Exact) no admite bloques bloqueados; usa Simulated Annealing.",
    "Background job": "Tarea en segundo plano",
}

TEMPLATES: dict[str, str] = {
    "Each playerless nether tree farm core uses a platform of nylium with 1 or more dispensers.\n\n1. Set Length, Width, and Cycles using the - / + buttons or text boxes.\n2. Left-click tiles to place dispensers (in firing order) and check live outputs on the right. Click a placed dispenser's bottom-right order number to swap firing order.\n3. Choose Foliage Model ({}, {}, or {}) and Optimiser Mode (Branch-and-Bound (Exact), Simulated Annealing, or Brute Force) before clicking Optimise.\n4. Use Pause / Resume or Cancel while optimising, and adjust View -> Decimal Places (1-5) at any time.": 'Cada núcleo de granja de árboles del Nether sin jugador usa una plataforma de necelio con 1 o más dispensadores.\n\n1. Ajusta Largo, Ancho y Ciclos con los botones - / + o con los cuadros de texto.\n2. Haz clic izquierdo en las casillas para colocar dispensadores (en orden de disparo) y consulta los resultados en vivo a la derecha. Haz clic en el número de orden de la esquina inferior derecha de un dispensador colocado para intercambiar el orden de disparo.\n3. Elige el modelo de Foliage ({}, {} o {}) y el modo del optimizador (Branch-and-Bound (Exact), Simulated Annealing o Brute Force) antes de pulsar Optimizar.\n4. Usa Pausar / Reanudar o Cancelar mientras optimiza, y ajusta Ver -> Decimales (1-5) en cualquier momento.',
    # ------------------------------------------------------------------ Main menu
    "Background Optimisation Complete — {}": "Optimización en segundo plano completada — {}",
    "Background Optimisation Paused — {}": "Optimización en segundo plano en pausa — {}",
    "Background Optimisation {} — {}": "Optimización en segundo plano {} — {}",
    "Optimising in Background — {}": "Optimizando en segundo plano — {}",
    "Could not open {}:\n{}": "No se pudo abrir {}:\n{}",
    "Version:{}": "Versión:{}",
    "Version: {}": "Versión: {}",

    # ------------------------------------------------------------------ Rates / efficiency / trunk
    "Schematic: {}": "Esquema: {}",
    "Analysing: {}": "Analizando: {}",
    "Could not analyse the selected schematic:\n{}": "No se pudo analizar el esquema seleccionado:\n{}",
    "Could not calculate rates:\n{}": "No se pudieron calcular las tasas:\n{}",
    "Stems per Cycle: {}\nStem Efficiency: {}%": "Tallos por ciclo: {}\nEficiencia de tallos: {} %",
    "layers 1-{}": "capas 1-{}",
    "Please enter whole numbers between 1 and {}.": "Introduce números enteros entre 1 y {}.",
    "Please enter whole numbers between 1 and {} for layer bounds.":
        "Introduce números enteros entre 1 y {} para los límites de capa.",

    # ------------------------------------------------------------------ Playerless
    "Active range: {}–{} (efficient ◀ ▶ max fungi)": "Rango activo: {}–{} (eficiente ◀ ▶ máx. de hongos)",
    "Active threshold: ~{} (efficient ◀ ▶ max fungi)": "Umbral activo: ~{} (eficiente ◀ ▶ máx. de hongos)",
    "An error occurred:\n{}": "Se produjo un error:\n{}",
    "An optimisation is already running ({}).\n\nOnly one optimisation runs at a time so CPU cores and progress tracking stay fast and uncluttered.\nPause, cancel, or wait for the active optimisation to finish first.":
        "Ya hay una optimización en curso ({}).\n\nSolo se ejecuta una optimización a la vez para que los núcleos de la CPU y el seguimiento del progreso sigan siendo rápidos y claros.\nPausa o cancela la optimización activa, o espera a que termine.",
    "Cancelled after {} {} — applied best found ({}){}": "Cancelado tras {} {} — se aplicó el mejor resultado encontrado ({}){}",
    "Could not copy layout to clipboard:\n{}": "No se pudo copiar el diseño al portapapeles:\n{}",
    "Could not load layout:\n{}": "No se pudo cargar el diseño:\n{}",
    "Could not parse clipboard YAML:\n{}": "No se pudo interpretar el YAML del portapapeles:\n{}",
    "Could not save layout:\n{}": "No se pudo guardar el diseño:\n{}",
    "Exported layout to {}": "Diseño exportado a {}",
    "Imported layout: {}": "Diseño importado: {}",
    "Feasible ({} canonical {}).": "Viable ({} {} canónicos).",
    "Foliage at ({}, {})": "Foliage en ({}, {})",
    "{} Fungi at ({}, {})": "Hongos {} en ({}, {})",
    "{} Fungi Produced": "Hongos {} producidos",
    "  • {} Fungi": "  • Hongos {}",
    "Foliage Model: {}": "Modelo de Foliage: {}",
    "Native Warped ({})": "Distorsionado nativo ({})",
    "Light ({})": "Light ({})",
    "Kirkwood ({})": "Kirkwood ({})",
    "Exact Tracking ({})": "Exact Tracking ({})",
    "{} (it just takes a bit longer versus Crimson)": "{} (solo tarda un poco más que con carmesí)",
    "Page {} / {} (#{}–#{} of {})": "Página {} / {} (#{}–#{} de {})",
    "Position {}{}{}  •  {} {}": "Posición {}{}{}  •  {} {}",
    "Simulated Annealing runs timed cooling for {}.": "Simulated Annealing realiza un enfriamiento temporizado durante {}.",
    "Simulated Annealing runs timed cooling for {} (recommended).": "Simulated Annealing realiza un enfriamiento temporizado durante {} (recomendado).",
    "{}\n\nRun Simulated Annealing for {} instead?": "{}\n\n¿Ejecutar en su lugar Simulated Annealing durante {}?",
    "{}Starting Branch-and-Bound (Exact)...": "{}Iniciando Branch-and-Bound (Exact)...",
    "{}Starting Simulated Annealing ({})...": "{}Iniciando Simulated Annealing ({})...",
    "Using native Warped evaluation • Starting Simulated Annealing ({})...": "Usando evaluación nativa de necelio distorsionado • Iniciando Simulated Annealing ({})...",
    "{}x{} {} platform  •  {} {}  •  {} {}  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter":
        "Plataforma {}x{} {}  •  {} {}  •  {} {}  •  Agrupados por posición  •  Números sin etiqueta / compartidos y flechas verdes = el orden no importa",
    "{}Checked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}":
        "{}Comprobados {} / ~{} diseños ({} %)  •  {} transcurridos, {}  •  Mejor: {}",
    "{} complete: {} {} checked, best {}{}": "{} completado — comprobados: {} {}, mejor {}{}",
    "{} Unique Optimal Layout{}{}{}": "{} diseño{} de rendimiento óptimo, sin repetir{}{}",
    " ({} Position{})": " ({} casilla{})",
    "  •  Optimal: {} {} Fungi": "  •  Óptimo: {} hongos {}",
    "Positions ({})": "Posiciones ({})",
    "Pos {} ({})\n{}": "Pos. {} ({})\n{}",
    "Pos {} ({})": "Pos. {} ({})",
    "#{} (Pos {})": "#{} (Pos. {})",

    # ------------------------------------------------------------------ Optimiser manager
    "Optimisation error: {}": "Error de optimización: {}",
    "~{}h {}m left": "~{} h {} min restantes",
    "~{}m {}s left": "~{} min {} s restantes",
    "~{}s left": "~{} s restantes",

    # ------------------------------------------------------------------ Heatmap preview
    "Selected Slice X = {}": "Corte X seleccionado = {}",
    "Peak Slice X = {}": "Corte X máximo = {}",
    "Centre Slice X = {}": "Corte X central = {}",
    "Expected Total: {} / run": "Total esperado: {} / ejecución",
    "Generated: {}  ({} @ {}% Blast Eff.)": "Generado: {}  ({} con {} % de Blast-efic.)",
    "3D Sliced Heatmap ({})  •  Drag to Rotate": "Mapa de calor 3D en cortes ({})  •  Arrastra para girar",
    "Top-Down Column Yield  •  Max Col: {}": "Rendimiento por columna (vista cenital)  •  Col. máx.: {}",
    "Peak Y={} ({})": "Y máx.={} ({})",
    "Height Profile Y (1-27)  •  {}": "Perfil de altura Y (1-27)  •  {}",
    "Huge Fungus {} Heatmap Preview": "Vista previa del mapa de calor de hongo gigante: {}",
    "{}x{} {} Platform  •  {} {}  •  {} {}  •  Model: {}{}  •  {}  •  Peak Cell: {}%":
        "Plataforma {}x{} {}  •  {} {}  •  {} {}  •  Modelo: {}{}  •  {}  •  Celda máx.: {} %",

    # ------------------------------------------------------------------ Chart viewer
    "Category: {}": "Categoría: {}",
    "Chart {} / {}": "Gráfico {} / {}",
    "{} / {} charts": "{} / {} gráficos",
    "Fit ({}%)": "Ajustar ({} %)",
    "{} × {} px": "{} × {} px",
    "Chart Viewer — {}": "Visor de gráficos — {}",

    # Help text whose Foliage Model names are interpolated at runtime
    "Each playerless nether tree farm core uses a platform of nylium with 1 or more dispensers.\n\n1. Set Length, Width, and Cycles using the - / + buttons or text boxes.\n2. Left-click tiles to place dispensers (in firing order) and check live outputs on the right. Click a placed dispenser's bottom-right order number to swap firing order.\n3. Choose Foliage Model ({}, {}, or {}) and Optimiser Mode (Branch-and-Bound (Exact) or Simulated Annealing) before clicking Optimise.\n4. Use Pause / Resume or Cancel while optimising, and adjust View -> Decimal Places (1-5) at any time.":
        "Cada núcleo de granja de árboles del Nether sin jugador usa una plataforma de necelio con 1 o más dispensadores.\n\n1. Ajusta Largo, Ancho y Ciclos con los botones - / + o con los cuadros de texto.\n2. Haz clic izquierdo en las casillas para colocar dispensadores (en orden de disparo) y consulta los resultados en vivo a la derecha. Haz clic en el número de orden de la esquina inferior derecha de un dispensador colocado para intercambiar el orden de disparo.\n3. Elige el modelo de Foliage ({}, {} o {}) y el modo del optimizador (Branch-and-Bound (Exact) o Simulated Annealing) antes de pulsar Optimizar.\n4. Usa Pausar / Reanudar o Cancelar mientras optimiza, y ajusta Ver -> Decimales (1-5) en cualquier momento.",

    # ------------------------------------------------------------------ Runtime-formatted help text
    "Created: May 11, 2023\n{}\nMade by: ncolyer": "Creado: 11 de mayo de 2023\n{}\nHecho por: ncolyer",
    "Bone Meal (WB ÷ {}) / Fungus": "Polvo de hueso (BV ÷ {}) / hongo",
    "Restrict optimal layouts to meet a bone meal self-sustainability threshold.\nDouble-click the slider to reset to {}.":
        "Limita los diseños óptimos a los que cumplan un umbral de autosuficiencia de polvo de hueso.\nHaz doble clic en el control deslizante para restablecerlo a {}.",
    "Bone meal spent by the nylium dispensers that creates the fungi.\nFactors in {}% of bone meal retrieved from composting excess foliage.":
        "Polvo de hueso gastado por los dispensadores de necelio que crean los hongos.\nTiene en cuenta el {} % del polvo de hueso recuperado al compostar el exceso de foliage.",
    "Branch-and-Bound finds the guaranteed best layout by searching with Kirkwood and checking top layouts with {}.":
        "Branch-and-Bound encuentra el mejor diseño garantizado buscando con Kirkwood y comprobando los mejores diseños con {}.",
    "Searches with Kirkwood, then checks top layouts with {}.":
        "Busca con Kirkwood y luego comprueba los mejores diseños con {}.",
    " Verifies top layouts with {}.": " Verifica los mejores diseños con {}.",
    "Exact Tracking calculation is slow ({}) for this overlap size.":
        "El cálculo Exact Tracking es lento ({}) para este tamaño de solapamiento.",
    "Estimated optimisation time for current layout: {}":
        "Tiempo de optimización estimado para el diseño actual: {}",
    "Estimated optimisation time for current layout: {} (will take a while)":
        "Tiempo de optimización estimado para el diseño actual: {} (tardará un rato)",
    'Optimisation complete: found 1 optimal layout.':
        'Optimización completada: se encontró 1 diseño óptimo.',
    "Heatmap preview saved to:\n{}": "Vista previa del mapa de calor guardada en:\n{}",
    "Could not save preview image:\n{}": "No se pudo guardar la imagen de la vista previa:\n{}",
    "Could not render heatmap preview:\n{}": "No se pudo generar la vista previa del mapa de calor:\n{}",
    "Heatmaps successfully exported to:\n{}": "Mapas de calor exportados correctamente a:\n{}",
    "Could not open chart image:\n{}": "No se pudo abrir la imagen del gráfico:\n{}",
    "Could not open in system viewer:\n{}": "No se pudo abrir en el visor del sistema:\n{}",
    "Could not save chart copy:\n{}": "No se pudo guardar la copia del gráfico:\n{}",
}

# Tool name and navigation help (later entries override the ones above)
TRANSLATIONS.update({
    'Left-click any tool: Open inside the main window\nMiddle-click or Ctrl+Left-click any tool: Open in a separate window\nMouse back button or Alt+Left: Return to the menu\nMouse forward button or Alt+Right: Reopen the last tool': 'Clic izquierdo en una herramienta: abrirla dentro de la ventana principal\nClic central o Ctrl+clic izquierdo en una herramienta: abrirla en una ventana aparte\nBotón atrás del ratón o Alt+Izquierda: volver al menú\nBotón adelante del ratón o Alt+Derecha: reabrir la última herramienta',
    'Playerless Core Tools': 'Herramientas de núcleo sin jugador',
})

# Optimiser availability and Exact Tracking search messages
TRANSLATIONS.update({
    'Branch-and-Bound does not support blocked blocks; switch Optimiser to Brute Force or Simulated Annealing.': 'Branch-and-Bound no admite bloques bloqueados; cambia el optimizador a Brute Force o Simulated Annealing.',
    'Branch-and-Bound does not support blocked blocks; switch Optimiser to Brute Force.': 'Branch-and-Bound no admite bloques bloqueados; cambia el optimizador a Brute Force.',
    'Branch-and-Bound searches for the best layout (ignores Run Time).': 'Branch-and-Bound busca el mejor diseño (ignora el tiempo de ejecución).',
    'Works out all correlation sets (can be very slow).': 'Calcula todos los conjuntos de correlación (puede ser muy lento).',
    'Brute Force evaluates every layout and firing order. Works out all correlation sets (can be very slow).': 'Brute Force evalúa cada diseño y orden de disparo. Calcula todos los conjuntos de correlación (puede ser muy lento).',
    'Foliage Model: Exact Tracking (2^N, Very Slow)': 'Modelo de Foliage: Exact Tracking (2^N, muy lento)',
    'Foliage Model: Kirkwood (accurate but slower)': 'Modelo de Foliage: Kirkwood (preciso pero más lento)',
    'Foliage Model: Light (Native Warped)': 'Modelo de Foliage: Light (distorsionado nativo)',
    'Simulated Annealing with Kirkwood does not support blocked blocks yet.': 'Simulated Annealing con Kirkwood todavía no admite bloques bloqueados.',
    'Blocked Blocks Not Supported': 'Bloques bloqueados no admitidos',
    'Native Warped uses Simulated Annealing (which tries different firing orders across runs), so it shows a subset of optimal layouts rather than all of them. Branch-and-Bound (Exact) is not available for Warped yet. Crimson also produces more fungi for most multi-dispenser/multi-cycle layouts.': 'El cálculo nativo para necelio distorsionado usa Simulated Annealing (que prueba distintos órdenes de disparo en cada ejecución), por lo que muestra un subconjunto de los diseños óptimos en lugar de todos. Branch-and-Bound (Exact) todavía no está disponible para necelio distorsionado. Además, el necelio carmesí produce más hongos en la mayoría de los diseños con varios dispensadores o varios ciclos.',
})

# Foliage model limits
TRANSLATIONS.update({
    'Brute Force evaluates every layout and firing order. Uses native Warped calculations.': 'Brute Force evalúa todos los diseños y órdenes de disparo. Usa los cálculos nativos de distorsionado.',
    'Exact Tracking does not support cleared dispensers yet; switch Foliage Model to Light.': 'Exact Tracking todavía no admite dispensadores despejados; cambia el modelo de Foliage a Light.',
    'Kirkwood does not support blocked blocks or cleared dispensers yet; switch Foliage Model to Light.': 'Kirkwood todavía no admite bloques bloqueados ni dispensadores despejados; cambia el modelo de Foliage a Light.',
    'Kirkwood does not support blocked blocks yet; switch Foliage Model to Light or Exact Tracking.': 'Kirkwood todavía no admite bloques bloqueados; cambia el modelo de Foliage a Light o Exact Tracking.',
    'Kirkwood does not support cleared dispensers yet; switch Foliage Model to Light.': 'Kirkwood todavía no admite dispensadores despejados; cambia el modelo de Foliage a Light.',
    'Neither Branch-and-Bound nor Kirkwood supports blocked blocks yet; switch Optimiser to Brute Force or Simulated Annealing and Foliage Model to Light or Exact Tracking.': 'Ni Branch-and-Bound ni Kirkwood admiten bloques bloqueados todavía; cambia el optimizador a Brute Force o Simulated Annealing y el modelo de Foliage a Light o Exact Tracking.',
    'Unavailable because:': 'No disponible porque:',
    'Cycles must be 2 or more.': 'Los ciclos deben ser 2 o más.',
    'Branch-and-Bound (Exact) does not support cleared dispensers yet.': 'Branch-and-Bound (Exact) todavía no admite dispensadores despejados.',
    'The Exact Tracking foliage model does not support cleared dispensers yet.': 'El modelo de Foliage Exact Tracking todavía no admite dispensadores despejados.',
    'The Kirkwood foliage model does not support cleared dispensers yet.': 'El modelo de Foliage Kirkwood todavía no admite dispensadores despejados.',
    'Foliage model unavailable for this layout': 'Modelo de Foliage no disponible para este diseño',
    'Foliage Model Unavailable': 'Modelo de Foliage no disponible',
    'Uses native Warped calculations.': 'Usa los cálculos nativos de distorsionado.',
    'Warped is optimised with Simulated Annealing or Brute Force using native Warped calculations. Annealing tries different firing orders across runs, so it shows a subset of optimal layouts. Branch-and-Bound (Exact) is not available for Warped yet. Crimson also produces more fungi for most multi-dispenser/multi-cycle layouts.': 'El necelio distorsionado se optimiza con Simulated Annealing o Brute Force usando sus cálculos nativos. Annealing prueba distintos órdenes de disparo en cada ejecución, por lo que muestra un subconjunto de los diseños óptimos. Branch-and-Bound (Exact) todavía no está disponible para necelio distorsionado. Además, el necelio carmesí produce más hongos en la mayoría de los diseños con varios dispensadores o varios ciclos.',
})

# Foliage model descriptions
TRANSLATIONS.update({
    'Light uses fast uncorrelated math; slightly less accurate when dispensers overlap.': 'Light usa cálculos rápidos sin correlación; algo menos preciso cuando los dispensadores se solapan.',
    'Light uses fast uncorrelated math; slightly less accurate when dispensers overlap. Brute Force evaluates every layout and firing order.': 'Light usa cálculos rápidos sin correlación; algo menos preciso cuando los dispensadores se solapan. Brute Force evalúa todos los diseños y órdenes de disparo.',
    'Kirkwood uses multi-dispenser overlap correlations accurately.': 'Kirkwood usa con precisión las correlaciones de solapamiento entre varios dispensadores.',
    'Kirkwood uses multi-dispenser overlap correlations accurately. Brute Force evaluates every layout and firing order.': 'Kirkwood usa con precisión las correlaciones de solapamiento entre varios dispensadores. Brute Force evalúa todos los diseños y órdenes de disparo.',
    'Exact Tracking works out all correlation sets (can be very slow).': 'Exact Tracking calcula todos los conjuntos de correlación (puede ser muy lento).',
    'Exact Tracking works out all correlation sets (can be very slow). Brute Force evaluates every layout and firing order.': 'Exact Tracking calcula todos los conjuntos de correlación (puede ser muy lento). Brute Force evalúa todos los diseños y órdenes de disparo.',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson).': 'Light usa los cálculos nativos de distorsionado (solo tarda un poco más que en carmesí).',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson). Brute Force evaluates every layout and firing order.': 'Light usa los cálculos nativos de distorsionado (solo tarda un poco más que en carmesí). Brute Force evalúa todos los diseños y órdenes de disparo.',
})

# Light/Kirkwood wording and blocked block limits
TRANSLATIONS.update({
    'Light model is faster but slightly less accurate when dispensers overlap.': 'El modelo Light es más rápido pero algo menos preciso cuando los dispensadores se solapan.',
    'Kirkwood deals with multi-dispenser correlations accurately.': 'Kirkwood maneja con precisión las correlaciones entre varios dispensadores.',
    'Branch-and-Bound does not support blocked blocks yet, nor does this foliage model; switch Optimiser to Brute Force or Simulated Annealing and Foliage Model to Light.': 'Branch-and-Bound todavía no admite bloques bloqueados, ni tampoco este modelo de Foliage; cambia el optimizador a Brute Force o Simulated Annealing y el modelo de Foliage a Light.',
    'Kirkwood does not support blocked blocks yet; switch Foliage Model to Light.': 'Kirkwood todavía no admite bloques bloqueados; cambia el modelo de Foliage a Light.',
    'Exact Tracking does not support blocked blocks yet; switch Foliage Model to Light.': 'Exact Tracking todavía no admite bloques bloqueados; cambia el modelo de Foliage a Light.',
    'Exact Tracking does not support blocked blocks or cleared dispensers yet; switch Foliage Model to Light.': 'Exact Tracking todavía no admite bloques bloqueados ni dispensadores despejados; cambia el modelo de Foliage a Light.',
    'Light model is faster but slightly less accurate when dispensers overlap. Brute Force evaluates every layout and firing order.': 'El modelo Light es más rápido pero algo menos preciso cuando los dispensadores se solapan. Brute Force evalúa todos los diseños y órdenes de disparo.',
    'Kirkwood deals with multi-dispenser correlations accurately. Brute Force evaluates every layout and firing order.': 'Kirkwood maneja con precisión las correlaciones entre varios dispensadores. Brute Force evalúa todos los diseños y órdenes de disparo.',
})

# Main menu tools and footer
TRANSLATIONS.update({
    'Playerful Core Tools': 'Herramientas de núcleo con jugador',
    'Dual Core Tools': 'Herramientas de núcleo dual',
    'Ncore VUNTF Tools': 'Herramientas Ncore VUNTF',
    'Coming soon!': '¡Próximamente!',
    'Created by ncolyer 2023': 'Creado por ncolyer en 2023',
})

TRANSLATIONS.update({
    "Fit": "Ajustar",
    "Left": "Izquierda",
    "Right": "Derecha",
    "Rates if growth dispenser triggers first": "Producción si el dispensador de crecimiento se activa primero",
    "Fungi grown/h:": "Hongos crecidos/h:",
    "Clipboard does not contain a valid YAML layout.": "El portapapeles no contiene un diseño YAML válido.",
    "~0s left": "quedan ~0s",
    "≥ 50 hours left (too long!!)": "quedan ≥ 50 horas (¡¡demasiado!!)",
    "estimating...": "estimando...",
})

TEMPLATES.update({
    "Background Optimisation Cancelled — {}": "Optimización en segundo plano cancelada — {}",
    "Background Optimisation Error — {}": "Error en la optimización en segundo plano — {}",
})

TRANSLATIONS.update({
    'Branch-and-Bound (Exact) does not support blocked blocks; please use Brute Force or Simulated Annealing.': 'Branch-and-Bound (Exact) no admite bloques bloqueados; usa Brute Force o Simulated Annealing.',
    'Light model is faster but slightly less accurate when dispensers overlap. Cleared dispensers only apply on 2+ cycles.': 'El modelo Light es más rápido pero algo menos preciso cuando los dispensadores se solapan. Los dispensadores despejados solo se aplican con 2 o más ciclos.',
    'Light model is faster but slightly less accurate when dispensers overlap. Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'El modelo Light es más rápido pero algo menos preciso cuando los dispensadores se solapan. Brute Force evalúa todos los diseños y órdenes de disparo. Los dispensadores despejados solo se aplican con 2 o más ciclos.',
    'Kirkwood deals with multi-dispenser correlations accurately. Cleared dispensers only apply on 2+ cycles.': 'Kirkwood maneja con precisión las correlaciones entre varios dispensadores. Los dispensadores despejados solo se aplican con 2 o más ciclos.',
    'Kirkwood deals with multi-dispenser correlations accurately. Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'Kirkwood maneja con precisión las correlaciones entre varios dispensadores. Brute Force evalúa todos los diseños y órdenes de disparo. Los dispensadores despejados solo se aplican con 2 o más ciclos.',
    'Exact Tracking works out all correlation sets (can be very slow). Cleared dispensers only apply on 2+ cycles.': 'Exact Tracking calcula todos los conjuntos de correlación (puede ser muy lento). Los dispensadores despejados solo se aplican con 2 o más ciclos.',
    'Exact Tracking works out all correlation sets (can be very slow). Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'Exact Tracking calcula todos los conjuntos de correlación (puede ser muy lento). Brute Force evalúa todos los diseños y órdenes de disparo. Los dispensadores despejados solo se aplican con 2 o más ciclos.',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson). Cleared dispensers only apply on 2+ cycles.': 'Light usa los cálculos nativos de distorsionado (solo tarda un poco más que en carmesí). Los dispensadores despejados solo se aplican con 2 o más ciclos.',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson). Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'Light usa los cálculos nativos de distorsionado (solo tarda un poco más que en carmesí). Brute Force evalúa todos los diseños y órdenes de disparo. Los dispensadores despejados solo se aplican con 2 o más ciclos.',
})

TEMPLATES.update({
    'Brute Force complete: {} layouts checked, best {}': 'Brute Force completado: {} diseños comprobados, mejor {}',
})

TRANSLATIONS.update({
    'Export Schematic...': 'Exportar esquema...',
    'Export Schematic': 'Exportar esquema',
    'Place at least one dispenser first.': 'Coloca primero al menos un dispensador.',
})

TEMPLATES.update({
    'Exported schematic to {}': 'Esquema exportado a {}',
    'Could not save schematic:\n{}': 'No se pudo guardar el esquema:\n{}',
})

TRANSLATIONS.update({
    'Download': 'Descargar',
})

TEMPLATES.update({
    'Simulated Annealing runs timed cooling for {} (recommended: {}).': 'Simulated Annealing realiza un enfriamiento temporizado durante {} (recomendado: {}).',
    'Stemlight {} is available!': '¡Stemlight {} ya está disponible!',
})

TRANSLATIONS.update({
    'Update available': 'Actualización disponible',
    'Not now': 'Ahora no',
})

TEMPLATES.update({
    'You now have {}.': 'Ahora tienes la {}.',
})

TRANSLATIONS.update({
    'Update Now': 'Actualizar ahora',
    'Skip this version': 'Omitir esta versión',
})

TRANSLATIONS.update({
    'Coming soon™!': '¡Próximamente™!',
})

TRANSLATIONS.update({
    'Annealing complete — checking for other optimal layouts...': 'Annealing completado: buscando otros diseños óptimos...',
})

TEMPLATES.update({
    'Search finished: {} unique optimal layout found.': 'Búsqueda terminada: {} diseño óptimo único encontrado.',
    'Search finished: {} unique optimal layouts found.': 'Búsqueda terminada: {} diseños óptimos únicos encontrados.',
    'Searching for other optimal layouts ({}%): {} checked • {} unique layout found': 'Buscando otros diseños óptimos ({}%): {} comprobados • {} diseño único encontrado',
    'Searching for other optimal layouts ({}%): {} checked • {} unique layouts found': 'Buscando otros diseños óptimos ({}%): {} comprobados • {} diseños únicos encontrados',
})

TRANSLATIONS.update({
    's': 's',
    'min': 'min',
    'hr': 'h',
})

TRANSLATIONS.update({
    'Copy': 'Copiar',
    'Copy All': 'Copiar todo',
})

TRANSLATIONS.update({
    'Live': 'En vivo',
    'Live Search': 'Búsqueda en vivo',
    'Trying now': 'Probando ahora',
    'Best so far': 'Lo mejor hasta ahora',
    'Score over time': 'Puntuación a lo largo del tiempo',
    'Past bests': 'Mejores anteriores',
    'Searching': 'Buscando',
    'Finished': 'Terminado',
    'Following search': 'Siguiendo la búsqueda',
    'Waiting for the first layout...': 'Esperando el primer diseño...',
    "Skipped: these positions can't beat the best": 'Omitido: estas posiciones no pueden superar al mejor',
    'Matches the best': 'Iguala al mejor',
    'behind the best': 'por debajo del mejor',
    'compared with your starting layout': 'respecto a tu diseño inicial',
    'your starting layout': 'tu diseño inicial',
})

TRANSLATIONS.update({
    'Only layouts costing less bone meal per fungus than this can be the best:': 'Solo pueden ser el mejor los diseños cuyo coste de polvo de hueso por hongo sea menor que:',
    'Bone meal per fungus:': 'Polvo de hueso por hongo:',
    'More fungi than the best, but over the bone meal limit': 'Más hongos que el mejor, pero supera el límite de polvo de hueso',
    "Over the bone meal limit, so it doesn't count": 'Supera el límite de polvo de hueso, así que no cuenta',
})

TRANSLATIONS.update({
    'Open Live View When Optimising': 'Abrir la vista en vivo al optimizar',
    'Dots: layouts being tried': 'Puntos: diseños que se prueban',
    'Tried, within the limit': 'Probado, dentro del límite',
    'Tried, over the limit': 'Probado, por encima del límite',
})

TRANSLATIONS.update({
    'Click Cancel again to stop (Shift+click skips this)': 'Pulsa Cancelar otra vez para detener (Mayús+clic lo omite)',
})

TRANSLATIONS.update({
    'Brighter blocks are more likely to be filled.': 'Los bloques más brillantes tienen más probabilidad de llenarse.',
    'A blue dispenser is a cleared one: its block is emptied between cycles.': 'Un dispensador azul está despejado: su bloque se vacía entre ciclos.',
    'Show all searches at once': 'Mostrar todas las búsquedas a la vez',
})

TRANSLATIONS.update({
    'No VRM': 'Sin VRM',
    'Not harvested': 'No se recoge',
    'Each layer seen from above (X to the right, Z downwards), counted up from just above the nylium. The outlined centre is the trunk. Scroll, click or use the arrow keys to change layer.': 'Cada capa vista desde arriba (X hacia la derecha, Z hacia abajo), contando hacia arriba desde justo encima del nylium. El centro recuadrado es el tronco. Usa la rueda, haz clic o usa las flechas para cambiar de capa.',
})

TEMPLATES.update({
    'Layer {} of {}': 'Capa {} de {}',
})

TRANSLATIONS.update({
    'Each layer seen from above (X to the right, Z downwards), counted up from just above the nylium. The outlined centre is the trunk. Scroll, click or use the arrow keys to change layer.': 'Cada capa vista desde arriba (X hacia la derecha, Z hacia abajo), contando hacia arriba desde justo encima del necelio. El centro recuadrado es el tronco. Usa la rueda, haz clic o usa las flechas para cambiar de capa.',
})

TRANSLATIONS.update({
    'Research': 'Investigación',
    'Starting Branch-and-Bound (Exact) on the GPU...': 'Iniciando Branch-and-Bound (Exact) en la GPU...',
    'Starting Brute Force on the GPU...': 'Iniciando Brute Force en la GPU...',
    "Using native Warped evaluation • Starting Brute Force...": "Usando evaluación nativa de necelio distorsionado • Iniciando Brute Force...",
    "Using native Warped evaluation • Starting Brute Force on the GPU...": "Usando evaluación nativa de necelio distorsionado • Iniciando Brute Force en la GPU...",
})

TEMPLATES.update({
    'GPU unavailable ({}), using the CPU': 'GPU no disponible ({}), usando la CPU',
})

TEMPLATES.update({
    'GPU • {}\nChecked {} / {} positions ({}%)  •  {} elapsed, {}  •  Pruned: {}  •  Best: {}': 'GPU • {}\nComprobadas {} / {} posiciones ({} %)  •  {} transcurridos, {}  •  Podadas: {}  •  Mejor: {}',
    'GPU • Checked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': 'GPU • Comprobados {} / ~{} diseños ({} %)  •  {} transcurridos, {}  •  Mejor: {}',
    'GPU • {}\nChecked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': 'GPU • {}\nComprobados {} / ~{} diseños ({} %)  •  {} transcurridos, {}  •  Mejor: {}',
})

TRANSLATIONS.update({
    'Optimisation complete. No other equally optimal placements were found; the best layout found has been applied on the grid.': 'Optimización completada. No se encontraron otras colocaciones igual de óptimas; el mejor diseño encontrado se ha aplicado a la cuadrícula.',
})

TEMPLATES.update({
})

TRANSLATIONS.update({
    'Auto': 'Auto',
    'Slow': 'Lento',
    'Fast': 'Rápido',
    'Rolling average': 'Media móvil',
    'Score over time trendline': 'Línea de tendencia de la puntuación',
    'Roll-through speed': 'Velocidad de rotación',
    'S-curve fit': 'Ajuste en S',
    'Log fit': 'Ajuste logarítmico',
})

TRANSLATIONS.update({
    'Use NVIDIA GPU':
        'Usar GPU NVIDIA',
    'Research Edition':
        'Edición de investigación',
    'Use NVIDIA GPU (needs the Research Edition)':
        'Usar GPU NVIDIA (requiere la Edición de investigación)',
    'What Does the GPU Do?':
        '¿Para qué sirve la GPU?',
    "Optimise looks for the dispenser positions and firing order that grow the most fungi. Even a small platform has millions of possible layouts, and each has to be worked out separately.\n\nNormally your processor (CPU) does this on a handful of cores. A graphics card (GPU) has thousands of small cores that can do the same sum on many layouts at once, so the Research Edition can hand it that part of the work.\n\nThe GPU scores every firing order for a large batch of dispenser positions together, using fast, slightly rounded numbers. The CPU then works out the few best again at full precision, so you get the same answer as without the GPU, only sooner on large searches.\n\nIt is used on large searches with Branch-and-Bound (Exact) or Brute Force, with the Light or Kirkwood foliage model and 2 to 10 dispensers (on Warped nylium, Brute Force only). Blocked blocks, cleared dispensers and the model options are all supported. Exact Tracking and Simulated Annealing run on the CPU as usual.\n\nYou need an NVIDIA graphics card and the Research Edition, and can turn it on or off with Config -> Use NVIDIA GPU. If the GPU can't be used, the progress line says why for a few seconds and the search carries on with the CPU.":
        'Optimizar busca las posiciones y el orden de disparo de los dispensadores que hacen crecer más hongos. Incluso una plataforma pequeña tiene millones de diseños posibles, y cada uno hay que calcularlo por separado.\n\nNormalmente lo hace el procesador (CPU) con unos pocos núcleos. Una tarjeta gráfica (GPU) tiene miles de núcleos pequeños que pueden hacer el mismo cálculo en muchos diseños a la vez, así que la Edición de investigación puede encargarle esa parte del trabajo.\n\nLa GPU puntúa a la vez todos los órdenes de disparo de un gran lote de posiciones, con números rápidos y algo redondeados. Después la CPU vuelve a calcular los pocos mejores con precisión completa, así que obtienes la misma respuesta que sin la GPU, solo que antes en búsquedas grandes.\n\nSe usa en búsquedas grandes con Branch-and-Bound (Exact) o Brute Force, con el modelo de foliage Light o Kirkwood y de 2 a 10 dispensadores (en nylium Warped, solo Brute Force). Se admiten bloques bloqueados, dispensadores despejados y las opciones del modelo. Exact Tracking y Simulated Annealing se ejecutan en la CPU como siempre.\n\nNecesitas una tarjeta gráfica NVIDIA y la Edición de investigación, y puedes activarla o desactivarla en Configuración -> Usar GPU NVIDIA. Si la GPU no se puede usar, la línea de progreso explica el motivo durante unos segundos y la búsqueda continúa con la CPU.',
})

TRANSLATIONS.update({
    'Ball on a hill':
        'Bola en una colina',
    'Ball on a hill (lower is better)':
        'Bola en una colina (más abajo es mejor)',
    'Hot':
        'Caliente',
    'Cold':
        'Frío',
})

TEMPLATES.update({
    'Searching with {} optimiser ({})':
        'Buscando con el optimizador {} ({})',
    'Paused: {} optimiser ({})':
        'En pausa: optimizador {} ({})',
    'Finished: {} optimiser ({})':
        'Terminado: optimizador {} ({})',
})

TRANSLATIONS.update({
    'Left-click any tool: Open inside the main window\nMiddle-click or Ctrl+Left-click any tool: Open in a separate window\nNumber keys 1 to 6: Open that tool, or with Ctrl in a separate window\nMouse back button or Alt+Left: Return to the menu\nMouse forward button or Alt+Right: Reopen the last tool':
        'Clic izquierdo en una herramienta: abrirla dentro de la ventana principal\nClic central o Ctrl+clic izquierdo en una herramienta: abrirla en una ventana aparte\nTeclas numéricas 1 a 6: abrir esa herramienta, o con Ctrl en una ventana aparte\nBotón atrás del ratón o Alt+Izquierda: volver al menú\nBotón adelante del ratón o Alt+Derecha: reabrir la última herramienta',
})

TRANSLATIONS.update({
    'A blue dispenser is a cleared one: emptied between cycles, unless a stem jams it (edge only).':
        'Un dispensador azul está despejado: se vacía entre ciclos, salvo que un tallo lo atasque (solo en el borde).',
    "Exact Tracking can't hold this many overlapping dispensers; switch Foliage Model to Kirkwood.":
        'Exact Tracking no puede manejar tantos dispensadores superpuestos; cambia el modelo de Foliage a Kirkwood.',
    "Exact Tracking can't hold this many overlapping cleared dispensers on the edge; switch Foliage Model to Kirkwood.":
        'Exact Tracking no puede manejar tantos dispensadores despejados superpuestos en el borde; cambia el modelo de Foliage a Kirkwood.',
})

TRANSLATIONS.update({
    "A piston clears the foliage off a cleared dispenser's nylium between cycles.\nOn the edge (a side touching the border), a growth dispenser fits beside it. A fungus that generates there has a 40% chance to grow, and its stem then jams the clearing piston until the core resets.\nInside the platform there's no room for one, so it never jams, but its fungi never grow.":
        'Un pistón despeja el necelio de un dispensador despejado entre ciclos.\nEn el borde (con un lado tocando el borde), cabe un dispensador de crecimiento al lado. Un hongo que aparezca ahí tiene un 40% de probabilidad de crecer, y su tallo atasca el pistón despejador hasta que el núcleo se reinicia.\nDentro de la plataforma no hay sitio para uno, así que nunca se atasca, pero sus hongos nunca crecen.',
    "This tool evaluates and optimises dispenser placement and firing order on a platform of nylium to maximise fungus production while satisfying a bone meal efficiency threshold.\n\nCleared dispensers\n\nA piston clears the foliage off a cleared dispenser's nylium between cycles, so it can produce again.\n\nOn the edge (a side touching the platform's border), a growth dispenser fits beside it. A fungus that generates there has a 40% chance to grow each cycle, and its stem then jams the clearing piston, so that dispenser produces nothing more until the core resets after the last cycle.\n\nInside the platform there's no room for a growth dispenser, so it never jams, but its fungi never grow either. Everything it produces is composted.\n\nNot modelled yet: wart blocks from grown fungi filling nearby gaps, and blocked blocks beside a cleared dispenser. On Warped nylium, cleared dispensers are emptied between cycles but the growth dispenser isn't modelled yet.":
        'Esta herramienta evalúa y optimiza la colocación y el orden de disparo de los dispensadores sobre una plataforma de necelio para maximizar la producción de hongos cumpliendo un umbral de eficiencia de polvo de hueso.\n\nDispensadores despejados\n\nUn pistón quita el foliage del necelio de un dispensador despejado entre ciclos, para que pueda volver a producir.\n\nEn el borde (con un lado tocando el borde de la plataforma), cabe un dispensador de crecimiento al lado. Un hongo que aparezca ahí tiene un 40% de probabilidad de crecer en cada ciclo, y su tallo atasca entonces el pistón despejador, así que ese dispensador no produce nada más hasta que el núcleo se reinicia tras el último ciclo.\n\nDentro de la plataforma no hay sitio para un dispensador de crecimiento, así que nunca se atasca, pero sus hongos tampoco crecen nunca. Todo lo que produce se composta.\n\nAún sin modelar: los bloques de verrugas del Nether de hongos crecidos que llenan huecos cercanos, y los bloques bloqueados junto a un dispensador despejado. En necelio distorsionado, los dispensadores despejados se vacían entre ciclos, pero el dispensador de crecimiento aún no está modelado.',
})

TRANSLATIONS.update({
    'Dispenser range:':
        'Rango de dispensadores:',
    'to':
        'a',
    'Shift+click a dispenser: Position Locked, Fully Locked, Unlocked':
        'Mayús+clic en un dispensador: Posición bloqueada, Totalmente bloqueado, Desbloqueado',
    'Shift+click a placed dispenser to cycle its lock:\nUnlocked: nothing is fixed.\nPosition Locked (outline padlock): the block stays put, its firing order and, when cleared dispensers are searched, its cleared state can still change.\nFully Locked (solid padlock): the block and its cleared state stay put, only its firing order can change.':
        'Mayús+clic en un dispensador colocado cambia su bloqueo:\nDesbloqueado: nada queda fijo.\nPosición bloqueada (candado de contorno): el bloque se queda, pero el orden de disparo y, si se buscan dispensadores despejados, su estado despejado aún pueden cambiar.\nTotalmente bloqueado (candado macizo): el bloque y su estado despejado se quedan, solo puede cambiar el orden de disparo.',
    "Search every number of dispensers from the first to the second value and keep the single best layout. Equal to the number placed means no range. It can't go below the number of locked dispensers.":
        'Busca con cada número de dispensadores desde el primer valor hasta el segundo y se queda con el mejor diseño. Igual al número colocado significa sin rango. No puede bajar del número de dispensadores bloqueados.',
    'Shift-click a placed dispenser to lock it. It goes from Unlocked to Position Locked (outline padlock) to Fully Locked (solid padlock) and back. A Position Locked dispenser stays on its block, but its firing order (and its cleared state, when cleared dispensers are searched) can still change. A Fully Locked one keeps its block and its cleared state, and only its firing order can change.':
        'Mayús+clic en un dispensador colocado lo bloquea. Pasa de Desbloqueado a Posición bloqueada (candado de contorno), luego a Totalmente bloqueado (candado macizo) y vuelve. Un dispensador con la posición bloqueada se queda en su bloque, pero su orden de disparo (y su estado despejado, si se buscan dispensadores despejados) aún puede cambiar. Uno totalmente bloqueado conserva su bloque y su estado despejado, y solo puede cambiar su orden de disparo.',
    "Dispenser range searches every number of dispensers from the first value to the second and keeps the one best layout. It can't start below the number of locked dispensers.":
        'El rango de dispensadores busca con cada número de dispensadores desde el primer valor hasta el segundo y se queda con el mejor diseño. No puede empezar por debajo del número de dispensadores bloqueados.',
    'Cleared Dispenser':
        'Dispensador despejado',
    'Edge: grows fungi, can jam':
        'Borde: hace crecer hongos, puede atascarse',
    'Its Fungi':
        'Sus hongos',
    'Counted as grown':
        'Cuentan como crecidos',
    'Inside: foliage only, never jams':
        'Interior: solo foliage, nunca se atasca',
    'Only compost, none grown':
        'Solo compost, no crece ninguno',
    'Emptied between cycles':
        'Se vacía entre ciclos',
    'Growth Dispenser':
        'Dispensador de crecimiento',
    'Not modelled yet on Warped':
        'Aún no modelado en Warped',
    "On the edge (a side touching the platform's border) a growth dispenser fits beside a cleared dispenser. A fungus that generates there has a 40% chance to grow each cycle, and its stem then jams the clearing piston until the core resets. Inside the platform there's no room for one, so it never jams, but its fungi never grow and all its foliage is composted.":
        'En el borde (un lado toca el límite de la plataforma) cabe un dispensador de crecimiento junto a un dispensador despejado. Un hongo que se genera ahí tiene un 40% de probabilidad de crecer cada ciclo, y su tallo atasca entonces el pistón de despeje hasta que el núcleo se reinicia. En el interior de la plataforma no hay sitio para uno, así que nunca se atasca, pero sus hongos nunca crecen y todo su foliage se composta.',
    'A small gold square marks a Fully Locked dispenser, an outlined one a Position Locked dispenser.':
        'Un pequeño cuadrado dorado marca un dispensador totalmente bloqueado y uno con contorno, un dispensador con la posición bloqueada.',
    'More locked dispensers than the fewest dispensers searched.':
        'Más dispensadores bloqueados que el menor número de dispensadores buscado.',
})

TEMPLATES.update({
    "A dispenser can't be placed on a blocked block, but this layout has one at ({}, {}).":
        'Un dispensador no puede colocarse sobre un bloque bloqueado, pero este diseño tiene uno en ({}, {}).',
})

TRANSLATIONS.update({
    'Internal Region Heatmap\n(Shrooms)':
        'Mapa de calor de la región interna\n(brillongos)',
    'Internal Region Heatmap (Shrooms)':
        'Mapa de calor de la región interna (brillongos)',
    'Chance of a shroomlight generating in just the internal region':
        'Probabilidad de que se genere un brillongo solo en la región interna',
    'Chance of a shroomlight generating in just the internal region.':
        'Probabilidad de que se genere un brillongo solo en la región interna.',
    'External Region Heatmap\n(Warts)':
        'Mapa de calor de la región externa\n(verrugas)',
    'External Region Heatmap (Warts)':
        'Mapa de calor de la región externa (verrugas)',
    'Chance of a wart block generating in just the external region':
        'Probabilidad de que se genere un bloque de verrugas solo en la región externa',
    'Chance of a wart block generating in just the external region.':
        'Probabilidad de que se genere un bloque de verrugas solo en la región externa.',
    'Corners Region Heatmap\n(Warts)':
        'Mapa de calor de la región de las esquinas\n(verrugas)',
    'Corners Region Heatmap (Warts)':
        'Mapa de calor de la región de las esquinas (verrugas)',
    'Chance of a wart block generating in just the corners region':
        'Probabilidad de que se genere un bloque de verrugas solo en la región de las esquinas',
    'Chance of a wart block generating in just the corners region.':
        'Probabilidad de que se genere un bloque de verrugas solo en la región de las esquinas.',
    'Weeping Vines Heatmap':
        'Mapa de calor de enredaderas lacrimosas',
    'Chance of a weeping vine block generating around a grown crimson huge fungus':
        'Probabilidad de que se genere un bloque de enredadera lacrimosa alrededor de un hongo gigante carmesí crecido',
    '3D spatial probability heatmap showing where weeping vines generate around a grown crimson huge fungus.':
        'Mapa de calor 3D de probabilidad espacial que muestra dónde se generan las enredaderas lacrimosas alrededor de un hongo gigante carmesí crecido.',
    'Optimal Multi-Block VRM Layout':
        'Diseño VRM óptimo de varios bloques',
    'Provably optimal positions for pre-placed VRM wart blocks\nto maximise net wart blocks generated per huge fungus':
        'Posiciones demostrablemente óptimas para los bloques de verrugas VRM colocados previamente,\npara maximizar los bloques de verrugas netos generados por hongo gigante',
    'Globally optimal 3D placement of pre-placed VRM wart blocks maximising net wart blocks per huge fungus (lifting mean yield from 62.97 to 76.96; colour-coded by marginal gain tier).':
        'Colocación 3D globalmente óptima de bloques de verrugas VRM colocados previamente que maximiza los bloques de verrugas netos por hongo gigante (eleva el rendimiento medio de 62.97 a 76.96; codificada por colores según el nivel de ganancia marginal).',
})

TRANSLATIONS.update({
    'Min. Net Bone Meal': 'Polvo de hueso neto mín.',
    "Type a minimum Net Bone Meal buffer (e.g. 0, 1.5, -2) or 'Off', then press Enter.": "Escribe un margen mínimo de polvo de hueso neto (p. ej. 0, 1.5, -2) o 'Desactivado' y pulsa Intro.",
    'Highlighted band shows where changing Min. Net Bone Meal actually affects layouts:\n'
    '  • Left (red): higher fungi yield / lower net bone meal surplus\n'
    '  • Middle (orange): balanced efficiency vs yield\n'
    '  • Right (green): higher net bone meal surplus / more efficient\n'
    '  • Blue tick: current grid layout':
        'La banda resaltada muestra dónde cambiar el polvo de hueso neto mín. afecta realmente a los diseños:\n'
        '  • Izquierda (rojo): mayor producción de hongos / menor excedente neto de polvo de hueso\n'
        '  • Centro (naranja): equilibrio entre eficiencia y producción\n'
        '  • Derecha (verde): mayor excedente neto de polvo de hueso / más eficiente\n'
        '  • Marca azul: diseño actual de la cuadrícula',
    'Disable Net BM check': 'Desactivar límite neto de polvo de hueso',
    'Place ≥1 dispenser to highlight active Net BM range':
        'Coloca ≥1 dispensador para resaltar el rango neto activo',
    'Only layouts with at least this much net bone meal can be the best:':
        'Solo pueden ser el mejor los diseños con al menos este polvo de hueso neto:',
    'Tried, below the limit': 'Probado, por debajo del mínimo',
    'Net bone meal:': 'Polvo de hueso neto:',
    'More fungi than the best, but below the net bone meal minimum':
        'Más hongos que el mejor, pero por debajo del mínimo de polvo de hueso neto',
    "Below the net bone meal minimum, so it doesn't count":
        'Por debajo del mínimo de polvo de hueso neto, así que no cuenta',
    'This tool evaluates and optimises dispenser placement and firing order on a platform of nylium '
    'to maximise fungus production while meeting a minimum Net Bone Meal buffer.':
        'Esta herramienta evalúa y optimiza la colocación y el orden de disparo de los dispensadores sobre una plataforma de necelio '
        'para maximizar la producción de hongos cumpliendo un margen mínimo de polvo de hueso neto.',
})

TEMPLATES.update({
    'Minimum per-harvest Net Bone Meal surplus required for optimal layouts\n'
    '(0 = self-sustaining, 1–3 = safety buffer for blast chamber & collection losses).\n'
    'Double-click the slider to reset to {}.':
        'Excedente neto mínimo de polvo de hueso por cosecha requerido para los diseños óptimos\n'
        '(0 = autosuficiente, 1–3 = margen de seguridad para pérdidas en cámara y recolección).\n'
        'Haz doble clic en el control deslizante para restablecerlo a {}.',
    'Active threshold: ~{} (max fungi ◀ ▶ efficient)': 'Umbral activo: ~{} (máx. hongos ◀ ▶ eficiente)',
    'Active range: {}–{} (max fungi ◀ ▶ efficient)': 'Rango activo: {}–{} (máx. hongos ◀ ▶ eficiente)',
})

TRANSLATIONS.update({
    'Alternate Layout Tolerance': 'Tolerancia de diseños alternativos',
    'GPU in use': 'GPU en uso',
    'GPU not in use (this search runs on the CPU)': 'GPU sin uso (esta búsqueda se ejecuta en la CPU)',
    'GPU still starting up, using the CPU': 'La GPU aún se está iniciando, se usa la CPU',
    'GPU: not checked yet': 'GPU: aún sin comprobar',
    "Another optimisation is running, so this one can't resume yet.\n\nPause it, cancel it or wait for it to finish first.":
        "Hay otra optimización en curso, así que esta aún no puede reanudarse.\n\nPausa o cancela la otra, o espera a que termine.",
})

TEMPLATES.update({
    'GPU in use ({})': 'GPU en uso ({})',
    'GPU in use • {}% busy': 'GPU en uso • {} % ocupada',
    'GPU in use ({}) • {}% busy': 'GPU en uso ({}) • {} % ocupada',
    'GPU ready ({})': 'GPU lista ({})',
    'GPU off in Config ({})': 'GPU desactivada en Configuración ({})',
    'GPU unavailable ({})': 'GPU no disponible ({})',
})


TRANSLATIONS.update({
    'The file does not look like a Stemlight layout (a field is missing, unknown or of the wrong type).': 'El archivo no parece un diseño de Stemlight (falta un campo, es desconocido o tiene un tipo incorrecto).',
    "The blast chamber efficiency and run time can't be negative.": 'La eficiencia y el tiempo de ejecución de la Blast Chamber no pueden ser negativos.',
    'The platform size is not valid.': 'El tamaño de la plataforma no es válido.',
    'That file could not be found.': 'No se encontró el archivo.',
    'That file could not be opened (permission denied).': 'No se pudo abrir el archivo (permiso denegado).',
    "That file isn't a valid .litematic schematic. The file looks truncated or corrupted.": 'Ese archivo no es un esquema .litematic válido. El archivo parece estar truncado o dañado.',
    "That file isn't a valid .litematic schematic. It isn't a compressed Litematica file.": 'Ese archivo no es un esquema .litematic válido. No es un archivo de Litematica comprimido.',
    "That file isn't a valid .litematic schematic. The file could not be read.": 'Ese archivo no es un esquema .litematic válido. No se pudo leer el archivo.',
    "That file isn't a valid .litematic schematic. It doesn't contain readable Litematica data.": 'Ese archivo no es un esquema .litematic válido. No contiene datos de Litematica legibles.',
    'Copy Image': 'Copiar imagen',
    'Copied!': '¡Copiado!',
    'Zoom:': 'Zoom:',
    'Saves the view as it is now: current zoom, angle and slice.': 'Guarda la vista tal como está ahora: zoom, ángulo y corte actuales.',
    'Copies the view as it is now (current zoom, angle and slice) to the clipboard as an image.': 'Copia la vista tal como está ahora (zoom, ángulo y corte actuales) al portapapeles como imagen.',
    'Zoom the 3D view out (or scroll down over it).': 'Aleja la vista 3D (o desplázate hacia abajo sobre ella).',
    'Zoom the 3D view in (or scroll up over it).': 'Acerca la vista 3D (o desplázate hacia arriba sobre ella).',
    'Show the whole platform again.': 'Vuelve a mostrar toda la plataforma.',
    'Copying images to the clipboard is not supported on macOS yet. Use Save Image instead.': 'Copiar imágenes al portapapeles aún no es compatible con macOS. Usa Guardar imagen en su lugar.',
    'Install wl-clipboard (Wayland) or xclip (X11) to copy images.': 'Instala wl-clipboard (Wayland) o xclip (X11) para copiar imágenes.',
    'Copy Error': 'Error al copiar',
    'No-clear brush': 'Pincel de no despejar',
    "A blocked block can't be marked.": 'Un bloque bloqueado no se puede marcar.',
    "A block holding a cleared dispenser can't be marked as unable to be cleared.": 'Un bloque con un dispensador despejado no se puede marcar como no despejable.',
    "A block marked as unable to be cleared can't hold a cleared dispenser.": 'Un bloque marcado como no despejable no puede contener un dispensador despejado.',
    'No-clear brush: click or drag over blocks to mark them as unable to support a cleared dispenser (click a marked block to unmark it). Searches never make a dispenser there cleared; an uncleared one can still go there. Alt+click marks one block without the brush.\nEvery optimiser avoids marked blocks.': 'Pincel de no despejar: haz clic o arrastra sobre los bloques para marcarlos como incapaces de admitir un dispensador despejado (haz clic en un bloque marcado para desmarcarlo). Las búsquedas nunca despejan allí un dispensador; uno sin despejar sí puede colocarse. Alt+clic marca un solo bloque sin el pincel.\nTodos los optimizadores evitan los bloques marcados.',
    'Left-click: Dispenser • Right-click: Inspect Block': 'Clic izq.: dispensador • Clic der.: inspeccionar bloque',
    'Clear placed dispensers, blocked blocks & no-clear marks.\nShift-click: reset all parameters too.': 'Elimina los dispensadores colocados, los bloques bloqueados y las marcas de no despejar.\nMayús+clic: restablece también todos los parámetros.',
    'Clear placed dispensers and blocked blocks.\nShift-click: reset all parameters too.': 'Elimina los dispensadores colocados y los bloques bloqueados.\nMayús+clic: restablece también todos los parámetros.',
    "Middle-click or Ctrl+Left-click a dispenser to toggle a clearing dispenser, or on nylium to toggle a blocked block.\n\nA cleared dispenser inside the platform only produces foliage. One on the edge also grows fungi (40% per cycle) and a grown stem jams it. Details are under Help -> What's this Tool For?\n\nWith 2+ cycles, switch on the No-clear brush under the grid (or Alt+click a tile) and click or drag over blocks that can't support a cleared dispenser to mark them. All three optimisers then never clear a dispenser there.\n\nRight-click any tile to inspect block and dispenser stats.\n\nClick the bottom-right corner badge of a placed dispenser (when 2+ dispensers are placed) to swap its firing order.\n\nShift-click Reset Grid (or use Reset All) to restore Crimson defaults.\n\nShift-click Export YAML / Import YAML to copy or paste layout YAML via clipboard.\n\nDouble-click the Min. Net Bone Meal or Blast Chamber Eff. slider to reset it to its default.": 'Haz clic central o Ctrl+clic izquierdo en un dispensador para alternar un dispensador despejador, o en necelio para alternar un bloque bloqueado.\n\nUn dispensador despejado dentro de la plataforma solo produce foliage. Uno en el borde además cultiva hongos (40% por ciclo) y un tallo crecido lo atasca. Los detalles están en Ayuda -> ¿Para qué sirve esta herramienta?\n\nCon 2+ ciclos, activa el pincel de no despejar bajo la cuadrícula (o Alt+clic en una casilla) y haz clic o arrastra sobre los bloques que no pueden admitir un dispensador despejado para marcarlos. Los tres optimizadores no despejarán entonces ningún dispensador allí.\n\nHaz clic derecho en cualquier casilla para inspeccionar las estadísticas del bloque y del dispensador.\n\nHaz clic en la insignia de la esquina inferior derecha de un dispensador colocado (cuando hay 2+ dispensadores) para intercambiar su orden de disparo.\n\nMayús+clic en Restablecer cuadrícula (o usa Restablecer todo) para restaurar los valores predeterminados de necelio carmesí.\n\nMayús+clic en Exportar YAML / Importar YAML para copiar o pegar el YAML del diseño mediante el portapapeles.\n\nHaz doble clic en el control deslizante de Polvo de hueso neto mín. o de Efic. Blast Chamber para restablecerlo a su valor predeterminado.',
    "Middle-click or Ctrl+Left-click a dispenser to toggle a clearing dispenser, or on nylium to toggle a blocked block.\n\nA cleared dispenser inside the platform only produces foliage. One on the edge also grows fungi (40% per cycle) and a grown stem jams it. Details are under Help -> What's this Tool For?\n\nRight-click any tile to inspect block and dispenser stats.\n\nClick the bottom-right corner badge of a placed dispenser (when 2+ dispensers are placed) to swap its firing order.\n\nShift-click Reset Grid (or use Reset All) to restore Crimson defaults.\n\nShift-click Export YAML / Import YAML to copy or paste layout YAML via clipboard.\n\nDouble-click the Min. Net Bone Meal or Blast Chamber Eff. slider to reset it to its default.": 'Haz clic central o Ctrl+clic izquierdo en un dispensador para alternar un dispensador despejador, o en necelio para alternar un bloque bloqueado.\n\nUn dispensador despejado dentro de la plataforma solo produce foliage. Uno en el borde además cultiva hongos (40% por ciclo) y un tallo crecido lo atasca. Los detalles están en Ayuda -> ¿Para qué sirve esta herramienta?\n\nHaz clic derecho en cualquier casilla para inspeccionar las estadísticas del bloque y del dispensador.\n\nHaz clic en la insignia de la esquina inferior derecha de un dispensador colocado (cuando hay 2+ dispensadores) para intercambiar su orden de disparo.\n\nMayús+clic en Restablecer cuadrícula (o usa Restablecer todo) para restaurar los valores predeterminados de necelio carmesí.\n\nMayús+clic en Exportar YAML / Importar YAML para copiar o pegar el YAML del diseño mediante el portapapeles.\n\nHaz doble clic en el control deslizante de Polvo de hueso neto mín. o de Efic. Blast Chamber para restablecerlo a su valor predeterminado.',
})

TEMPLATES.update({
    "The file is missing the required field '{}'.": "Falta el campo obligatorio '{}' en el archivo.",
    "Unknown nylium type '{}' (expected 0 = Warped or 1 = Crimson).": "Tipo de necelio desconocido '{}' (se esperaba 0 = distorsionado o 1 = carmesí).",
    "The value of '{}' is not a number.": "El valor de '{}' no es un número.",
    "The value of '{}' is not a finite number.": "El valor de '{}' no es un número finito.",
    'Imported layout ({} dispensers outside the grid were skipped)': 'Diseño importado (se omitieron {} dispensadores fuera de la cuadrícula)',
    'Limited to layers 1-{}': 'Limitado a las capas 1-{}',
    'Could not copy the image:\n{}': 'No se pudo copiar la imagen:\n{}',
})

TRANSLATIONS.update({
})
TEMPLATES.update({
    'Imported layout ({} no-clear marks were skipped)': 'Diseño importado (se omitieron {} marcas de no despejar)',
    'Imported layout ({} dispensers outside the grid and {} no-clear marks were skipped)': 'Diseño importado (se omitieron {} dispensadores fuera de la cuadrícula y {} marcas de no despejar)',
})

TRANSLATIONS.update({
    'Wart Occlusion & Jamming': 'Oclusión y atasco de verrugas',
    "Cleared dispensers\n\nA piston clears the foliage off a cleared dispenser's nylium between cycles, so it can produce again.\n\nOn the edge (a side touching the platform's border), a growth dispenser fits beside it. A fungus that generates there has a 40% chance to grow each cycle, and its stem then jams the clearing piston, so that dispenser produces nothing more until the core resets after the last cycle.\n\nInside the platform there's no room for a growth dispenser, so it never jams, but its fungi never grow either. Everything it produces is composted.\n\nWart blocks from grown fungi filling nearby gaps are covered by the Wart Occlusion & Jamming option in the Config menu. Not modelled yet: blocked blocks beside a cleared dispenser.\n\nOn Warped nylium, cleared dispensers follow the same rule: no fungus stays on the block, inside ones add nothing, and edge ones get a 40% growth chance each cycle.": 'Dispensadores despejados\n\nUn pistón quita el foliage del necelio de un dispensador despejado entre ciclos, para que pueda volver a producir.\n\nEn el borde (con un lado tocando el borde de la plataforma), cabe un dispensador de crecimiento al lado. Un hongo que aparezca ahí tiene un 40% de probabilidad de crecer en cada ciclo, y su tallo atasca entonces el pistón despejador, así que ese dispensador no produce nada más hasta que el núcleo se reinicia tras el último ciclo.\n\nDentro de la plataforma no hay sitio para un dispensador de crecimiento, así que nunca se atasca, pero sus hongos tampoco crecen nunca. Todo lo que produce se composta.\n\nLos bloques de verrugas del Nether de hongos crecidos que llenan huecos cercanos los cubre la opción Oclusión y atasco de verrugas del menú Config. Aún sin modelar: los bloques bloqueados junto a un dispensador despejado.\n\nEn necelio distorsionado, los dispensadores despejados siguen la misma regla: ningún hongo se queda en el bloque, los interiores no aportan nada y los del borde tienen un 40% de probabilidad de crecimiento por ciclo.',
    'Shows Outputs, Block Stats and the heatmap preview as if Wart Occlusion & Jamming and Air-Space Root Popping were both on, even if you searched with them off. Searches, exports and saved layouts keep your own settings.': 'Muestra Outputs, Block Stats y la vista previa del mapa de calor como si Oclusión y atasco de verrugas y Rotura de raíces en espacios de aire estuvieran activadas, aunque hayas buscado sin ellas. Las búsquedas, exportaciones y diseños guardados mantienen tu propia configuración.',
    'Counts wart blocks and stems that grown fungi put in the layer above the platform: they can block foliage and jam dispensers in later cycles. On by default; Crimson only.': 'Cuenta los bloques de verrugas y tallos que los hongos crecidos colocan en la capa sobre la plataforma: pueden bloquear el foliage y atascar dispensadores en ciclos posteriores. Activada por defecto; solo Crimson.',
    'Counts roots and foliage destroyed when a growing fungus takes the air space above them. On by default; Crimson only.': 'Cuenta las raíces y el foliage destruidos cuando un hongo en crecimiento ocupa el espacio de aire sobre ellos. Activada por defecto; solo Crimson.',
    'How many layers of the core above the platform (growth dispensers on layer 2, feeder hoppers on layer 3) block fungi from growing upwards.': 'Cuántas capas del núcleo sobre la plataforma (dispensadores de crecimiento en la capa 2, tolvas alimentadoras en la capa 3) impiden que los hongos crezcan hacia arriba.',
    'How much of the leftover foliage you collect and compost back into bone meal (default 82.5%). Used by every Net Bone Meal figure.': 'Cuánto del foliage sobrante recoges y compostas de nuevo en polvo de hueso (por defecto 82,5%). Se usa en todas las cifras de polvo de hueso neto.',
    'How close to the best score (in %) a Simulated Annealing layout must be to be listed as an alternative. Branch-and-Bound lists exact ties only.': 'Qué tan cerca de la mejor puntuación (en %) debe estar un diseño de Simulated Annealing para aparecer como alternativa. Branch-and-Bound solo lista empates exactos.',
    'Air-Space Root Popping': 'Rotura de raíces en espacios de aire',
    'Overhead Core Occlusion': 'Oclusión del núcleo superior',
    'None (0 layers)': 'Ninguna (0 capas)',
    'Layer 2 (Growth Dispensers)': 'Capa 2 (dispensadores de crecimiento)',
    'Layers 2 & 3 (+ Feeder Hoppers)': 'Capas 2 y 3 (+ tolvas de alimentación)',
    'Post-Round Growth': 'Crecimiento tras la ronda',
    'Reset Duration (gt)': 'Duración del reinicio (gt)',
    'Unlim': 'Ilim.',
    '  • Stems / hr': '  • Tallos / h',
    'Expected huge-fungus stems harvested per hour.': 'Tallos de hongo gigante cosechados por hora (valor esperado).', "Extra 4gt growth cycles after the K foliage cycles before reset activates.\nLeftmost ('Unlim') assumes unlimited growth attempts (gamma_fin = 1).\nFinite values (0..10) apply cycle-indexed growth efficiencies gamma_c(x).\nOn 'Unlim', Stems/hr counts only what grows before a reset straight after the last cycle.": "Ciclos de crecimiento de 4 gt adicionales tras los K ciclos de foliage, antes de que se active el reinicio.\nLo más a la izquierda ('Ilim.') supone intentos de crecimiento ilimitados (gamma_fin = 1).\nLos valores finitos (0..10) aplican eficiencias de crecimiento por ciclo gamma_c(x).\nEn 'Ilim.', Tallos/h cuenta solo lo que crece antes de un reinicio justo después del último ciclo.", 'Stage-2 piston reset duration in game ticks (0..60 gt; 1 gt = 0.05 s).\nDetermines full core rounds/hr = 72000 / (4K + 4*post_growth + reset_gt) and Stems/hr.': 'Duración del reinicio del pistón de la fase 2 en ticks de juego (0..60 gt; 1 gt = 0,05 s).\nDetermina las rondas completas del núcleo/h = 72000 / (4K + 4*post_growth + reset_gt) y los tallos/h.',
    'Branch-and-Bound does not support 3D y+1 wart occlusion or root popping yet; use Brute Force or Simulated Annealing.': 'Branch-and-Bound aún no admite la oclusión de verrugas en 3D (y+1) ni la rotura de raíces; usa Brute Force o Simulated Annealing.',
    'Branch-and-Bound does not support finite post-round growth cycles yet; use Simulated Annealing.': 'Branch-and-Bound aún no admite ciclos de crecimiento finitos tras la ronda; usa Simulated Annealing.'})
TEMPLATES.update({
    '{} cyc': '{} cic.',
    'Round = {} gt ({} rounds/hr) x {} 3D stems/round.': 'Ronda = {} gt ({} rondas/h) x {} tallos 3D/ronda.'})
TEMPLATES.update({
    '{} (Z × Y)  •  Sum: {}': '{} (Z × Y)  •  Suma: {}',
})

TRANSLATIONS.update({
    'Save Alternate Placements...': 'Guardar colocaciones alternativas...',
    'Save Alternate Placements': 'Guardar colocaciones alternativas',
    'No alternate placements to save yet. Run Optimise first.': 'Aún no hay colocaciones alternativas que guardar. Ejecuta primero Optimizar.',
    'Text file': 'Archivo de texto',
    'needs 2+ cycles': 'requiere 2+ ciclos',
    'not modelled on Warped': 'no modelado con necelio distorsionado',
})
TEMPLATES.update({
    '{} ({})': '{} ({})',
    'Alternate placements saved to:\n{}': 'Colocaciones alternativas guardadas en:\n{}',
})

TRANSLATIONS.update({
    "Middle-click (or Ctrl+click): toggle a dispenser's cleared state, or a nylium block's blocked state.\nCtrl+MouseWheel: zoom the grid.\nAlt+click: mark a block as unable to hold a cleared dispenser (or use the No-clear brush).": 'Clic central (o Ctrl+clic): alterna el estado despejado de un dispensador o el estado bloqueado de un bloque de necelio.\nCtrl+rueda del ratón: acerca o aleja la cuadrícula.\nAlt+clic: marca un bloque como incapaz de admitir un dispensador despejado (o usa el pincel de no despejar).',
    "Middle-click (or Ctrl+click): toggle a dispenser's cleared state, or a nylium block's blocked state.\nCtrl+MouseWheel: zoom the grid.": 'Clic central (o Ctrl+clic): alterna el estado despejado de un dispensador o el estado bloqueado de un bloque de necelio.\nCtrl+rueda del ratón: acerca o aleja la cuadrícula.',
})

TEMPLATES.update({
    "The text is not a valid layout (problem near line {}).": "El texto no es un diseño válido (problema cerca de la línea {}).",
})

TRANSLATIONS.update({
    "The text is not a valid layout.": "El texto no es un diseño válido.",
})

TRANSLATIONS.update({
    'Show Results With Full Realism': 'Mostrar resultados con realismo completo',
    "Shown with full realism: wart occlusion and root popping on. The optimiser's best score used your current settings.": 'Mostrado con realismo completo: oclusión de verrugas y rotura de raíces activadas. La mejor puntuación del optimizador usó tu configuración actual.',
    'View > Show Results With Full Realism: the numbers in Outputs, Block Stats and the heatmap preview are worked out with wart occlusion and root popping on, even if you searched without them. Searches, exports and saved layouts still use your own settings.': 'Ver > Mostrar resultados con realismo completo: las cifras de Resultados, Estadísticas del bloque y la vista previa del mapa de calor se calculan con la oclusión de verrugas y la rotura de raíces activadas, aunque hayas buscado sin ellas. Las búsquedas, las exportaciones y los diseños guardados siguen usando tu propia configuración.',
})

TEMPLATES.update({
    'Optimisation complete: found {} optimal layouts in 1 position within 0.01% of the best.': 'Optimización completada: se encontraron {} diseños óptimos en 1 posición dentro del 0,01 % del mejor.',
    'Optimisation complete: found {} optimal layouts in 1 position.': 'Optimización completada: se encontraron {} diseños óptimos en 1 posición.',
    'Optimisation complete: found {} optimal layouts in {} positions within 0.01% of the best.': 'Optimización completada: se encontraron {} diseños óptimos en {} posiciones dentro del 0,01 % del mejor.',
    'Optimisation complete: found {} optimal layouts in {} positions.': 'Optimización completada: se encontraron {} diseños óptimos en {} posiciones.',
})

# whole lines, so the words the general templates above put in are translated too
TEMPLATES.update({
    '1+2*{} = {}-Dimensional (projected down) plot<br>for total desired {} fungi for {} dispensers': 'Gráfico de 1+2*{} = {} dimensiones (proyectado)<br>del total de hongos {} deseados con {} dispensadores',
    'x-coords for {} dispensers': 'Coordenadas x de {} dispensadores',
    'z-coords for {} dispensers': 'Coordenadas z de {} dispensadores',
    '{} Weighted Total': 'Total ponderado: {}',
    'X = {} (Platform)': 'X = {} (plataforma)',
    'X = {} (Overhang)': 'X = {} (voladizo)',
    'Elapsed time: {} seconds': 'Tiempo transcurrido: {} segundos',
    'Heatmap data calculated and output to excel file in {} seconds': 'Datos del mapa de calor calculados y exportados a un archivo Excel en {} segundos',
    'Error occurred whilst exporting heatmaps: {}': 'Se produjo un error al exportar los mapas de calor: {}',
    'Invalid schematic dimensions {}x{}x{} (X x Y x Z): expected {}x{}x{} (above nylium) or {}x{}x{} (including center nylium at base).': 'Dimensiones de esquema no válidas {}x{}x{} (X x Y x Z): se esperaba {}x{}x{} (sobre el necelio) o {}x{}x{} (con el necelio central en la base).',
    'Optimised in {} s over {} iterations ({} restarts)': 'Optimizado en {} s con {} iteraciones ({} reinicios)',
    '~{} min': '~{} min',
    '~{} days': '~{} días',
    'Crimson Fungi at ({}, {})': 'Hongos carmesí en ({}, {})',
    'Warped Fungi at ({}, {})': 'Hongos distorsionados en ({}, {})',
    'Feasible ({} canonical subset).': 'Viable ({} subconjunto canónico).',
    'Feasible ({} canonical subsets).': 'Viable ({} subconjuntos canónicos).',
    'Cancelled after {} positions — applied best found ({})': 'Cancelado tras {} posiciones — se aplicó el mejor resultado encontrado ({})',
    'Cancelled after {} positions — applied best found ({}) (Crimson objective used; Warped metrics shown)': 'Cancelado tras {} posiciones — se aplicó el mejor resultado encontrado ({}) (se usó el objetivo de carmesí; se muestran métricas de distorsionado)',
    'BnB complete: {} positions checked, best {}': 'BnB completado — comprobados: {} posiciones, mejor {}',
    'BnB complete: {} positions checked, best {} (Crimson objective used; Warped metrics shown)': 'BnB completado — comprobados: {} posiciones, mejor {} (se usó el objetivo de carmesí; se muestran métricas de distorsionado)',
    'Annealing complete: {} positions checked, best {}': 'Annealing completado — comprobados: {} posiciones, mejor {}',
    'Annealing complete: {} positions checked, best {} (Crimson objective used; Warped metrics shown)': 'Annealing completado — comprobados: {} posiciones, mejor {} (se usó el objetivo de carmesí; se muestran métricas de distorsionado)',
    'Cancelled after {} layouts — applied best found ({})': 'Cancelado tras {} diseños — se aplicó el mejor resultado encontrado ({})',
    'Cancelled after {} layouts — applied best found ({}) (Crimson objective used; Warped metrics shown)': 'Cancelado tras {} diseños — se aplicó el mejor resultado encontrado ({}) (se usó el objetivo de carmesí; se muestran métricas de distorsionado)',
    'BnB complete: {} layouts checked, best {}': 'BnB completado — comprobados: {} diseños, mejor {}',
    'BnB complete: {} layouts checked, best {} (Crimson objective used; Warped metrics shown)': 'BnB completado — comprobados: {} diseños, mejor {} (se usó el objetivo de carmesí; se muestran métricas de distorsionado)',
    'Annealing complete: {} layouts checked, best {}': 'Annealing completado — comprobados: {} diseños, mejor {}',
    'Annealing complete: {} layouts checked, best {} (Crimson objective used; Warped metrics shown)': 'Annealing completado — comprobados: {} diseños, mejor {} (se usó el objetivo de carmesí; se muestran métricas de distorsionado)',
    '{}\nChecked {} / {} positions ({}%)  •  {} elapsed, {}  •  Pruned: {}  •  Best: {}': '{}\nComprobadas {} / {} posiciones ({} %)  •  {} transcurridos, {}  •  Podadas: {}  •  Mejor: {}',
    'Checked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': 'Comprobados {} / ~{} diseños ({} %)  •  {} transcurridos, {}  •  Mejor: {}',
    '{}\nChecked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': '{}\nComprobados {} / ~{} diseños ({} %)  •  {} transcurridos, {}  •  Mejor: {}',
    'Paused • {}\nChecked {} / {} positions ({}%)  •  {} elapsed, {}  •  Pruned: {}  •  Best: {}': 'En pausa • {}\nComprobadas {} / {} posiciones ({} %)  •  {} transcurridos, {}  •  Podadas: {}  •  Mejor: {}',
    'Paused • Checked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': 'En pausa • Comprobados {} / ~{} diseños ({} %)  •  {} transcurridos, {}  •  Mejor: {}',
    'Paused • {}\nChecked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': 'En pausa • {}\nComprobados {} / ~{} diseños ({} %)  •  {} transcurridos, {}  •  Mejor: {}',
    'Starting Simulated Annealing ({})...': 'Iniciando Simulated Annealing ({})...',
    '{}x{} Crimson Platform  •  {} Dispenser  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%': 'Plataforma carmesí {}x{}  •  {} dispensador  •  {} ciclo  •  Modelo: {}{}  •  {}  •  Celda máx.: {} %',
    '{}x{} Crimson Platform  •  {} Dispenser  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%': 'Plataforma carmesí {}x{}  •  {} dispensador  •  {} ciclos  •  Modelo: {}{}  •  {}  •  Celda máx.: {} %',
    '{}x{} Crimson Platform  •  {} Dispensers  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%': 'Plataforma carmesí {}x{}  •  {} dispensadores  •  {} ciclo  •  Modelo: {}{}  •  {}  •  Celda máx.: {} %',
    '{}x{} Crimson Platform  •  {} Dispensers  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%': 'Plataforma carmesí {}x{}  •  {} dispensadores  •  {} ciclos  •  Modelo: {}{}  •  {}  •  Celda máx.: {} %',
    '{}x{} Warped Platform  •  {} Dispenser  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%': 'Plataforma distorsionada {}x{}  •  {} dispensador  •  {} ciclo  •  Modelo: {}{}  •  {}  •  Celda máx.: {} %',
    '{}x{} Warped Platform  •  {} Dispenser  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%': 'Plataforma distorsionada {}x{}  •  {} dispensador  •  {} ciclos  •  Modelo: {}{}  •  {}  •  Celda máx.: {} %',
    '{}x{} Warped Platform  •  {} Dispensers  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%': 'Plataforma distorsionada {}x{}  •  {} dispensadores  •  {} ciclo  •  Modelo: {}{}  •  {}  •  Celda máx.: {} %',
    '{}x{} Warped Platform  •  {} Dispensers  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%': 'Plataforma distorsionada {}x{}  •  {} dispensadores  •  {} ciclos  •  Modelo: {}{}  •  {}  •  Celda máx.: {} %',
    '{}x{} Crimson platform  •  {} dispenser  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': 'Plataforma carmesí {}x{}  •  {} dispensador  •  {} ciclo  •  Agrupados por posición  •  Sin número / números compartidos y flechas verdes = el orden no importa',
    '{}x{} Crimson platform  •  {} dispenser  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': 'Plataforma carmesí {}x{}  •  {} dispensador  •  {} ciclos  •  Agrupados por posición  •  Sin número / números compartidos y flechas verdes = el orden no importa',
    '{}x{} Crimson platform  •  {} dispensers  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': 'Plataforma carmesí {}x{}  •  {} dispensadores  •  {} ciclo  •  Agrupados por posición  •  Sin número / números compartidos y flechas verdes = el orden no importa',
    '{}x{} Crimson platform  •  {} dispensers  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': 'Plataforma carmesí {}x{}  •  {} dispensadores  •  {} ciclos  •  Agrupados por posición  •  Sin número / números compartidos y flechas verdes = el orden no importa',
    '{}x{} Warped platform  •  {} dispenser  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': 'Plataforma distorsionada {}x{}  •  {} dispensador  •  {} ciclo  •  Agrupados por posición  •  Sin número / números compartidos y flechas verdes = el orden no importa',
    '{}x{} Warped platform  •  {} dispenser  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': 'Plataforma distorsionada {}x{}  •  {} dispensador  •  {} ciclos  •  Agrupados por posición  •  Sin número / números compartidos y flechas verdes = el orden no importa',
    '{}x{} Warped platform  •  {} dispensers  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': 'Plataforma distorsionada {}x{}  •  {} dispensadores  •  {} ciclo  •  Agrupados por posición  •  Sin número / números compartidos y flechas verdes = el orden no importa',
    '{}x{} Warped platform  •  {} dispensers  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': 'Plataforma distorsionada {}x{}  •  {} dispensadores  •  {} ciclos  •  Agrupados por posición  •  Sin número / números compartidos y flechas verdes = el orden no importa',
    '{} Unique Optimal Layout': '{} diseño óptimo único',
    '{} Unique Optimal Layout  •  Optimal: {} Crimson Fungi': '{} diseño óptimo único  •  Óptimo: {} hongos carmesí',
    '{} Unique Optimal Layout  •  Optimal: {} Warped Fungi': '{} diseño óptimo único  •  Óptimo: {} hongos distorsionados',
    '{} Unique Optimal Layout ({} Position)': '{} diseño óptimo único ({} posición)',
    '{} Unique Optimal Layout ({} Position)  •  Optimal: {} Crimson Fungi': '{} diseño óptimo único ({} posición)  •  Óptimo: {} hongos carmesí',
    '{} Unique Optimal Layout ({} Position)  •  Optimal: {} Warped Fungi': '{} diseño óptimo único ({} posición)  •  Óptimo: {} hongos distorsionados',
    '{} Unique Optimal Layout ({} Positions)': '{} diseño óptimo único ({} posiciones)',
    '{} Unique Optimal Layout ({} Positions)  •  Optimal: {} Crimson Fungi': '{} diseño óptimo único ({} posiciones)  •  Óptimo: {} hongos carmesí',
    '{} Unique Optimal Layout ({} Positions)  •  Optimal: {} Warped Fungi': '{} diseño óptimo único ({} posiciones)  •  Óptimo: {} hongos distorsionados',
    '{} Unique Optimal Layouts': '{} diseños óptimos únicos',
    '{} Unique Optimal Layouts  •  Optimal: {} Crimson Fungi': '{} diseños óptimos únicos  •  Óptimo: {} hongos carmesí',
    '{} Unique Optimal Layouts  •  Optimal: {} Warped Fungi': '{} diseños óptimos únicos  •  Óptimo: {} hongos distorsionados',
    '{} Unique Optimal Layouts ({} Position)': '{} diseños óptimos únicos ({} posición)',
    '{} Unique Optimal Layouts ({} Position)  •  Optimal: {} Crimson Fungi': '{} diseños óptimos únicos ({} posición)  •  Óptimo: {} hongos carmesí',
    '{} Unique Optimal Layouts ({} Position)  •  Optimal: {} Warped Fungi': '{} diseños óptimos únicos ({} posición)  •  Óptimo: {} hongos distorsionados',
    '{} Unique Optimal Layouts ({} Positions)': '{} diseños óptimos únicos ({} posiciones)',
    '{} Unique Optimal Layouts ({} Positions)  •  Optimal: {} Crimson Fungi': '{} diseños óptimos únicos ({} posiciones)  •  Óptimo: {} hongos carmesí',
    '{} Unique Optimal Layouts ({} Positions)  •  Optimal: {} Warped Fungi': '{} diseños óptimos únicos ({} posiciones)  •  Óptimo: {} hongos distorsionados',
    'Position {}  •  {} layout': 'Posición {}  •  {} diseño',
    'Position {}  •  {} firing-order layouts': 'Posición {}  •  {} variantes del orden de disparo',
    'Position {}  •  {}  •  {} layout': 'Posición {}  •  {}  •  {} diseño',
    'Position {}  •  {}  •  {} firing-order layouts': 'Posición {}  •  {}  •  {} variantes del orden de disparo',
    'Position {} (cont.)  •  {} layout': 'Posición {} (cont.)  •  {} diseño',
    'Position {} (cont.)  •  {} firing-order layouts': 'Posición {} (cont.)  •  {} variantes del orden de disparo',
    'Position {} (cont.)  •  {}  •  {} layout': 'Posición {} (cont.)  •  {}  •  {} diseño',
    'Position {} (cont.)  •  {}  •  {} firing-order layouts': 'Posición {} (cont.)  •  {}  •  {} variantes del orden de disparo',
    'Optimises using Crimson calculations. Verifies top layouts with {}.': 'Optimiza usando cálculos de necelio carmesí. Verifica los mejores diseños con {}.',
})

# Foliage Model and Annealing Run Time tooltips
TRANSLATIONS.update({
    'Kirkwood (recommended) tracks overlaps between pairs of dispensers.\nExact Tracking tracks every combination and gets slow with many overlapping dispensers.\nLight treats dispensers as independent and is the fastest.':
        'Kirkwood (recomendado) tiene en cuenta los solapamientos entre pares de dispensadores.\nExact Tracking sigue todas las combinaciones y se vuelve lento con muchos dispensadores solapados.\nLight trata los dispensadores como independientes y es el más rápido.',
    'How long Simulated Annealing searches. Other optimisers ignore it.\nA suggested time follows your settings until you pick one.':
        'Cuánto tiempo busca Simulated Annealing. Los demás optimizadores lo ignoran.\nEl tiempo sugerido sigue tus ajustes hasta que elijas uno.',
})
