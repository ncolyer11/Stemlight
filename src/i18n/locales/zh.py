"""Simplified Chinese (Mandarin) catalog. See src/i18n/__init__.py for the format.

Term decisions: see GLOSSARY.md (Mandarin section). Generated entries (variants for plural words,
Crimson/Warped, etc.) exist because words substituted into f-strings are not translated individually.
"""
TRANSLATIONS: dict[str, str] = {
    'C = number of cycles\nB = number of blocks (length × width − blocked)\nN = number of dispensers\nP(B,N) = permutations: B! / (B−N)!': 'C = 周期数\nB = 方块数（长 × 宽 − 阻挡方块）\nN = 发射器数量\nP(B,N) = 排列数：B! / (B−N)!',
    'C = number of cycles\nB = number of blocks (length × width − blocked)\nN = number of dispensers\nP(B,N) = permutations: B! / (B−N)!\n2^N = each dispenser cleared or not': 'C = 周期数\nB = 方块数（长 × 宽 − 阻挡方块）\nN = 发射器数量\nP(B,N) = 排列数：B! / (B−N)!\n2^N = 每个发射器是否清除',
    "Branch-and-Bound (Exact) (Recommended)": "Branch-and-Bound (Exact)（推荐）",
    "Simulated Annealing (Versatile)": "Simulated Annealing（通用）",
    "Brute Force (C·P(B,N))": "Brute Force (C·P(B,N))",
    "Brute Force (C·2^N·P(B,N))": "Brute Force (C·2^N·P(B,N))",
    "Estimated optimisation time for current layout: ≥ 50 hours (too long!!)": "当前布局的预估优化时间：≥ 50 小时（太久了！！）",
    'Brute Force checks every layout and firing order.': 'Brute Force 会检查每种布局和发射顺序。',
    'Brute Force evaluates every layout and firing order.': 'Brute Force 会评估每种布局和发射顺序。',
    'Brute Force evaluates every layout and firing order. Light model enabled (slightly less accurate when dispensers overlap).': 'Brute Force 会评估每种布局和发射顺序。已启用 Light 模型（发射器重叠时精度略低）。',
    'Brute Force evaluates every layout and firing order. Light model enabled (slightly less accurate when dispensers overlap). Cleared dispensers only apply on 2+ cycles.': 'Brute Force 会评估每种布局和发射顺序。已启用 Light 模型（发射器重叠时精度略低）。清除发射器仅在 2 个及以上周期时生效。',
    'Brute Force evaluates every layout and firing order. Exact Tracking model enabled for every layout.': 'Brute Force 会评估每种布局和发射顺序。已对每种布局启用 Exact Tracking 模型。',
    'Brute Force evaluates every layout and firing order. Exact Tracking model enabled for every layout. Cleared dispensers only apply on 2+ cycles.': 'Brute Force 会评估每种布局和发射顺序。已对每种布局启用 Exact Tracking 模型。清除发射器仅在 2 个及以上周期时生效。',
    'Brute Force evaluates every layout and firing order. Kirkwood model enabled (accurate for overlapping dispensers).': 'Brute Force 会评估每种布局和发射顺序。已启用 Kirkwood 模型（对重叠发射器精确）。',
    'Brute Force evaluates every layout and firing order. Kirkwood model enabled (accurate for overlapping dispensers). Cleared dispensers only apply on 2+ cycles.': 'Brute Force 会评估每种布局和发射顺序。已启用 Kirkwood 模型（对重叠发射器精确）。清除发射器仅在 2 个及以上周期时生效。',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Light model enabled (slightly less accurate when dispensers overlap).': 'Brute Force 会评估每种布局和发射顺序。使用 Crimson 计算进行优化。已启用 Light 模型（发射器重叠时精度略低）。',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Light model enabled (slightly less accurate when dispensers overlap). Cleared dispensers only apply on 2+ cycles.': 'Brute Force 会评估每种布局和发射顺序。使用 Crimson 计算进行优化。已启用 Light 模型（发射器重叠时精度略低）。清除发射器仅在 2 个及以上周期时生效。',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Exact Tracking model enabled for every layout.': 'Brute Force 会评估每种布局和发射顺序。使用 Crimson 计算进行优化。已对每种布局启用 Exact Tracking 模型。',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Exact Tracking model enabled for every layout. Cleared dispensers only apply on 2+ cycles.': 'Brute Force 会评估每种布局和发射顺序。使用 Crimson 计算进行优化。已对每种布局启用 Exact Tracking 模型。清除发射器仅在 2 个及以上周期时生效。',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Kirkwood model enabled (accurate for overlapping dispensers).': 'Brute Force 会评估每种布局和发射顺序。使用 Crimson 计算进行优化。已启用 Kirkwood 模型（对重叠发射器精确）。',
    'Brute Force evaluates every layout and firing order. Optimises using Crimson calculations. Kirkwood model enabled (accurate for overlapping dispensers). Cleared dispensers only apply on 2+ cycles.': 'Brute Force 会评估每种布局和发射顺序。使用 Crimson 计算进行优化。已启用 Kirkwood 模型（对重叠发射器精确）。清除发射器仅在 2 个及以上周期时生效。',
    'Foliage Collected...': 'Foliage 收集率...',
    'Foliage Collected': 'Foliage 收集率',
    'Percentage of excess foliage collected and composted (0-100):': '多余 Foliage 中被收集并堆肥的百分比（0-100）：',
    'Enter a number from 0 to 100.': '请输入 0 到 100 之间的数字。',
    'Wait for the current optimisation to finish, or cancel it, before changing this.': '请等待当前优化完成或取消后再更改此项。',
    'Reset to 82.5%': '重置为 82.5%',
    'Restart Now': '立即重启',
    'OK': '确定',
    'Restart': '重启',
    'An optimisation is still running. Restart anyway and cancel it?': '优化仍在运行。是否仍要重启并取消优化？',
    'A program that calculates the rates of a nether tree farm from basic info or an encoded ntf layout schematic file': '根据基本信息或编码后的下界树场布局原理图计算下界树场产率的程序。',
    'Displays charts on various nether tree farm related statistics and phenomena.': '显示下界树场相关统计数据与现象的图表。',
    'Calculates distribution of fungus, and bone meal usage, for a given grid of nylium, and placement and fire order of dispensers.': '根据菌岩网格及发射器的位置与顺序，计算菌的分布和骨粉用量。',
    'A program that outputs the efficiency and VRM count information for a given encoded ntf layout schematic file': '输出给定的编码下界树场布局的效率与 VRM 数量信息的程序。',
    'Calculates the number of stems and stem efficiency for a given trunk distribution.': '计算给定菌柄分布下的菌柄数量与菌柄效率。',
    'Shows credits': '显示制作人员名单',
    'This tool evaluates and optimises dispenser placement and firing order on a platform of nylium to maximise fungus production while satisfying a bone meal efficiency threshold.\n\nKnown limitation (cleared dispensers): over 2+ cycles the growth dispensers fire an instant before the clearing pistons every cycle, so fungi can grow at the end of every cycle, not just the last. A fungus that grows can also generate wart blocks in nearby air gaps, which blocks later foliage from generating in those spots. This is not modelled yet, so results for multi-cycle layouts with cleared dispensers are approximate. Foliage on a cleared block is currently only counted from the final cycle, whereas in reality it is cleared directly after each growth attempt and still counts towards the composted foliage pool.': '本工具评估并优化菌岩平台上发射器的摆放位置与发射顺序，在满足骨粉效率阈值的前提下最大化真菌产量。\n\n已知限制（清除发射器）：在 2 个及以上周期中，生长发射器在每个周期都会比清除活塞早一瞬间发射，因此真菌可能在每个周期结束时生长，而不仅是最后一个周期。生长出的真菌还可能在附近的空气空隙中生成疣块，从而阻止后续周期在这些位置生成 Foliage。目前尚未对此建模，所以含清除发射器的多周期布局结果仅为近似值。目前被清除方块上的 Foliage 只按最后一个周期计算，而实际上它会在每次生长尝试之后立即被清除，并且仍会计入用于堆肥的 Foliage。',
    'Brute Force': 'Brute Force',
    'Font size updated. Reopen this tool (or restart Stemlight) to apply it to open windows.': '字体大小已更新。请重新打开此工具（或重启 Stemlight）以应用到已打开的窗口。',
    'Starting Brute Force...': '正在启动 Brute Force……',
    'Simulated Annealing': 'Simulated Annealing',
    'Brute Force unavailable with blocked blocks': '存在阻挡方块时无法使用 Brute Force',
    'Brute Force does not support blocked blocks; switch Optimiser to Simulated Annealing.': 'Brute Force 不支持阻挡方块；请将优化器切换为 Simulated Annealing。',
    '  • Crimson Fungi': '  • 绯红菌',
    '  • Wart Blocks': '  • 疣块',
    '  • for Growth': '  • 用于生长',
    '  • for Production': '  • 用于产出',
    '  • to Produce a Fungus': '  • 用于产出一株菌',
    ' Advanced Options ': ' 高级选项 ',
    ' Uses native Warped calculations; optimisation uses Crimson calculations.': ' 使用原生诡异计算；优化使用绯红计算。',
    '...To Layer:': '...至层：',
    '100% exact foliage math (exponential in overlap size; check estimated time above).': '100% 精确的 Foliage 计算（耗时随重叠规模呈指数增长；请参考上方预估时间）。',
    '2nd Layer Dispenser:': '第 2 层发射器：',
    '3D Slice:': '3D 切片：',
    '3D View:': '3D 视图：',
    '3D spatial probability heatmap showing where nether wart blocks generate around a grown fungus.': '3D 空间概率热力图，显示下界疣块在已长成的菌周围的生成位置。',
    '3D spatial probability heatmap showing where shroomlights generate around a grown fungus.': '3D 空间概率热力图，显示菌光体在已长成的菌周围的生成位置。',
    '< Prev': '< 上一页',
    'Actual Size 100%': '实际大小 100%',
    'Additional wart blocks generated from VRM without accounting for wart blocks lost via blocking from the pre-placed wart block.': '由 VRM 额外产生的疣块（未计入因预放置疣块阻挡而损失的疣块）。',
    'Additional wart blocks generated from VRM,\nnot taking into account the wart blocks lost\nvia blocking from the pre-placed wart block': '由 VRM 额外产生的疣块，\n未计入因预放置疣块\n阻挡而损失的疣块',
    'Additional wart blocks generated per cycle for a\npre-placed VRM wart block placed at that given position': '在给定位置预放置 VRM 疣块时，\n每个周期额外产生的疣块数',
    'Additional wart blocks generated per cycle for a pre-placed VRM wart block at that position.': '在该位置预放置 VRM 疣块时，每个周期额外产生的疣块数。',
    'Advanced Features': '高级功能',
    'All': '全部',
    'All X Slices': '全部 X 切片',
    'All other foliage generated at this position (excluding desired fungi).': '此位置产生的所有其他 Foliage（不含目标菌）。',
    'Analysing...': '分析中...',
    'Annealing Run Time': 'Annealing 运行时间',
    'Average bone meal required to grow the generated desired fungi into huge fungi.': '将生成的目标菌催熟为 Huge Fungus 所需的平均骨粉量。',
    'Average number of shroomlights generated at each vertical Y-layer.': '每个垂直 Y 层平均生成的菌光体数量。',
    'Average number of wart blocks generated at each vertical Y-layer.': '每个垂直 Y 层平均生成的疣块数量。',
    'Avg Fungi Generated': '平均产菌数',
    'Back to Main Menu': '返回主菜单',
    'Blast Chamber Eff.': 'Blast Chamber 效率',
    'Block:': '方块：',
    'Bone Meal Used': '骨粉使用量',
    'Bone Meal per Fungi': '每株菌骨粉用量',
    'Bone Meal Produced/h': '骨粉产出/h',
    'Bone Meal Required/h': '骨粉需求/h',
    'Bone Meal Used/h': '骨粉消耗/h',
    'Branch-and-Bound Not Applicable': 'Branch-and-Bound 不适用',
    'Branch-and-Bound does not support blocked blocks; switch Optimiser to Simulated Annealing.': 'Branch-and-Bound 不支持阻挡方块；请将优化器切换为 Simulated Annealing。',
    'Branch-and-Bound finds the guaranteed best layout using Light math (fast; slightly less accurate when dispensers overlap).': 'Branch-and-Bound 使用 Light 数学找出可证明的最佳布局（速度快；发射器重叠时精度略低）。',
    'Branch-and-Bound finds the guaranteed best layout using the Kirkwood model.': 'Branch-and-Bound 使用 Kirkwood 模型找出可证明的最佳布局。',
    'Branch-and-Bound proves optimality automatically (ignores Run Time).': 'Branch-and-Bound 会自动证明最优性（忽略运行时间）。',
    'Branch-and-Bound unavailable with blocked blocks': '含阻挡方块时无法使用 Branch-and-Bound',
    'Calculate!': '计算！',
    'Calculation Error': '计算错误',
    'Cancel': '取消',
    'Cancelling optimisation...': '正在取消优化...',
    'Captures multi-dispenser overlap correlations accurately.': '能准确捕捉多发射器的重叠相关性。',
    'Captures overlapping foliage correlations; ~5-30x slower than Light.': '捕捉重叠 Foliage 的相关性；比 Light 慢约 5-30 倍。',
    'Chance of a certain trunk height being picked after a fungus grows': '菌生长后选中某一菌柄高度的概率',
    'Chance of a certain trunk height being picked after a fungus grows.': '菌生长后选中某一菌柄高度的概率。',
    'Chance of a shroomlight generating in just the corners region': '仅在角落区域生成菌光体的概率',
    'Chance of a shroomlight generating in just the corners region.': '仅在角落区域生成菌光体的概率。',
    'Chance of a shroomlight generating in just the external region': '仅在外部区域生成菌光体的概率',
    'Chance of a shroomlight generating in just the external region.': '仅在外部区域生成菌光体的概率。',
    'Chance of a wart block generating in just the internal region': '仅在内部区域生成疣块的概率',
    'Chance of a wart block generating in just the internal region.': '仅在内部区域生成疣块的概率。',
    'Chance of a wart block generating in just the vines region (no VRM)': '仅在藤蔓区域生成疣块的概率（无 VRM）',
    'Chance of a wart block generating in just the vines region (without VRM).': '仅在藤蔓区域生成疣块的概率（不含 VRM）。',
    'Chance of growing a fungus with a certain trunk and hat height.\nMultiply the hat height chance by the trunk height\nchance on the right to get the total probability': '长成特定菌柄高度与 Hat 高度的菌的概率。\n将 Hat 高度概率乘以右侧的\n菌柄高度概率，即得总概率',
    'Chance of growing a fungus with a specific trunk and hat height. Multiply the hat height chance by the trunk height chance on the right to get total probability.': '长成特定菌柄高度与 Hat 高度的菌的概率。将 Hat 高度概率乘以右侧的菌柄高度概率，即得总概率。',
    'Chart Viewer Help': '图表查看器帮助',
    'Chart Viewer Shortcuts': '图表查看器快捷键',
    'Clear': '清除',
    'Clear Filters': '清除筛选',
    'Clear placed dispensers & blocked blocks.\nShift-click: reset all parameters too.': '清除已放置的发射器和阻挡方块。\nShift+点击：同时重置所有参数。',
    'Click to browse or drop a .litematic layout schematic here.': '点击浏览，或将 .litematic 布局 Schematic 文件拖放到此处。',
    'Click to collapse or expand layouts for this position.': '点击以折叠或展开此位置的布局。',
    'Click: load layout from a YAML file.\nShift+Click: paste layout YAML from clipboard.': '点击：从 YAML 文件加载布局。\nShift+点击：从剪贴板粘贴布局 YAML。',
    'Click: save layout to a YAML file.\nShift+Click: copy layout YAML to clipboard.': '点击：将布局保存为 YAML 文件。\nShift+点击：将布局 YAML 复制到剪贴板。',
    'Clipboard is empty or does not contain text.': '剪贴板为空或不包含文本。',
    'Close': '关闭',
    'Close (Esc)': '关闭 (Esc)',
    'Close Viewer': '关闭查看器',
    'Config': '设置',
    'Controls & Navigation': '操作与导航',
    'Copied layout YAML to clipboard': '已将布局 YAML 复制到剪贴板',
    'Corners Region Heatmap\n(Shrooms)': '角落区域热力图\n（菌光体）',
    'Crimson': '绯红',
    'Crimson Fungi Spread (%)': '绯红菌扩散 (%)',
    'Cycles must be at least 1.': '周期数至少为 1。',
    'Decimal Places': '小数位数',
    'Different Regions': '不同区域',
    'Disable BM efficiency check': '禁用骨粉效率检查',
    'Dismiss': '忽略',
    'Enabled': '已启用',
    'Encoded Layout .litematic': '编码布局 .litematic',
    'Error': '错误',
    'Error Opening Chart': '打开图表出错',
    'Error Opening Viewer': '打开查看器出错',
    'Error Saving Chart': '保存图表出错',
    'Estimated Farm Output': '预估农场产出',
    'Exact Tracking (2^N, Very Slow)': 'Exact Tracking（2^N，极慢）',
    'Exact Tracking (2^N, exponential in overlap size; compare with Light/Kirkwood).': 'Exact Tracking（2^N，耗时随重叠规模呈指数增长；可与 Light/Kirkwood 对比）。',
    'Branch-and-Bound (Exact)': 'Branch-and-Bound (Exact)',
    'Branch-and-Bound (Exact) does not support blocked blocks; please use Simulated Annealing.': 'Branch-and-Bound (Exact) 不支持阻挡方块；请使用 Simulated Annealing。',
    'Branch-and-Bound (Exact) requires at least 1 dispenser.': 'Branch-and-Bound (Exact) 至少需要 1 个发射器。',
    'Excel Workbook': 'Excel 工作簿',
    'Exclude layer 2': '排除第 2 层',
    'Exit': '退出',
    'Export Heatmap...': '导出热力图...',
    'Export Error': '导出错误',
    'Export Excel...': '导出 Excel...',
    'Export Heatmap': '导出热力图',
    'Export Layout': '导出布局',
    'Export Layout...': '导出布局...',
    'External Region Heatmap\n(Shrooms)': '外部区域热力图\n（菌光体）',
    'Fastest baseline model (1x speed).': '最快的基准模型（1 倍速度）。',
    'Fastest updates; slightly less accurate when dispensers overlap.': '更新最快；发射器重叠时精度略低。',
    'File': '文件',
    'Filter charts...': '筛选图表...',
    'Filter:': '筛选：',
    'Fit to Window': '适应窗口',
    'Foliage Model': 'Foliage 模型',
    'Foliage Model: Kirkwood': 'Foliage 模型：Kirkwood',
    'Foliage Model: Light (Fast)': 'Foliage 模型：Light（快速）',
    'Foliage Model: Native Warped': 'Foliage 模型：原生诡异',
    'Font Size': '字体大小',
    'From Layer:': '起始层：',
    'Fungi after X Bone Meals': '施用 X 次骨粉后的菌数',
    'Fungus Growth Chance': '菌生长概率',
    'Fungus Used/h': '菌消耗/h',
    'Fungus distribution after bone-mealing a 5x5 platform of crimson nylium': '对 5x5 绯红菌岩平台施骨粉后的菌分布',
    'Fungus distribution after bone-mealing a 5x5 platform of crimson nylium.': '对 5x5 绯红菌岩平台施骨粉后的菌分布。',
    'Fungus distribution after bone-mealing a 5x5 platform of warped nylium': '对 5x5 诡异菌岩平台施骨粉后的菌分布',
    'Fungus distribution after bone-mealing a 5x5 platform of warped nylium.': '对 5x5 诡异菌岩平台施骨粉后的菌分布。',
    'Gallery Navigation:\n• Click any chart card to inspect it on the right.\n• Double-click a card or press Enter to open the Photo Window.\n• Filter by category or search captions and notes.\n\nPop-Out Photo Window Shortcuts:\n• Drag image to pan, mousewheel to zoom\n• Left / Right: Previous / Next chart\n• + / -: Zoom in / out\n• 0 / 1: Fit to window / Actual size (100%)\n• R: Rotate 90° clockwise\n• Ctrl+S: Save copy as...\n• Esc: Close viewer': '图库导航：\n• 点击任意图表卡片，在右侧查看详情。\n• 双击卡片或按 Enter 打开图片窗口。\n• 可按类别筛选，或搜索标题与备注。\n\n弹出图片窗口快捷键：\n• 拖动图片平移，鼠标滚轮缩放\n• 左 / 右：上一张 / 下一张图表\n• + / -：放大 / 缩小\n• 0 / 1：适应窗口 / 实际大小 (100%)\n• R：顺时针旋转 90°\n• Ctrl+S：另存副本...\n• Esc：关闭查看器',
    'Growth & Heights': '生长与高度',
    'Growth probability for nether fungi across successive bone-meal attempts.': '下界菌在连续多次骨粉催熟尝试中的生长概率。',
    'Hat Height Chances': 'Hat 高度概率',
    'Heatmap Preview Error': '热力图预览错误',
    'Help': '帮助',
    'Hide Empty Air (<0.8%)': '隐藏空气 (<0.8%)',
    'Hide Wart Blocks in Output': '输出中隐藏疣块',
    'Highlighted band shows where changing Bone Meal / Fungus actually affects layouts:\n  • Left (green): higher bone-meal efficiency\n  • Middle (orange): balanced efficiency vs yield\n  • Right (red): higher fungi yield / lower bone-meal efficiency\n  • Blue tick: current grid layout': '高亮区间显示调整“骨粉 / 菌”后布局实际会发生变化的范围：\n • 左侧（绿色）：骨粉效率更高\n • 中间（橙色）：效率与产量均衡\n • 右侧（红色）：产菌量更高 / 骨粉效率更低\n • 蓝色刻度：当前网格布局',
    'How to Use This Tool': '使用说明',
    'How to Use this Tool': '使用说明',
    'Import Error': '导入错误',
    'Import Layout': '导入布局',
    'Import Layout...': '导入布局...',
    'Include cleared in search': '搜索时包含已清除项',
    'Infinite Dispensers': '无限发射器',
    'Internal Region Heatmap\n(Warts)': '内部区域热力图\n（疣块）',
    'Invalid File': '无效文件',
    'Invalid Input': '输入无效',
    'Invalid Schematic': '无效的 Schematic',
    'Kirkwood (Recommended)': 'Kirkwood（推荐）',
    'Kirkwood model enabled (accurate for overlapping dispensers).': '已启用 Kirkwood 模型（对重叠发射器精确）。',
    'Language': '语言',
    'Language updated. Restart Stemlight to apply it to windows that are already open.': '语言已更新。请重启 Stemlight，以便应用到已打开的窗口。',
    'Layer 2 Dispenser': '第 2 层发射器',
    'Left-click any tool: Open inside the main window\nMiddle-click or Ctrl+Left-click any tool: Open in a separate window': '左键点击任意工具：在主窗口内打开\n中键或 Ctrl+左键点击任意工具：在单独窗口中打开',
    'Left-click: place dispenser': '左键：放置发射器',
    'Middle-click: cleared / blocked': '中键：清除 / 阻挡',
    'Right-click: inspect block': '右键：查看方块',
    'Light (Uncorrelated Fast)': 'Light（无相关，快速）',
    'Light model enabled (fast Branch-and-Bound; slightly less accurate when dispensers overlap).': '已启用 Light 模型（快速 Branch-and-Bound；发射器重叠时精度略低）。',
    'Litematic files': 'Litematic 文件',
    'Made by ncolyer': '作者 ncolyer',
    'More dispensers than available platform cells.': '发射器数量超过平台可用格数。',
    'Native Warped uses Simulated Annealing (which tries different firing orders across runs), so it shows a subset of optimal layouts rather than all optimal layouts like Branch-and-Bound (Exact) (which uses Crimson). Crimson also produces more fungi for most multi-dispenser/multi-cycle layouts.': '原生诡异使用 Simulated Annealing（每次运行会尝试不同的发射顺序），因此只显示最优布局的一个子集，而不像 Branch-and-Bound (Exact)（使用绯红）那样显示全部最优布局。对于大多数多发射器/多周期布局，绯红也能产出更多菌。',
    'Net Bone Meal': '骨粉净值',
    'Nether Tree Farm Layout Efficiency Calculator': '下界树场布局效率计算器',
    'Nether Tree Farm Rates Calculator': '下界树场产率计算器',
    'Next >': '下一页 >',
    'Next Chart': '下一张图表',
    'No Dispensers': '没有发射器',
    'No chart selected': '未选择图表',
    'No charts match the active category or search filter.': '没有符合当前类别或搜索条件的图表。',
    'No optimal layout results are available yet. Run Optimise first.': '暂无最优布局结果。请先运行优化。',
    'No preview available': '无可用预览',
    'Note that the 3rd (light blue), vines layer\nfor the far left tree should be VL1 (dark blue)': '注意：最左侧菌的第 3 层（浅蓝色）藤蔓层\n应为 VL1（深蓝色）',
    "Note the hat height seen in-game is 1 block higher\nthan what's shown in the graph": '注意：游戏中看到的 Hat 高度\n比图中所示高 1 格',
    'Notes': '备注',
    'Number of dispenser activation cycles before reset (1-20).': '发射器重置前的激活周期数（1-20）。',
    'Nylium Platform:': '菌岩平台：',
    'Nylium platform length (1-11 blocks).': '菌岩平台长度（1-11 格）。',
    'Nylium platform width (1-11 blocks).': '菌岩平台宽度（1-11 格）。',
    'Off': '关',
    'Open File': '打开文件',
    'Open Photo Window': '打开图片窗口',
    'Open Selected Chart': '打开所选图表',
    'Open Tool': '打开工具',
    'Open in System Viewer': '用系统查看器打开',
    'Optimal Layouts': '最优布局',
    'Optimal Layouts...': '最优布局...',
    'Optimisation Already Running': '优化已在运行',
    'Optimisation Error': '优化错误',
    'Optimisation Notice': '优化提示',
    'Optimisation complete. No additional matching placements within 0.01% of the best were found; the best layout found has been applied on the grid.': '优化完成。未找到与最佳结果相差 0.01% 以内的其他匹配摆放；已将找到的最佳布局应用到网格。',
    'Optimise': '优化',
    'Optimiser': '优化器',
    'Optimiser Mode': '优化器模式',
    'Optimises using Crimson calculations.': '使用绯红计算进行优化。',
    'Outputs': '输出',
    'Overview of the 7 nether fungus generation regions. Note that the 3rd (light blue) vines layer for the far left tree should be VL1 (dark blue).': '7 个下界菌生成区域概览。注意：最左侧菌的第 3 层（浅蓝色）藤蔓层应为 VL1（深蓝色）。',
    'Page 1 / 1 (0 layouts)': '第 1 / 1 页（0 个布局）',
    'Pause': '暂停',
    'Paused • Optimisation paused...': '已暂停 • 优化已暂停...',
    'Percentage of stems harvested per fungi\nas you harvest more layers': '随着收获更多层，\n每株菌所收获菌柄的百分比',
    'Percentage of stems harvested per fungus as you harvest more trunk layers.': '随着收获更多菌柄层，每株菌所收获菌柄的百分比。',
    'Percentage of wart blocks recovered by the blast chamber (0-100%).\nDouble-click the slider to reset to 100%.': 'Blast Chamber 回收的疣块百分比（0-100%）。\n双击滑块可重置为 100%。',
    'Place at least 1 dispenser on the grid to specify how many dispensers to optimise.': '请在网格上至少放置 1 个发射器，以指定要优化的发射器数量。',
    'Place dispensers on the grid to see timing. Exact Tracking runs full 2^N overlap math (exponential in cluster size; ~2-10x slower than Light for small clusters).': '在网格上放置发射器以查看耗时。Exact Tracking 运行完整的 2^N 重叠计算（耗时随集群规模呈指数增长；小集群时比 Light 慢约 2-10 倍）。',
    'Place dispensers on the grid to see timing. Kirkwood is ~5-30x slower than Light.': '在网格上放置发射器以查看耗时。Kirkwood 比 Light 慢约 5-30 倍。',
    'Place dispensers on the grid to see timing. Light is the fastest baseline model (1x).': '在网格上放置发射器以查看耗时。Light 是最快的基准模型（1 倍）。',
    'Place ≥1 dispenser to highlight active BM range': '放置 ≥1 个发射器以高亮有效骨粉范围',
    'Place ≥1 dispenser to see estimated optimisation time.': '放置 ≥1 个发射器以查看预估优化时间。',
    'Platform dimensions must be positive.': '平台尺寸必须为正数。',
    'Playerless Core Tools': 'Playerless Core Tools',
    'Please drop a .litematic schematic file.': '请拖放 .litematic Schematic 文件。',
    'Please enter whole numbers for all fields.': '请为所有字段输入整数。',
    'Preview Heatmap': '预览热力图',
    'Preview Heatmap...': '预览热力图...',
    'Previous Chart': '上一张图表',
    'Probability distribution of fungus hat heights. Note that the hat height seen in-game is 1 block higher than what is shown in the graph.': 'Hat 高度的概率分布。注意：游戏中看到的 Hat 高度比图中所示高 1 格。',
    'Probability distribution of total shroomlights generated per huge fungus.': '每株 Huge Fungus 所生成菌光体总数的概率分布。',
    'Raw Wart Blocks per VRM': '每 VRM 原始疣块数',
    'Regions & VRM': '区域与 VRM',
    'Reset Grid': '重置网格',
    'Grid zoom. Click to reset to 100%.': '网格缩放。点击可重置为 100%。',
    'Resume': '继续',
    'Resuming optimisation...': '正在继续优化...',
    'Right-click any tile in the grid to inspect block & dispenser stats.': '右键点击网格中的任意方块，可查看方块与发射器数据。',
    'Rotate 90° CW': '顺时针旋转 90°',
    'Save Chart Copy As': '另存图表副本为',
    'Save Copy As...': '另存副本为...',
    'Save Copy...': '保存副本...',
    'Save Error': '保存错误',
    'Save Heatmap Preview Image': '保存热力图预览图片',
    'Save Image...': '保存图片...',
    'Save Selected Copy...': '保存所选副本...',
    'Saved': '已保存',
    'Schematic Error': 'Schematic 错误',
    'Schematic: Failed to load': 'Schematic：加载失败',
    'Schematic: None': 'Schematic：无',
    'Schematic: None (drop or click .litematic)': 'Schematic：无（拖放或点击 .litematic）',
    "Schematics should be created and imported with the following format:\n - No VRM: Red concrete (a position such as the trunk region or any spot not 3 blocks above a pre-placed wart block).\n - VRM1: Dark blue concrete (1 block above a pre-placed wart block).\n - VRM2: Cyan concrete (2 blocks above a pre-placed wart block).\n - VRM3: Light blue concrete (3 blocks above a pre-placed wart block).\n\nNote in some layouts there may be intermediary types of VRM which can generally be approximated by selecting the closest integer VRM.\n\nOnce you've encoded all your layout with concrete, take either a 7x27x7 schematic centred just above the base nylium block, or a 7x28x7 schematic including the center Crimson/Warped nylium at the bottom (3, 0, 3).": 'Schematic 文件应按以下格式创建并导入：\n - 无 VRM：红色混凝土（如树干区域，或任何不在预放置疣块上方 3 格处的位置）。\n - VRM1：蓝色混凝土（预放置疣块上方 1 格）。\n - VRM2：青色混凝土（预放置疣块上方 2 格）。\n - VRM3：淡蓝色混凝土（预放置疣块上方 3 格）。\n\n注意：某些布局中可能存在介于两者之间的 VRM 类型，通常可选择最接近的整数 VRM 来近似。\n\n用混凝土编码完整个布局后，请截取一个 7x27x7 的 Schematic（以底部菌岩方块正上方为中心），或一个 7x28x7 的 Schematic（包含底部中央的绯红/诡异菌岩 (3, 0, 3)）。',
    'Select Encoded Layout Schematic': '选择编码布局 Schematic',
    'Select Schematic': '选择 Schematic',
    'Select a chart from the gallery or adjust your filter.': '请从图库中选择图表，或调整筛选条件。',
    'Show Warped Notice': '显示诡异提示',
    'Show firing order arrows': '显示发射顺序箭头',
    'Shroomlight Distribution': '菌光体分布',
    'Shroomlight Efficiency': '菌光体效率',
    'Shroomlight Heatmap': '菌光体热力图',
    'Shroomlights per Layer': '每层菌光体数',
    'Simulated Annealing (Timed Cooling)': 'Simulated Annealing（定时降温）',
    'Spread & Rates': '扩散与产率',
    'Starting optimisation...': '正在开始优化...',
    'Stem Efficiency': '菌柄效率',
    'Success': '成功',
    'Surplus bone meal after 1 global cycle of the core and harvest.\nTakes bone meal from composted wart blocks minus production and growth bone meal.': '核心与收获 1 个全局周期后剩余的骨粉。\n来自堆肥疣块的骨粉，减去产出与生长所用的骨粉。',
    'Too many dispensers for platform': '平台上的发射器过多',
    'Total Drops/h': '总掉落/h',
    'Total compostable foliage produced excluding sprouts and desired fungi.': '可堆肥 Foliage 总量（不含下界苗与目标菌）。',
    'Total fungi generated after bone-mealing a 5x5 platform\nof warped vs crimson nylium a repeated amount of times': '对 5x5 诡异与绯红菌岩平台\n反复施骨粉后生成的菌总数',
    'Total fungi generated after bone-mealing a 5x5 platform of warped versus crimson nylium a repeated number of times.': '对 5x5 诡异与绯红菌岩平台反复施骨粉后生成的菌总数。',
    'Total:': '总计：',
    'Trunk Distribution Calculator': '菌柄分布计算器',
    'Trunk Efficiency': '菌柄效率',
    'Trunk Height Chances': '菌柄高度概率',
    'Trunk-Hat Pair Height Chances': '菌柄-Hat 高度组合概率',
    'Type Blast Chamber efficiency percentage (0–100%), then press Enter.': '输入 Blast Chamber 效率百分比（0–100%），然后按 Enter。',
    "Type a Bone Meal / Fungus threshold (2.5–10.0) or 'Off', then press Enter.": "输入骨粉 / 菌 阈值（2.5–10.0）或 'Off'，然后按 Enter。",
    'Uses native Warped calculations (it just takes a bit longer versus Crimson).': '使用原生诡异计算（仅比绯红稍慢）。',
    'Uses native Warped calculations; optimisation uses Crimson calculations.': '使用原生诡异计算；优化使用绯红计算。',
    'View': '视图',
    'View Results': '查看结果',
    'Vines Region Heatmap\n(Warts)': '藤蔓区域热力图\n（疣块）',
    'Warped': '诡异',
    'Warped Fungi Spread (%)': '诡异菌扩散 (%)',
    'Warped Nylium Optimisation Note': '诡异菌岩优化说明',
    'Wart Block Efficiency': '疣块效率',
    'Wart Block Heatmap': '疣块热力图',
    'Wart Blocks (VRM 0)': '疣块 (VRM 0)',
    'Wart Blocks per Layer': '每层疣块数',
    'Wart Blocks per VRM': '每 VRM 疣块数',
    'Wart Blocks/h': '疣块/h',
    "What's this Tool For?": '此工具有什么用？',
    'Zoom In': '放大',
    'Zoom Out': '缩小',
    'Zoom grid in (or Ctrl+MouseWheel up).': '放大网格（或 Ctrl+鼠标滚轮向上）。',
    'Zoom grid out (or Ctrl+MouseWheel down).': '缩小网格（或 Ctrl+鼠标滚轮向下）。',
    '← Back to Menu': '← 返回菜单',
    'Farm Rates & Efficiency': '农场产率与效率',
    'Hourly drops, bonemeal balance, and layout efficiency': '每小时掉落、骨粉收支与布局效率',
    'Chart Viewer': '图表查看器',
    'Reference heatmaps and nether fungus distributions': '参考热力图与下界菌分布',
    'Dispenser layout solver, optimiser, and heatmap export': '发射器布局求解、优化与热力图导出',
    'VRM Decoder': 'VRM 解码器',
    'Analyse encoded .litematic layouts and VRM counts': '分析编码的 .litematic 布局与 VRM 数量',
    'Trunk Distribution': '菌柄分布',
    'Stem yield and efficiency across harvested layers': '各收获层的菌柄产量与效率',
    'Credits': '致谢',
    'Version details and project attribution': '版本信息与项目署名',
    'Main Menu': '主菜单',
    'Small': '小',
    'Medium': '中',
    'Large': '大',
    'Background Optimisation': '后台优化',
    'Cancelled': '已取消',
    'Fit': '适应',
    'Rotate 90°': '旋转 90°',
    'Save As...': '另存为...',
    'No additional notes.': '没有其他备注。',
    'Image has invalid dimensions.': '图片尺寸无效。',
    'PNG image': 'PNG 图片',
    'JPEG image': 'JPEG 图片',
    'All files': '所有文件',
    'Left': '左',
    'Right': '右',
    'Wart Blocks': '疣块',
    'Shroomlights': '菌光体',
    'Stems': '菌柄',
    'All Foliage': '全部 Foliage',
    'Isometric': '等轴测',
    'Front (Z-Y)': '正面 (Z-Y)',
    'Side (X-Y)': '侧面 (X-Y)',
    'Top-Down': '俯视',
    'X Slice Offset (Length)': 'X 切片偏移（长度）',
    'Z Offset (Width)': 'Z 偏移（宽度）',
    'Height Y (1-27)': '高度 Y (1-27)',
    'Blocks': '方块数',
    'Cell Block Chance per Activation': '每次激活的单格方块概率',
    'Width Z (Platform 0..W-1)': '宽度 Z（平台 0..W-1）',
    'Length X': '长度 X',
    'Height Y': '高度 Y',
    'No yield': '无产出',
    'Height Y Above Nylium': '菌岩上方高度 Y',
    'No active dispensers placed\nClick the grid to place dispensers': '尚未放置发射器\n点击网格放置发射器',
    ' (Platform)': ' （平台）',
    ' (Overhang)': ' （外延）',
    ' [Kirkwood approx]': ' [Kirkwood 近似]',
    'PNG Image': 'PNG 图片',
    'PDF Document': 'PDF 文档',
    'SVG Vector': 'SVG 矢量图',
    'Dispensers': '发射器',
    'Dispenser Fire Period': '发射器发射周期',
    'Hat Harvesting Period': 'Hat 收获周期',
    'Trunk Harvesting Period': '菌柄收获周期',
    'Trunk Harvesting Top Layer': '菌柄收获顶层',
    'Trunk Harvesting Bottom Layer': '菌柄收获底层',
    'Dispenser fire period must be greater than 0.': '发射器发射周期必须大于 0。',
    'Hat and trunk harvesting periods must be greater than 0.': 'Hat 与菌柄收获周期必须大于 0。',
    'Dispensers cannot be negative.': '发射器数量不能为负。',
    'These periods take too long to line up to calculate. Try periods with a common factor.': '这些周期需要太久才能重新对齐，无法计算。请尝试使用有公因数的周期。',
    'Stems/h': '菌柄/h',
    'Shrooms/h': '菌光体/h',
    'Layer values must be integers.': '层数值必须为整数。',
    'Rates if growth dispenser triggers first': '若生长发射器先触发时的产率',
    'Cycles:': '周期数：',
    'Fungi grown/h:': '每小时长成菌数：',
    'Invalid schematic: no regions found in the .litematic file.': '无效的 Schematic：.litematic 文件中未找到任何区域。',
    'Invalid schematic: empty region bounds.': '无效的 Schematic：区域边界为空。',
    'Invalid schematic: missing encoded concrete blocks (red, blue, cyan, or light blue concrete) in the 7x27x7 encoding volume.': '无效的 Schematic：7x27x7 编码区域内缺少编码用混凝土方块（红色、蓝色、青色或淡蓝色混凝土）。',
    'Invalid 7x28x7 schematic: missing Crimson or Warped Nylium at center base position (3, 0, 3).': '无效的 7x28x7 Schematic：底部中央位置 (3, 0, 3) 缺少绯红菌岩或诡异菌岩。',
    'Invalid schematic: unexpected Nylium inside the 7x27x7 concrete encoding volume (check bottom Y alignment).': '无效的 Schematic：7x27x7 混凝土编码区域内出现意外的菌岩（请检查底部 Y 对齐）。',
    'Clipboard does not contain a valid YAML layout.': '剪贴板中不包含有效的 YAML 布局。',
    '~0s left': '剩余 ~0秒',
    '≥ 50 hours left (too long!!)': '剩余 ≥ 50 小时（太久了！！）',
    'estimating...': '估算中...',
    'Paused • ': '已暂停 • ',
    'Cancelled before a feasible layout was found.': '在找到可行布局之前已取消。',
    'No layout found that meets the minimum Net Bone Meal.': '未找到满足最低净骨粉要求的布局。',
    ' (Crimson objective used; Warped metrics shown)': ' （使用绯红目标；显示诡异指标）',
    'Light (Fast)': 'Light（快速）',
    'Foliage Model: Exact Tracking (2^N, Very Slow)': 'Foliage 模型：Exact Tracking（2^N，极慢）',
    ' Optimises using Crimson calculations.': ' 使用绯红计算进行优化。',
    ' Cleared dispensers only apply on 2+ cycles.': ' 已清除的发射器仅在 2 个及以上周期时生效。',
    ' Uses Light search (fast; slightly less accurate when dispensers overlap).': ' 使用 Light 搜索（速度快；发射器重叠时精度略低）。',
    'Branch-and-Bound finds the guaranteed best layout by searching with Kirkwood and checking top layouts with Exact Tracking (2^N, Very Slow).': 'Branch-and-Bound 使用 Kirkwood 搜索并用 Exact Tracking（2^N，极慢）检验最优布局，从而找出可证明的最佳布局。',
    'Searches with Kirkwood, then checks top layouts with Exact Tracking (2^N, Very Slow).': '使用 Kirkwood 搜索，然后用 Exact Tracking（2^N，极慢）检验最优布局。',
    'Ready.': '就绪。',
    'Background job': '后台任务',
    'Length:': '长度：',
    'Width:': '宽度：',
    'Parameters & Model': '参数与模型',
    'Block Stats': '方块数据',
    'Unique Optimal Layouts': '唯一最优布局',
    'View Unique Layouts': '查看唯一布局',
    'Positions': '位置',
    'Close Window': '关闭窗口',
    'Information': '信息',
    'Reset All': '全部重置',
    'Export YAML': '导出 YAML',
    'Import YAML': '导入 YAML',
    'Hide': '隐藏',
    "Don't show again": '不再显示',
    'Yes': '是',
    'No': '否',
    'Cleared': '已清除',
    'Position': '位置',
    'Bone Meal (Wart Blocks):': '骨粉（疣块）：',
    'Bone Meal:': '骨粉：',
    '  • Foliage': '  • Foliage',
    '  • Warped Fungi': '  • 诡异菌',
    'YAML files': 'YAML 文件',
    'Using native Warped evaluation • ': '使用原生诡异计算 • ',
    'Starting Branch-and-Bound (Exact)...': '正在启动 Branch-and-Bound (Exact)...',
    'Using native Warped evaluation • Starting Branch-and-Bound (Exact)...': '使用原生诡异计算 • 正在启动 Branch-and-Bound (Exact)...',
    'Crimson Fungi Produced': '绯红菌产量',
    'Warped Fungi Produced': '诡异菌产量',
    'Huge Fungus Wart Blocks Heatmap Preview': 'Huge Fungus 疣块热力图预览',
    'Huge Fungus Shroomlights Heatmap Preview': 'Huge Fungus 菌光体热力图预览',
    'Huge Fungus Stems Heatmap Preview': 'Huge Fungus 菌柄热力图预览',
    'Huge Fungus All Foliage Heatmap Preview': 'Huge Fungus 全部 Foliage 热力图预览',
    'Huge Fungus Heatmap Preview': 'Huge Fungus 热力图预览',
    'Branch-and-Bound finds the guaranteed best layout using Light math (fast; slightly less accurate when dispensers overlap). Optimises using Crimson calculations.': 'Branch-and-Bound 使用 Light 数学找出可证明的最佳布局（速度快；发射器重叠时精度略低）。使用绯红计算进行优化。',
    'Branch-and-Bound finds the guaranteed best layout using the Kirkwood model. Optimises using Crimson calculations.': 'Branch-and-Bound 使用 Kirkwood 模型找出可证明的最佳布局。使用绯红计算进行优化。',
    'Branch-and-Bound finds the guaranteed best layout by searching with Kirkwood and checking top layouts with Exact Tracking (2^N, Very Slow). Optimises using Crimson calculations.': 'Branch-and-Bound 使用 Kirkwood 搜索并用 Exact Tracking（2^N，极慢）检验最优布局，从而找出可证明的最佳布局。使用绯红计算进行优化。',
    'Optimises using Crimson calculations. Uses Light search (fast; slightly less accurate when dispensers overlap).': '使用绯红计算进行优化。使用 Light 搜索（速度快；发射器重叠时精度略低）。',
    'Optimises using Crimson calculations. Verifies top layouts with Exact Tracking (2^N, Very Slow).': '使用绯红计算进行优化。用 Exact Tracking（2^N，极慢）检验最优布局。',
}

TEMPLATES: dict[str, str] = {
    "Each playerless nether tree farm core uses a platform of nylium with 1 or more dispensers.\n\n1. Set Length, Width, and Cycles using the - / + buttons or text boxes.\n2. Left-click tiles to place dispensers (in firing order) and check live outputs on the right. Click a placed dispenser's bottom-right order number to swap firing order.\n3. Choose Foliage Model ({}, {}, or {}) and Optimiser Mode (Branch-and-Bound (Exact), Simulated Annealing, or Brute Force) before clicking Optimise.\n4. Use Pause / Resume or Cancel while optimising, and adjust View -> Decimal Places (1-5) at any time.": '每个无玩家下界树场核心都使用一块带有 1 个或多个发射器的菌岩平台。\n\n1. 用 - / + 按钮或文本框设置长度、宽度和周期数。\n2. 左键点击方块按发射顺序放置发射器，并在右侧查看实时输出。点击已放置发射器右下角的顺序编号可交换发射顺序。\n3. 点击优化前，选择 Foliage 模型（{}、{}或{}）和优化器模式（Branch-and-Bound (Exact)、Simulated Annealing 或 Brute Force）。\n4. 优化期间可使用暂停 / 继续或取消，并可随时调整 视图 -> 小数位数（1-5）。',
    '1+2*{} = {}-Dimensional (projected down) plot<br>for total desired {} fungi for {} dispensers': '1+2*{} = {} 维（降维投影）图<br>共 {} 株目标菌，{} 个发射器',
    'Active range: {}–{} (efficient ◀ ▶ max fungi)': '有效范围：{}–{}（高效率 ◀ ▶ 最大产菌量）',
    'Active threshold: ~{} (efficient ◀ ▶ max fungi)': '有效阈值：~{}（高效率 ◀ ▶ 最大产菌量）',
    'An error occurred:\n{}': '发生错误：\n{}',
    'An optimisation is already running ({}).\n\nOnly one optimisation runs at a time so CPU cores and progress tracking stay fast and uncluttered.\nPause, cancel, or wait for the active optimisation to finish first.': '已有优化正在运行（{}）。\n\n为保证 CPU 核心与进度跟踪流畅简洁，同一时间只能运行一个优化。\n请先暂停、取消或等待当前优化完成。',
    'Analysing: {}': '正在分析：{}',
    'Background Optimisation Complete — {}': '后台优化已完成——{}',
    'Background Optimisation Paused — {}': '后台优化已暂停——{}',
    'Background Optimisation {} — {}': '后台优化{}——{}',
    'Bone Meal (WB ÷ {}) / Fungus': '骨粉（疣块 ÷ {}）/ 菌',
    'Bone meal spent by the nylium dispensers that creates the fungi.\nFactors in {}% of bone meal retrieved from composting excess foliage.': '用于生成菌的菌岩发射器所消耗的骨粉。\n已计入堆肥多余 Foliage 所回收的 {}% 骨粉。',
    'Branch-and-Bound finds the guaranteed best layout by searching with Kirkwood and checking top layouts with {}.': 'Branch-and-Bound 使用 Kirkwood 搜索并用 {} 检验最优布局，从而找出可证明的最佳布局。',
    'Cancelled after {} {} — applied best found ({}){}': '已在 {} {} 后取消——已应用找到的最佳结果（{}）{}',
    'Category: {}': '类别：{}',
    'Chart {} / {}': '图表 {} / {}',
    'Could not analyse the selected schematic:\n{}': '无法分析所选 Schematic：\n{}',
    'Could not calculate rates:\n{}': '无法计算产率：\n{}',
    'Could not copy layout to clipboard:\n{}': '无法将布局复制到剪贴板：\n{}',
    'Could not load layout:\n{}': '无法加载布局：\n{}',
    'Could not open chart image:\n{}': '无法打开图表图片：\n{}',
    'Could not open in system viewer:\n{}': '无法用系统查看器打开：\n{}',
    'Could not open {}:\n{}': '无法打开 {}：\n{}',
    'Could not parse clipboard YAML:\n{}': '无法解析剪贴板中的 YAML：\n{}',
    'Could not render heatmap preview:\n{}': '无法渲染热力图预览：\n{}',
    'Could not save chart copy:\n{}': '无法保存图表副本：\n{}',
    'Could not save layout:\n{}': '无法保存布局：\n{}',
    'Could not save preview image:\n{}': '无法保存预览图片：\n{}',
    'Created: May 11, 2023\n{}\nMade by: ncolyer': '创建日期：2023 年 5 月 11 日\n{}\n作者：ncolyer',
    'Estimated optimisation time for current layout: {}': '当前布局的预估优化时间：{}',
    'Estimated optimisation time for current layout: {} (will take a while)': '当前布局的预估优化时间：{}（将耗时较长）',
    'Exact Tracking calculation is slow ({}) for this overlap size.': '此重叠规模下 Exact Tracking 计算较慢（{}）。',
    'Expected Total: {} / run': '预期总计：{} / 次运行',
    'Exported layout to {}': '已将布局导出到 {}',
    'Feasible ({} canonical {}).': '可行（{} 个规范{}）。',
    'Foliage at ({}, {})': '({}, {}) 处的 Foliage',
    'Generated: {}  ({} @ {}% Blast Eff.)': '已生成：{}  ({} @ {}% Blast Chamber 效率)',
    'Heatmap preview saved to:\n{}': '热力图预览已保存到：\n{}',
    'Heatmaps successfully exported to:\n{}': '热力图已成功导出到：\n{}',
    'Imported layout: {}': '已导入布局：{}',
    'Optimisation complete: found 1 optimal layout.': '优化完成：找到 1 个最优布局。',
    'Optimisation error: {}': '优化错误：{}',
    'Optimising in Background — {}': '后台优化中——{}',
    'Page {} / {} (#{}–#{} of {})': '第 {} / {} 页（#{}–#{}，共 {} 个）',
    'Please enter whole numbers between 1 and {} for layer bounds.': '请为层边界输入 1 到 {} 之间的整数。',
    'Please enter whole numbers between 1 and {}.': '请输入 1 到 {} 之间的整数。',
    'Restrict optimal layouts to meet a bone meal self-sustainability threshold.\nDouble-click the slider to reset to {}.': '将最优布局限制为满足骨粉自给阈值。\n双击滑块可重置为 {}。',
    'Schematic: {}': 'Schematic：{}',
    'Searches with Kirkwood, then checks top layouts with {}.': '使用 Kirkwood 搜索，然后用 {} 检验最优布局。',
    'Selected Slice X = {}': '所选切片 X = {}',
    'Simulated Annealing runs timed cooling for {}.': 'Simulated Annealing 按定时降温运行 {}。',
    'Simulated Annealing runs timed cooling for {} (recommended).': 'Simulated Annealing 按定时降温运行 {}（推荐）。',
    'Stems per Cycle: {}\nStem Efficiency: {}%': '每周期菌柄数：{}\n菌柄效率：{}%',
    'layers 1-{}': '第 1-{} 层',
    'x-coords for {} dispensers': '{} 个发射器的 x 坐标',
    'z-coords for {} dispensers': '{} 个发射器的 z 坐标',
    '{}\n\nRun Simulated Annealing for {} instead?': '{}\n\n是否改为运行 {} Simulated Annealing？',
    '{} (it just takes a bit longer versus Crimson)': '{}（仅比绯红稍慢）',
    '{} / {} charts': '{} / {} 张图表',
    '{} Fungi Produced': '{}菌产量',
    '{} Fungi at ({}, {})': '{}菌，位置 ({}, {})',
    '{} Weighted Total': '{} 加权总计',
    '{}Starting Branch-and-Bound (Exact)...': '{}正在启动 Branch-and-Bound (Exact)...',
    '{}Starting Simulated Annealing ({})...': '{}正在启动 Simulated Annealing（{}）...',
    '{}x{} {} platform  •  {} {}  •  {} {}  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': '{}x{} {} 平台  •  {} {}  •  {} {}  •  按位置分组  •  无标号/共用编号及绿色箭头 = 发射顺序无关',
    '~{}h {}m left': '剩余 ~{}时 {}分',
    '~{}m {}s left': '剩余 ~{}分 {}秒',
    'Background Optimisation Cancelled — {}': '后台优化已取消——{}',
    'Background Optimisation Error — {}': '后台优化出错——{}',
    'Chart Viewer — {}': '图表查看器——{}',
    'Fit ({}%)': '适应（{}%）',
    'Version: {}': '版本：{}',
    '3D Sliced Heatmap ({})  •  Drag to Rotate': '3D 切片热力图（{}）  •  拖动旋转',
    'Top-Down Column Yield  •  Max Col: {}': '俯视柱状产量  •  最大列：{}',
    '{} (Z × Y)  •  Sum: {}': '{} (Z × Y)  •  总和：{}',
    'Peak Y={} ({})': '峰值 Y={}（{}）',
    'Height Profile Y (1-27)  •  {}': '高度分布 Y (1-27)  •  {}',
    'Peak Slice X = {}': '峰值切片 X = {}',
    'Centre Slice X = {}': '中心切片 X = {}',
    'X = {} (Platform)': 'X = {}（平台）',
    'X = {} (Overhang)': 'X = {}（外延）',
    'Elapsed time: {} seconds': '用时：{} 秒',
    'Heatmap data calculated and output to excel file in {} seconds': '热力图数据已计算并输出到 Excel 文件，用时 {} 秒',
    'Error occurred whilst exporting heatmaps: {}': '导出热力图时出错：{}',
    'Invalid schematic dimensions {}x{}x{} (X x Y x Z): expected {}x{}x{} (above nylium) or {}x{}x{} (including center nylium at base).': '无效的 Schematic 尺寸 {}x{}x{}（X x Y x Z）：应为 {}x{}x{}（菌岩上方）或 {}x{}x{}（包含底部中央菌岩）。',
    '~{}s left': '剩余 ~{}秒',
    'Optimised in {} s over {} iterations ({} restarts)': '已优化：{} s，共 {} 次迭代（{} 次重启）',
    'Native Warped ({})': '原生诡异（{}）',
    'Light ({})': 'Light（{}）',
    'Kirkwood ({})': 'Kirkwood（{}）',
    'Exact Tracking ({})': 'Exact Tracking（{}）',
    'Foliage Model: {}': 'Foliage 模型：{}',
    '~{} min': '~{} 分钟',
    '~{} days': '~{} 天',
    'Positions ({})': '位置（{}）',
    'Crimson Fungi at ({}, {})': '({}, {}) 处的绯红菌',
    'Warped Fungi at ({}, {})': '({}, {}) 处的诡异菌',
    'Pos {} ({})\n{}': '位置 {} ({})\n{}',
    'Pos {} ({})': '位置 {} ({})',
    '#{} (Pos {})': '#{}（位置 {}）',
    'Feasible ({} canonical subset).': '可行（{} 个规范子集）。',
    'Feasible ({} canonical subsets).': '可行（{} 个规范子集）。',
    'Cancelled after {} positions — applied best found ({})': '已检查 {} 个位置后取消——已应用找到的最佳结果（{}）',
    'Cancelled after {} positions — applied best found ({}) (Crimson objective used; Warped metrics shown)': '已检查 {} 个位置后取消——已应用找到的最佳结果（{}）（使用绯红目标；显示诡异指标）',
    'BnB complete: {} positions checked, best {}': 'BnB 完成：已检查 {} 个位置，最佳值 {}',
    'BnB complete: {} positions checked, best {} (Crimson objective used; Warped metrics shown)': 'BnB 完成：已检查 {} 个位置，最佳值 {}（使用绯红目标；显示诡异指标）',
    'Annealing complete: {} positions checked, best {}': 'Annealing 完成：已检查 {} 个位置，最佳值 {}',
    'Annealing complete: {} positions checked, best {} (Crimson objective used; Warped metrics shown)': 'Annealing 完成：已检查 {} 个位置，最佳值 {}（使用绯红目标；显示诡异指标）',
    'Cancelled after {} layouts — applied best found ({})': '已检查 {} 个布局后取消——已应用找到的最佳结果（{}）',
    'Cancelled after {} layouts — applied best found ({}) (Crimson objective used; Warped metrics shown)': '已检查 {} 个布局后取消——已应用找到的最佳结果（{}）（使用绯红目标；显示诡异指标）',
    'BnB complete: {} layouts checked, best {}': 'BnB 完成：已检查 {} 个布局，最佳值 {}',
    'BnB complete: {} layouts checked, best {} (Crimson objective used; Warped metrics shown)': 'BnB 完成：已检查 {} 个布局，最佳值 {}（使用绯红目标；显示诡异指标）',
    'Annealing complete: {} layouts checked, best {}': 'Annealing 完成：已检查 {} 个布局，最佳值 {}',
    'Annealing complete: {} layouts checked, best {} (Crimson objective used; Warped metrics shown)': 'Annealing 完成：已检查 {} 个布局，最佳值 {}（使用绯红目标；显示诡异指标）',
    '{}\nChecked {} / {} positions ({}%)  •  {} elapsed, {}  •  Pruned: {}  •  Best: {}': '{}\n已检查 {} / {} 个位置（{}%）  •  已用 {}，{}  •  已剪枝：{}  •  最佳：{}',
    'Checked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': '已检查 {} / ~{} 个布局（{}%）  •  已用 {}，{}  •  最佳：{}',
    '{}\nChecked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': '{}\n已检查 {} / ~{} 个布局（{}%）  •  已用 {}，{}  •  最佳：{}',
    'Paused • {}\nChecked {} / {} positions ({}%)  •  {} elapsed, {}  •  Pruned: {}  •  Best: {}': '已暂停 • {}\n已检查 {} / {} 个位置（{}%）  •  已用 {}，{}  •  已剪枝：{}  •  最佳：{}',
    'Paused • Checked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': '已暂停 • 已检查 {} / ~{} 个布局（{}%）  •  已用 {}，{}  •  最佳：{}',
    'Paused • {}\nChecked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': '已暂停 • {}\n已检查 {} / ~{} 个布局（{}%）  •  已用 {}，{}  •  最佳：{}',
    'Starting Simulated Annealing ({})...': '正在启动 Simulated Annealing（{}）...',
    'Using native Warped evaluation • Starting Simulated Annealing ({})...': '使用原生诡异计算 • 正在启动 Simulated Annealing（{}）...',
    'Huge Fungus {} Heatmap Preview': 'Huge Fungus {}热力图预览',
    '{}x{} Crimson Platform  •  {} Dispenser  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%': '{}x{} 绯红平台  •  {} 个发射器  •  {} 个周期  •  模型：{}{}  •  {}  •  峰值格：{}%',
    '{}x{} Crimson Platform  •  {} Dispenser  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%': '{}x{} 绯红平台  •  {} 个发射器  •  {} 个周期  •  模型：{}{}  •  {}  •  峰值格：{}%',
    '{}x{} Crimson Platform  •  {} Dispensers  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%': '{}x{} 绯红平台  •  {} 个发射器  •  {} 个周期  •  模型：{}{}  •  {}  •  峰值格：{}%',
    '{}x{} Crimson Platform  •  {} Dispensers  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%': '{}x{} 绯红平台  •  {} 个发射器  •  {} 个周期  •  模型：{}{}  •  {}  •  峰值格：{}%',
    '{}x{} Warped Platform  •  {} Dispenser  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%': '{}x{} 诡异平台  •  {} 个发射器  •  {} 个周期  •  模型：{}{}  •  {}  •  峰值格：{}%',
    '{}x{} Warped Platform  •  {} Dispenser  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%': '{}x{} 诡异平台  •  {} 个发射器  •  {} 个周期  •  模型：{}{}  •  {}  •  峰值格：{}%',
    '{}x{} Warped Platform  •  {} Dispensers  •  {} Cycle  •  Model: {}{}  •  {}  •  Peak Cell: {}%': '{}x{} 诡异平台  •  {} 个发射器  •  {} 个周期  •  模型：{}{}  •  {}  •  峰值格：{}%',
    '{}x{} Warped Platform  •  {} Dispensers  •  {} Cycles  •  Model: {}{}  •  {}  •  Peak Cell: {}%': '{}x{} 诡异平台  •  {} 个发射器  •  {} 个周期  •  模型：{}{}  •  {}  •  峰值格：{}%',
    '{}x{} Crimson platform  •  {} dispenser  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': '{}x{} 绯红平台  •  {} 个发射器  •  {} 个周期  •  按位置分组  •  无标号/共用编号及绿色箭头 = 发射顺序无关',
    '{}x{} Crimson platform  •  {} dispenser  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': '{}x{} 绯红平台  •  {} 个发射器  •  {} 个周期  •  按位置分组  •  无标号/共用编号及绿色箭头 = 发射顺序无关',
    '{}x{} Crimson platform  •  {} dispensers  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': '{}x{} 绯红平台  •  {} 个发射器  •  {} 个周期  •  按位置分组  •  无标号/共用编号及绿色箭头 = 发射顺序无关',
    '{}x{} Crimson platform  •  {} dispensers  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': '{}x{} 绯红平台  •  {} 个发射器  •  {} 个周期  •  按位置分组  •  无标号/共用编号及绿色箭头 = 发射顺序无关',
    '{}x{} Warped platform  •  {} dispenser  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': '{}x{} 诡异平台  •  {} 个发射器  •  {} 个周期  •  按位置分组  •  无标号/共用编号及绿色箭头 = 发射顺序无关',
    '{}x{} Warped platform  •  {} dispenser  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': '{}x{} 诡异平台  •  {} 个发射器  •  {} 个周期  •  按位置分组  •  无标号/共用编号及绿色箭头 = 发射顺序无关',
    '{}x{} Warped platform  •  {} dispensers  •  {} cycle  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': '{}x{} 诡异平台  •  {} 个发射器  •  {} 个周期  •  按位置分组  •  无标号/共用编号及绿色箭头 = 发射顺序无关',
    '{}x{} Warped platform  •  {} dispensers  •  {} cycles  •  Grouped by Position  •  Unlabelled / shared numbers & green arrows = order does not matter': '{}x{} 诡异平台  •  {} 个发射器  •  {} 个周期  •  按位置分组  •  无标号/共用编号及绿色箭头 = 发射顺序无关',
    '{} Unique Optimal Layout': '{} 个唯一最优布局',
    '{} Unique Optimal Layout  •  Optimal: {} Crimson Fungi': '{} 个唯一最优布局  •  最优：{} 绯红菌',
    '{} Unique Optimal Layout  •  Optimal: {} Warped Fungi': '{} 个唯一最优布局  •  最优：{} 诡异菌',
    '{} Unique Optimal Layout ({} Position)': '{} 个唯一最优布局（{} 个位置）',
    '{} Unique Optimal Layout ({} Position)  •  Optimal: {} Crimson Fungi': '{} 个唯一最优布局（{} 个位置）  •  最优：{} 绯红菌',
    '{} Unique Optimal Layout ({} Position)  •  Optimal: {} Warped Fungi': '{} 个唯一最优布局（{} 个位置）  •  最优：{} 诡异菌',
    '{} Unique Optimal Layout ({} Positions)': '{} 个唯一最优布局（{} 个位置）',
    '{} Unique Optimal Layout ({} Positions)  •  Optimal: {} Crimson Fungi': '{} 个唯一最优布局（{} 个位置）  •  最优：{} 绯红菌',
    '{} Unique Optimal Layout ({} Positions)  •  Optimal: {} Warped Fungi': '{} 个唯一最优布局（{} 个位置）  •  最优：{} 诡异菌',
    '{} Unique Optimal Layouts': '{} 个唯一最优布局',
    '{} Unique Optimal Layouts  •  Optimal: {} Crimson Fungi': '{} 个唯一最优布局  •  最优：{} 绯红菌',
    '{} Unique Optimal Layouts  •  Optimal: {} Warped Fungi': '{} 个唯一最优布局  •  最优：{} 诡异菌',
    '{} Unique Optimal Layouts ({} Position)': '{} 个唯一最优布局（{} 个位置）',
    '{} Unique Optimal Layouts ({} Position)  •  Optimal: {} Crimson Fungi': '{} 个唯一最优布局（{} 个位置）  •  最优：{} 绯红菌',
    '{} Unique Optimal Layouts ({} Position)  •  Optimal: {} Warped Fungi': '{} 个唯一最优布局（{} 个位置）  •  最优：{} 诡异菌',
    '{} Unique Optimal Layouts ({} Positions)': '{} 个唯一最优布局（{} 个位置）',
    '{} Unique Optimal Layouts ({} Positions)  •  Optimal: {} Crimson Fungi': '{} 个唯一最优布局（{} 个位置）  •  最优：{} 绯红菌',
    '{} Unique Optimal Layouts ({} Positions)  •  Optimal: {} Warped Fungi': '{} 个唯一最优布局（{} 个位置）  •  最优：{} 诡异菌',
    'Position {}  •  {} layout': '位置 {}  •  {} 个布局',
    'Position {}  •  {} firing-order layouts': '位置 {}  •  {} 个发射顺序布局',
    'Position {}  •  {}  •  {} layout': '位置 {}  •  {}  •  {} 个布局',
    'Position {}  •  {}  •  {} firing-order layouts': '位置 {}  •  {}  •  {} 个发射顺序布局',
    'Position {} (cont.)  •  {} layout': '位置 {}（续）  •  {} 个布局',
    'Position {} (cont.)  •  {} firing-order layouts': '位置 {}（续）  •  {} 个发射顺序布局',
    'Position {} (cont.)  •  {}  •  {} layout': '位置 {}（续）  •  {}  •  {} 个布局',
    'Position {} (cont.)  •  {}  •  {} firing-order layouts': '位置 {}（续）  •  {}  •  {} 个发射顺序布局',
    'Position {}{}{}  •  {} {}': '位置 {}{}{}  •  {} {}',
    'Optimises using Crimson calculations. Verifies top layouts with {}.': '使用绯红计算进行优化。用 {} 检验最优布局。',
}

# Tool name and navigation help (later entries override the ones above)
TRANSLATIONS.update({
    'Left-click any tool: Open inside the main window\nMiddle-click or Ctrl+Left-click any tool: Open in a separate window\nMouse back button or Alt+Left: Return to the menu\nMouse forward button or Alt+Right: Reopen the last tool': '左键点击任意工具：在主窗口内打开\n中键或 Ctrl+左键点击任意工具：在单独窗口中打开\n鼠标后退键或 Alt+左方向键：返回菜单\n鼠标前进键或 Alt+右方向键：重新打开上次的工具',
    'Playerless Core Tools': '无玩家核心工具',
})

# Optimiser availability and Exact Tracking search messages
TRANSLATIONS.update({
    'Branch-and-Bound does not support blocked blocks; switch Optimiser to Brute Force or Simulated Annealing.': 'Branch-and-Bound 不支持被阻挡的方块；请将优化器改为 Brute Force 或 Simulated Annealing。',
    'Branch-and-Bound does not support blocked blocks; switch Optimiser to Brute Force.': 'Branch-and-Bound 不支持被阻挡的方块；请将优化器改为 Brute Force。',
    'Branch-and-Bound searches for the best layout (ignores Run Time).': 'Branch-and-Bound 搜索最佳布局（忽略运行时间）。',
    'Works out all correlation sets (can be very slow).': '计算所有相关集合（可能非常慢）。',
    'Brute Force evaluates every layout and firing order. Works out all correlation sets (can be very slow).': 'Brute Force 会评估每种布局和发射顺序。计算所有相关集合（可能非常慢）。',
    'Foliage Model: Exact Tracking (2^N, Very Slow)': 'Foliage 模型：Exact Tracking（2^N，极慢）',
    'Foliage Model: Kirkwood (accurate but slower)': 'Foliage 模型：Kirkwood（准确但较慢）',
    'Foliage Model: Light (Native Warped)': 'Foliage 模型：Light（原生诡异）',
    'Simulated Annealing with Kirkwood does not support blocked blocks yet.': '使用 Kirkwood 的 Simulated Annealing 暂不支持被阻挡的方块。',
    'Blocked Blocks Not Supported': '不支持被阻挡的方块',
    'Native Warped uses Simulated Annealing (which tries different firing orders across runs), so it shows a subset of optimal layouts rather than all of them. Branch-and-Bound (Exact) is not available for Warped yet. Crimson also produces more fungi for most multi-dispenser/multi-cycle layouts.': '原生诡异使用 Simulated Annealing（每次运行会尝试不同的发射顺序），因此只显示最优布局的一个子集，而不是全部。Branch-and-Bound (Exact) 暂不支持诡异。对于大多数多发射器/多周期布局，绯红也能产出更多菌。',
})

# Foliage model limits
TRANSLATIONS.update({
    'Brute Force evaluates every layout and firing order. Uses native Warped calculations.': 'Brute Force 会评估每种布局和发射顺序。使用原生诡异计算。',
    'Exact Tracking does not support cleared dispensers yet; switch Foliage Model to Light.': 'Exact Tracking 暂不支持清除发射器；请将 Foliage 模型改为 Light。',
    'Kirkwood does not support blocked blocks or cleared dispensers yet; switch Foliage Model to Light.': 'Kirkwood 暂不支持被阻挡的方块和清除发射器；请将 Foliage 模型改为 Light。',
    'Kirkwood does not support blocked blocks yet; switch Foliage Model to Light or Exact Tracking.': 'Kirkwood 暂不支持被阻挡的方块；请将 Foliage 模型改为 Light 或 Exact Tracking。',
    'Kirkwood does not support cleared dispensers yet; switch Foliage Model to Light.': 'Kirkwood 暂不支持清除发射器；请将 Foliage 模型改为 Light。',
    'Neither Branch-and-Bound nor Kirkwood supports blocked blocks yet; switch Optimiser to Brute Force or Simulated Annealing and Foliage Model to Light or Exact Tracking.': 'Branch-and-Bound 和 Kirkwood 都暂不支持被阻挡的方块；请将优化器改为 Brute Force 或 Simulated Annealing，并将 Foliage 模型改为 Light 或 Exact Tracking。',
    'Unavailable because:': '不可用的原因：',
    'Cycles must be 2 or more.': '周期数必须为 2 或更多。',
    'Branch-and-Bound (Exact) does not support cleared dispensers yet.': 'Branch-and-Bound (Exact) 暂不支持清除发射器。',
    'The Exact Tracking foliage model does not support cleared dispensers yet.': 'Exact Tracking Foliage 模型暂不支持清除发射器。',
    'The Kirkwood foliage model does not support cleared dispensers yet.': 'Kirkwood Foliage 模型暂不支持清除发射器。',
    'Foliage model unavailable for this layout': '该布局无法使用此 Foliage 模型',
    'Foliage Model Unavailable': 'Foliage 模型不可用',
    'Uses native Warped calculations.': '使用原生诡异计算。',
    'Warped is optimised with Simulated Annealing or Brute Force using native Warped calculations. Annealing tries different firing orders across runs, so it shows a subset of optimal layouts. Branch-and-Bound (Exact) is not available for Warped yet. Crimson also produces more fungi for most multi-dispenser/multi-cycle layouts.': '诡异使用 Simulated Annealing 或 Brute Force 进行优化，并采用原生诡异计算。Annealing 每次运行会尝试不同的发射顺序，因此只显示最优布局的一个子集。Branch-and-Bound (Exact) 暂不支持诡异。对于大多数多发射器/多周期布局，绯红也能产出更多菌。',
})

# Foliage model descriptions
TRANSLATIONS.update({
    'Light uses fast uncorrelated math; slightly less accurate when dispensers overlap.': 'Light 使用快速的无相关计算；发射器重叠时精度略低。',
    'Light uses fast uncorrelated math; slightly less accurate when dispensers overlap. Brute Force evaluates every layout and firing order.': 'Light 使用快速的无相关计算；发射器重叠时精度略低。Brute Force 会评估每种布局和发射顺序。',
    'Kirkwood uses multi-dispenser overlap correlations accurately.': 'Kirkwood 准确使用多发射器重叠相关性。',
    'Kirkwood uses multi-dispenser overlap correlations accurately. Brute Force evaluates every layout and firing order.': 'Kirkwood 准确使用多发射器重叠相关性。Brute Force 会评估每种布局和发射顺序。',
    'Exact Tracking works out all correlation sets (can be very slow).': 'Exact Tracking 计算所有相关集合（可能非常慢）。',
    'Exact Tracking works out all correlation sets (can be very slow). Brute Force evaluates every layout and firing order.': 'Exact Tracking 计算所有相关集合（可能非常慢）。Brute Force 会评估每种布局和发射顺序。',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson).': 'Light 使用原生诡异计算（只是比绯红稍慢一些）。',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson). Brute Force evaluates every layout and firing order.': 'Light 使用原生诡异计算（只是比绯红稍慢一些）。Brute Force 会评估每种布局和发射顺序。',
})

# Light/Kirkwood wording and blocked block limits
TRANSLATIONS.update({
    'Light model is faster but slightly less accurate when dispensers overlap.': 'Light 模型更快，但发射器重叠时精度略低。',
    'Kirkwood deals with multi-dispenser correlations accurately.': 'Kirkwood 能准确处理多发射器相关性。',
    'Branch-and-Bound does not support blocked blocks yet, nor does this foliage model; switch Optimiser to Brute Force or Simulated Annealing and Foliage Model to Light.': 'Branch-and-Bound 暂不支持被阻挡的方块，此 Foliage 模型也不支持；请将优化器改为 Brute Force 或 Simulated Annealing，并将 Foliage 模型改为 Light。',
    'Kirkwood does not support blocked blocks yet; switch Foliage Model to Light.': 'Kirkwood 暂不支持被阻挡的方块；请将 Foliage 模型改为 Light。',
    'Exact Tracking does not support blocked blocks yet; switch Foliage Model to Light.': 'Exact Tracking 暂不支持被阻挡的方块；请将 Foliage 模型改为 Light。',
    'Exact Tracking does not support blocked blocks or cleared dispensers yet; switch Foliage Model to Light.': 'Exact Tracking 暂不支持被阻挡的方块和清除发射器；请将 Foliage 模型改为 Light。',
    'Light model is faster but slightly less accurate when dispensers overlap. Brute Force evaluates every layout and firing order.': 'Light 模型更快，但发射器重叠时精度略低。Brute Force 会评估每种布局和发射顺序。',
    'Kirkwood deals with multi-dispenser correlations accurately. Brute Force evaluates every layout and firing order.': 'Kirkwood 能准确处理多发射器相关性。Brute Force 会评估每种布局和发射顺序。',
})

# Main menu tools and footer
TRANSLATIONS.update({
    'Playerful Core Tools': '有玩家核心工具',
    'Dual Core Tools': '双核心工具',
    'Ncore VUNTF Tools': 'Ncore VUNTF 工具',
    'Coming soon!': '敬请期待！',
    'Created by ncolyer 2023': '由 ncolyer 制作于 2023 年',
})

TRANSLATIONS.update({
})

TRANSLATIONS.update({
    'Branch-and-Bound (Exact) does not support blocked blocks; please use Brute Force or Simulated Annealing.': 'Branch-and-Bound (Exact) 不支持被阻挡的方块；请使用 Brute Force 或 Simulated Annealing。',
    'Light model is faster but slightly less accurate when dispensers overlap. Cleared dispensers only apply on 2+ cycles.': 'Light 模型更快，但发射器重叠时精度略低。清除发射器仅在 2 个及以上周期时生效。',
    'Light model is faster but slightly less accurate when dispensers overlap. Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'Light 模型更快，但发射器重叠时精度略低。Brute Force 会评估每种布局和发射顺序。清除发射器仅在 2 个及以上周期时生效。',
    'Kirkwood deals with multi-dispenser correlations accurately. Cleared dispensers only apply on 2+ cycles.': 'Kirkwood 能准确处理多发射器相关性。清除发射器仅在 2 个及以上周期时生效。',
    'Kirkwood deals with multi-dispenser correlations accurately. Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'Kirkwood 能准确处理多发射器相关性。Brute Force 会评估每种布局和发射顺序。清除发射器仅在 2 个及以上周期时生效。',
    'Exact Tracking works out all correlation sets (can be very slow). Cleared dispensers only apply on 2+ cycles.': 'Exact Tracking 计算所有相关集合（可能非常慢）。清除发射器仅在 2 个及以上周期时生效。',
    'Exact Tracking works out all correlation sets (can be very slow). Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'Exact Tracking 计算所有相关集合（可能非常慢）。Brute Force 会评估每种布局和发射顺序。清除发射器仅在 2 个及以上周期时生效。',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson). Cleared dispensers only apply on 2+ cycles.': 'Light 使用原生诡异计算（只是比绯红稍慢一些）。清除发射器仅在 2 个及以上周期时生效。',
    'Light uses native Warped calculations (it just takes a bit longer versus Crimson). Brute Force evaluates every layout and firing order. Cleared dispensers only apply on 2+ cycles.': 'Light 使用原生诡异计算（只是比绯红稍慢一些）。Brute Force 会评估每种布局和发射顺序。清除发射器仅在 2 个及以上周期时生效。',
})

TEMPLATES.update({
    'Brute Force complete: {} layouts checked, best {}': 'Brute Force 完成：已检查 {} 个布局，最佳值 {}',
})

TRANSLATIONS.update({
    'Export Schematic...': '导出 Schematic...',
    'Export Schematic': '导出 Schematic',
    'Place at least one dispenser first.': '请先放置至少一个发射器。',
})

TEMPLATES.update({
    'Exported schematic to {}': '已将 Schematic 导出到 {}',
    'Could not save schematic:\n{}': '无法保存 Schematic：\n{}',
})

TRANSLATIONS.update({
    'Download': '下载',
})

TEMPLATES.update({
    'Simulated Annealing runs timed cooling for {} (recommended: {}).': 'Simulated Annealing 按定时降温运行 {}（推荐：{}）。',
    'Stemlight {} is available!': 'Stemlight {} 现已发布！',
})

TRANSLATIONS.update({
    'Update available': '有可用更新',
    'Not now': '暂不',
})

TEMPLATES.update({
    'You now have {}.': '你现在的版本是 {}。',
})

TRANSLATIONS.update({
    'Update Now': '立即更新',
    'Skip this version': '跳过此版本',
})

TRANSLATIONS.update({
    'Coming soon™!': '敬请期待™！',
})

TRANSLATIONS.update({
    'Annealing complete — checking for other optimal layouts...': 'Annealing 完成——正在查找其他最优布局...',
})

TEMPLATES.update({
    'Search finished: {} unique optimal layout found.': '查找完毕：找到 {} 个唯一最优布局。',
    'Search finished: {} unique optimal layouts found.': '查找完毕：找到 {} 个唯一最优布局。',
    'Searching for other optimal layouts ({}%): {} checked • {} unique layout found': '正在查找其他最优布局（{}%）：已检查 {} 个 • 已找到 {} 个唯一布局',
    'Searching for other optimal layouts ({}%): {} checked • {} unique layouts found': '正在查找其他最优布局（{}%）：已检查 {} 个 • 已找到 {} 个唯一布局',
})

TRANSLATIONS.update({
    's': '秒',
    'min': '分',
    'hr': '时',
})

TRANSLATIONS.update({
    'Copy': '复制',
    'Copy All': '全部复制',
})

TRANSLATIONS.update({
    'Live': '实时',
    'Live Search': '实时搜索',
    'Trying now': '正在尝试',
    'Best so far': '目前最佳',
    'Score over time': '得分随时间变化',
    'Past bests': '历次最佳',
    'Searching': '搜索中',
    'Finished': '已完成',
    'Following search': '正在跟踪搜索',
    'Waiting for the first layout...': '正在等待第一个布局...',
    "Skipped: these positions can't beat the best": '已跳过：这些位置无法超过最佳值',
    'Matches the best': '与最佳持平',
    'behind the best': '低于最佳',
    'compared with your starting layout': '相对于你的初始布局',
    'your starting layout': '你的初始布局',
})

TRANSLATIONS.update({
    'Only layouts costing less bone meal per fungus than this can be the best:': '只有每株菌的骨粉消耗低于此值的布局才能成为最佳：',
    'Bone meal per fungus:': '每株菌的骨粉消耗：',
    'More fungi than the best, but over the bone meal limit': '菌产量高于最佳，但超出骨粉限制',
    "Over the bone meal limit, so it doesn't count": '超出骨粉限制，因此不计入',
})

TRANSLATIONS.update({
    'Open Live View When Optimising': '优化时自动打开实时视图',
    'Dots: layouts being tried': '点：正在尝试的布局',
    'Tried, within the limit': '已尝试，限制内',
    'Tried, over the limit': '已尝试，超出限制',
})

TRANSLATIONS.update({
    'Click Cancel again to stop (Shift+click skips this)': '再次点击“取消”即可停止（Shift+点击可跳过）',
})

TRANSLATIONS.update({
    'Brighter blocks are more likely to be filled.': '越亮的方块越有可能被填充。',
    'A blue dispenser is a cleared one: its block is emptied between cycles.': '蓝色发射器是清除发射器：其方块在各周期之间被清空。',
    'Show all searches at once': '同时显示所有搜索',
})

TRANSLATIONS.update({
    'No VRM': '无 VRM',
    'Not harvested': '不采集',
    'Each layer seen from above (X to the right, Z downwards), counted up from just above the nylium. The outlined centre is the trunk. Scroll, click or use the arrow keys to change layer.': '每层的俯视图（X 向右，Z 向下），从菌岩正上方起向上计数。带框的中心是菌柄。滚动滚轮、点击或使用方向键切换层。',
})

TEMPLATES.update({
    'Layer {} of {}': '第 {} 层（共 {} 层）',
})

TRANSLATIONS.update({
    'Research': '研究版',
    'Starting Branch-and-Bound (Exact) on the GPU...': '正在 GPU 上启动 Branch-and-Bound (Exact)...',
    'Starting Brute Force on the GPU...': '正在 GPU 上启动 Brute Force...',
    'Using native Warped evaluation • Starting Brute Force...': '使用原生诡异计算 • 正在启动 Brute Force……',
    'Using native Warped evaluation • Starting Brute Force on the GPU...': '使用原生诡异计算 • 正在 GPU 上启动 Brute Force...',
})

TEMPLATES.update({
    'GPU unavailable ({}), using the CPU': 'GPU 不可用（{}），改用 CPU',
})

TEMPLATES.update({
    'GPU • {}\nChecked {} / {} positions ({}%)  •  {} elapsed, {}  •  Pruned: {}  •  Best: {}': 'GPU • {}\n已检查 {} / {} 个位置（{}%）  •  已用 {}，{}  •  已剪枝：{}  •  最佳：{}',
    'GPU • Checked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': 'GPU • 已检查 {} / ~{} 个布局（{}%）  •  已用 {}，{}  •  最佳：{}',
    'GPU • {}\nChecked {} / ~{} layouts ({}%)  •  {} elapsed, {}  •  Best: {}': 'GPU • {}\n已检查 {} / ~{} 个布局（{}%）  •  已用 {}，{}  •  最佳：{}',
})

TRANSLATIONS.update({
    'Optimisation complete. No other equally optimal placements were found; the best layout found has been applied on the grid.': '优化完成。未找到其他同样最优的摆放；已将找到的最佳布局应用到网格。',
})

TEMPLATES.update({
})

TRANSLATIONS.update({
    'Auto': '自动',
    'Slow': '慢',
    'Fast': '快',
    'Rolling average': '滑动平均',
    'Score over time trendline': '分数随时间的趋势线',
    'Roll-through speed': '轮播速度',
    'S-curve fit': 'S 曲线拟合',
    'Log fit': '对数拟合',
})

TRANSLATIONS.update({
    'Use NVIDIA GPU':
        '使用 NVIDIA GPU',
    'Research Edition':
        '研究版',
    'Use NVIDIA GPU (needs the Research Edition)':
        '使用 NVIDIA GPU（需要研究版）',
    'What Does the GPU Do?':
        'GPU 有什么用？',
    "Optimise looks for the dispenser positions and firing order that grow the most fungi. Even a small platform has millions of possible layouts, and each has to be worked out separately.\n\nNormally your processor (CPU) does this on a handful of cores. A graphics card (GPU) has thousands of small cores that can do the same sum on many layouts at once, so the Research Edition can hand it that part of the work.\n\nThe GPU scores every firing order for a large batch of dispenser positions together, using fast, slightly rounded numbers. The CPU then works out the few best again at full precision, so you get the same answer as without the GPU, only sooner on large searches.\n\nIt is used on large searches with Branch-and-Bound (Exact) or Brute Force, with the Light or Kirkwood foliage model and 2 to 10 dispensers (on Warped nylium, Brute Force only). Blocked blocks, cleared dispensers and the model options are all supported. Exact Tracking and Simulated Annealing run on the CPU as usual.\n\nYou need an NVIDIA graphics card and the Research Edition, and can turn it on or off with Config -> Use NVIDIA GPU. If the GPU can't be used, the progress line says why for a few seconds and the search carries on with the CPU.":
        '优化功能会寻找能长出最多菌的发射器位置和发射顺序。即使是很小的平台也有数百万种可能的布局，每一种都需要单独计算。\n\n通常由处理器（CPU）用少数几个核心来完成。显卡（GPU）拥有成千上万个小核心，可以同时对许多布局做同样的计算，因此研究版可以把这部分工作交给它。\n\nGPU 会用快速但略有舍入的数值，一次性为一大批发射器位置的所有发射顺序打分。然后 CPU 以完整精度重新计算最好的少数几个，所以结果与不使用 GPU 时相同，只是大型搜索会更快得到。\n\n它用于使用 Branch-and-Bound (Exact) 或 Brute Force 的大型搜索，支持 Light 或 Kirkwood Foliage 模型，发射器数量为 2 到 10 个（在 Warped 菌岩上仅限 Brute Force）。阻挡方块、已清除的发射器和模型选项均受支持。Exact Tracking 和 Simulated Annealing 仍照常在 CPU 上运行。\n\n你需要 NVIDIA 显卡和研究版，并可在 设置 -> 使用 NVIDIA GPU 中开启或关闭。如果 GPU 无法使用，进度行会显示几秒原因，搜索继续在 CPU 上进行。',
})

TRANSLATIONS.update({
    'Ball on a hill':
        '山坡上的小球',
    'Ball on a hill (lower is better)':
        '山坡上的小球（越低越好）',
    'Hot':
        '热',
    'Cold':
        '冷',
})

TEMPLATES.update({
    'Searching with {} optimiser ({})':
        '正在使用 {} 优化器搜索（{}）',
    'Paused: {} optimiser ({})':
        '已暂停：{} 优化器（{}）',
    'Finished: {} optimiser ({})':
        '已完成：{} 优化器（{}）',
})

TRANSLATIONS.update({
    'Left-click any tool: Open inside the main window\nMiddle-click or Ctrl+Left-click any tool: Open in a separate window\nNumber keys 1 to 6: Open that tool, or with Ctrl in a separate window\nMouse back button or Alt+Left: Return to the menu\nMouse forward button or Alt+Right: Reopen the last tool':
        '左键点击任意工具：在主窗口内打开\n中键或 Ctrl+左键点击任意工具：在单独窗口中打开\n数字键 1 到 6：打开对应工具，按住 Ctrl 则在单独窗口中打开\n鼠标后退键或 Alt+左方向键：返回菜单\n鼠标前进键或 Alt+右方向键：重新打开上次的工具',
})

TRANSLATIONS.update({
    'A blue dispenser is a cleared one: emptied between cycles, unless a stem jams it (edge only).':
        '蓝色发射器是清除发射器：周期之间会被清空，除非被菌柄卡住（仅限边缘）。',
    "Exact Tracking can't hold this many overlapping dispensers; switch Foliage Model to Kirkwood.":
        'Exact Tracking 无法处理这么多重叠的发射器；请把 Foliage 模型切换为 Kirkwood。',
    "Exact Tracking can't hold this many overlapping cleared dispensers on the edge; switch Foliage Model to Kirkwood.":
        'Exact Tracking 无法处理这么多重叠的边缘清除发射器；请把 Foliage 模型切换为 Kirkwood。',
})

TRANSLATIONS.update({
    "A piston clears the foliage off a cleared dispenser's nylium between cycles.\nOn the edge (a side touching the border), a growth dispenser fits beside it. A fungus that generates there has a 40% chance to grow, and its stem then jams the clearing piston until the core resets.\nInside the platform there's no room for one, so it never jams, but its fungi never grow.":
        '清除发射器的菌岩会在每个周期之间被活塞清理。\n在边缘（有一侧贴着平台边界）时，旁边能放一个催熟发射器。在那里生成的菌有 40% 的几率长大，长出的菌柄会卡住清理活塞，直到核心重置。\n在平台内部没有放催熟发射器的位置，所以永远不会卡住，但它上面的菌也永远不会长大。',
    "This tool evaluates and optimises dispenser placement and firing order on a platform of nylium to maximise fungus production while satisfying a bone meal efficiency threshold.\n\nCleared dispensers\n\nA piston clears the foliage off a cleared dispenser's nylium between cycles, so it can produce again.\n\nOn the edge (a side touching the platform's border), a growth dispenser fits beside it. A fungus that generates there has a 40% chance to grow each cycle, and its stem then jams the clearing piston, so that dispenser produces nothing more until the core resets after the last cycle.\n\nInside the platform there's no room for a growth dispenser, so it never jams, but its fungi never grow either. Everything it produces is composted.\n\nNot modelled yet: wart blocks from grown fungi filling nearby gaps, and blocked blocks beside a cleared dispenser. On Warped nylium, cleared dispensers are emptied between cycles but the growth dispenser isn't modelled yet.":
        '本工具评估并优化菌岩平台上发射器的摆放位置与发射顺序，在满足骨粉效率阈值的前提下最大化真菌产量。\n\n清除发射器\n\n每个周期之间，活塞会清掉清除发射器所在菌岩上的 Foliage，让它可以再次产出。\n\n在边缘（有一侧贴着平台边界）时，旁边能放一个催熟发射器。在那里生成的菌每个周期有 40% 的几率长大，长出的菌柄会卡住清理活塞，因此这个发射器在最后一个周期后核心重置之前不会再产出任何东西。\n\n在平台内部没有放催熟发射器的位置，所以永远不会卡住，但它上面的菌也永远不会长大。它产出的所有东西都会被堆肥。\n\n尚未模拟：长大的菌产生的下界疣块填满附近空隙，以及清除发射器旁边被阻挡的方块。在诡异菌岩上，清除发射器会在周期之间清空，但还没有模拟催熟发射器。',
})

TRANSLATIONS.update({
    'Dispenser range:':
        '发射器数量范围：',
    'to':
        '至',
    'Shift+click a dispenser: Position Locked, Fully Locked, Unlocked':
        'Shift+点击发射器：位置锁定、完全锁定、未锁定',
    'Shift+click a placed dispenser to cycle its lock:\nUnlocked: nothing is fixed.\nPosition Locked (outline padlock): the block stays put, its firing order and, when cleared dispensers are searched, its cleared state can still change.\nFully Locked (solid padlock): the block and its cleared state stay put, only its firing order can change.':
        'Shift+点击已放置的发射器可切换其锁定状态：\n未锁定：没有任何固定。\n位置锁定（空心挂锁）：方块保持不变，但发射顺序以及（搜索清除发射器时）清除状态仍可改变。\n完全锁定（实心挂锁）：方块和清除状态都保持不变，只有发射顺序可以改变。',
    "Search every number of dispensers from the first to the second value and keep the single best layout. Equal to the number placed means no range. It can't go below the number of locked dispensers.":
        '依次搜索从第一个值到第二个值之间的每种发射器数量，只保留唯一最佳的布局。与已放置的数量相同表示没有范围。不能低于已锁定的发射器数量。',
    'Shift-click a placed dispenser to lock it. It goes from Unlocked to Position Locked (outline padlock) to Fully Locked (solid padlock) and back. A Position Locked dispenser stays on its block, but its firing order (and its cleared state, when cleared dispensers are searched) can still change. A Fully Locked one keeps its block and its cleared state, and only its firing order can change.':
        'Shift+点击已放置的发射器可将其锁定。它会按 未锁定、位置锁定（空心挂锁）、完全锁定（实心挂锁）的顺序循环切换。位置锁定的发射器保持在原来的方块上，但它的发射顺序（以及搜索清除发射器时的清除状态）仍可改变。完全锁定的发射器保持方块和清除状态不变，只有发射顺序可以改变。',
    "Dispenser range searches every number of dispensers from the first value to the second and keeps the one best layout. It can't start below the number of locked dispensers.":
        '发射器数量范围会搜索从第一个值到第二个值之间的每种发射器数量，只保留唯一最佳的布局。起始值不能低于已锁定的发射器数量。',
    'Cleared Dispenser':
        '清除发射器',
    'Edge: grows fungi, can jam':
        '边缘：会长出菌，可能卡住',
    'Its Fungi':
        '其中的菌',
    'Counted as grown':
        '算作已长成',
    'Inside: foliage only, never jams':
        '内部：只产生 Foliage，从不卡住',
    'Only compost, none grown':
        '只用于堆肥，不会长成',
    'Emptied between cycles':
        '每个周期之间清空',
    'Growth Dispenser':
        '生长发射器',
    'Not modelled yet on Warped':
        '诡异菌岩上尚未建模',
    "On the edge (a side touching the platform's border) a growth dispenser fits beside a cleared dispenser. A fungus that generates there has a 40% chance to grow each cycle, and its stem then jams the clearing piston until the core resets. Inside the platform there's no room for one, so it never jams, but its fungi never grow and all its foliage is composted.":
        '在边缘（一侧紧贴平台边界）时，清除发射器旁可以放一个生长发射器。在那里生成的菌每个周期有 40% 的概率长成，其菌柄随后会卡住清除活塞，直到核心重置。在平台内部没有放它的空间，所以不会卡住，但其中的菌永远不会长成，所有 Foliage 都被堆肥。',
    'A small gold square marks a Fully Locked dispenser, an outlined one a Position Locked dispenser.':
        '金色小方块标记完全锁定的发射器，带边框的小方块标记位置锁定的发射器。',
    'More locked dispensers than the fewest dispensers searched.':
        '已锁定的发射器多于所搜索的最少发射器数量。',
})

TEMPLATES.update({
    "A dispenser can't be placed on a blocked block, but this layout has one at ({}, {}).":
        '发射器不能放在被阻挡的方块上，但此布局在 ({}, {}) 处有一个。',
})

TRANSLATIONS.update({
    'Internal Region Heatmap\n(Shrooms)': '内部区域热力图\n（菌光体）',
    'Internal Region Heatmap (Shrooms)': '内部区域热力图 （菌光体）',
    'Chance of a shroomlight generating in just the internal region': '仅在内部区域生成菌光体的概率',
    'Chance of a shroomlight generating in just the internal region.': '仅在内部区域生成菌光体的概率.',
    'External Region Heatmap\n(Warts)': '外部区域热力图\n（疣块）',
    'External Region Heatmap (Warts)': '外部区域热力图 （疣块）',
    'Chance of a wart block generating in just the external region': '仅在外部区域生成疣块的概率',
    'Chance of a wart block generating in just the external region.': '仅在外部区域生成疣块的概率.',
    'Corners Region Heatmap\n(Warts)': '角落区域热力图\n（疣块）',
    'Corners Region Heatmap (Warts)': '角落区域热力图 （疣块）',
    'Chance of a wart block generating in just the corners region': '仅在角落区域生成疣块的概率',
    'Chance of a wart block generating in just the corners region.': '仅在角落区域生成疣块的概率.',
    'Weeping Vines Heatmap': '垂泪藤热力图',
    'Chance of a weeping vine block generating around a grown crimson huge fungus': '在已长成的绯红 Huge Fungus 周围生成垂泪藤方块的概率',
    '3D spatial probability heatmap showing where weeping vines generate around a grown crimson huge fungus.': '三维空间概率热力图，显示垂泪藤在已长成的绯红 Huge Fungus 周围的生成位置。',
    'Optimal Multi-Block VRM Layout': '最优多方块 VRM 布局',
    'Provably optimal positions for pre-placed VRM wart blocks\nto maximise net wart blocks generated per huge fungus': '预放置 VRM 疣块的可证明最优位置，\n以最大化每株 Huge Fungus 的净疣块数',
    'Globally optimal 3D placement of pre-placed VRM wart blocks maximising net wart blocks per huge fungus (lifting mean yield from 62.97 to 76.96; colour-coded by marginal gain tier).': '预放置 VRM 疣块的全局最优三维布局，使每株 Huge Fungus 的净疣块数最大化（平均产量由 62.97 提升至 76.96；按边际收益等级着色）。',
})

TRANSLATIONS.update({
    'Min. Net Bone Meal': '最低净骨粉',
    "Type a minimum Net Bone Meal buffer (e.g. 0, 1.5, -2) or 'Off', then press Enter.": "输入最低净骨粉缓冲值（例如 0、1.5、-2）或 '关'，然后按 Enter。",
    'Highlighted band shows where changing Min. Net Bone Meal actually affects layouts:\n'
    '  • Left (red): higher fungi yield / lower net bone meal surplus\n'
    '  • Middle (orange): balanced efficiency vs yield\n'
    '  • Right (green): higher net bone meal surplus / more efficient\n'
    '  • Blue tick: current grid layout':
        '高亮区间显示调整“最低净骨粉”后布局实际会发生变化的范围：\n'
        '  • 左侧（红色）：产菌量更高 / 净骨粉盈余更低\n'
        '  • 中间（橙色）：效率与产量均衡\n'
        '  • 右侧（绿色）：净骨粉盈余更高 / 效率更高\n'
        '  • 蓝色刻度：当前网格布局',
    'Disable Net BM check': '禁用净骨粉检查',
    'Place ≥1 dispenser to highlight active Net BM range': '放置 ≥1 个发射器以高亮有效净骨粉范围',
    'Only layouts with at least this much net bone meal can be the best:': '只有净骨粉不少于此值的布局才能成为最佳：',
    'Tried, below the limit': '已尝试，低于下限',
    'Net bone meal:': '净骨粉：',
    'More fungi than the best, but below the net bone meal minimum': '菌产量高于最佳，但低于净骨粉下限',
    "Below the net bone meal minimum, so it doesn't count": '低于净骨粉下限，因此不计入',
    'This tool evaluates and optimises dispenser placement and firing order on a platform of nylium '
    'to maximise fungus production while meeting a minimum Net Bone Meal buffer.':
        '本工具评估并优化菌岩平台上发射器的摆放位置与发射顺序，在满足最低净骨粉缓冲的前提下最大化真菌产量。',
})

TEMPLATES.update({
    'Minimum per-harvest Net Bone Meal surplus required for optimal layouts\n'
    '(0 = self-sustaining, 1–3 = safety buffer for blast chamber & collection losses).\n'
    'Double-click the slider to reset to {}.':
        '最优布局所需的每次收获最低净骨粉盈余\n'
        '（0 = 自给自足，1–3 = 抵消 Blast Chamber 与收集损耗的安全缓冲）。\n'
        '双击滑块可重置为 {}。',
    'Active threshold: ~{} (max fungi ◀ ▶ efficient)': '有效阈值：~{}（最大产菌量 ◀ ▶ 高效率）',
    'Active range: {}–{} (max fungi ◀ ▶ efficient)': '有效范围：{}–{}（最大产菌量 ◀ ▶ 高效率）',
})

TRANSLATIONS.update({
    'Alternate Layout Tolerance': '备选布局容差',
    'GPU in use': 'GPU 使用中',
    'GPU not in use (this search runs on the CPU)': 'GPU 未使用（本次搜索在 CPU 上运行）',
    'GPU still starting up, using the CPU': 'GPU 仍在启动，正在使用 CPU',
    'GPU: not checked yet': 'GPU：尚未检测',
    "Another optimisation is running, so this one can't resume yet.\n\nPause it, cancel it or wait for it to finish first.":
        '另一个优化正在运行，因此此优化暂时无法继续。\n\n请先暂停、取消该优化，或等待其完成。',
})

TEMPLATES.update({
    'GPU in use ({})': 'GPU 使用中（{}）',
    'GPU in use • {}% busy': 'GPU 使用中 • 占用 {}%',
    'GPU in use ({}) • {}% busy': 'GPU 使用中（{}） • 占用 {}%',
    'GPU ready ({})': 'GPU 就绪（{}）',
    'GPU off in Config ({})': 'GPU 已在设置中关闭（{}）',
    'GPU unavailable ({})': 'GPU 不可用（{}）',
})


TRANSLATIONS.update({
    'The file does not look like a Stemlight layout (a field is missing, unknown or of the wrong type).': '该文件看起来不是 Stemlight 布局（缺少字段、字段未知或类型错误）。',
    "The blast chamber efficiency and run time can't be negative.": 'Blast Chamber 的效率和运行时间不能为负数。',
    'The platform size is not valid.': '平台尺寸无效。',
    'That file could not be found.': '找不到该文件。',
    'That file could not be opened (permission denied).': '无法打开该文件（权限被拒绝）。',
    "That file isn't a valid .litematic schematic. The file looks truncated or corrupted.": '该文件不是有效的 .litematic Schematic。文件似乎被截断或已损坏。',
    "That file isn't a valid .litematic schematic. It isn't a compressed Litematica file.": '该文件不是有效的 .litematic Schematic。它不是压缩的 Litematica 文件。',
    "That file isn't a valid .litematic schematic. The file could not be read.": '该文件不是有效的 .litematic Schematic。无法读取该文件。',
    "That file isn't a valid .litematic schematic. It doesn't contain readable Litematica data.": '该文件不是有效的 .litematic Schematic。其中没有可读取的 Litematica 数据。',
    'Copy Image': '复制图片',
    'Copied!': '已复制！',
    'Zoom:': '缩放：',
    'Saves the view as it is now: current zoom, angle and slice.': '按当前状态保存视图：当前缩放、角度和切片。',
    'Copies the view as it is now (current zoom, angle and slice) to the clipboard as an image.': '按当前状态将视图（当前缩放、角度和切片）以图片形式复制到剪贴板。',
    'Zoom the 3D view out (or scroll down over it).': '缩小 3D 视图（或在其上向下滚动）。',
    'Zoom the 3D view in (or scroll up over it).': '放大 3D 视图（或在其上向上滚动）。',
    'Show the whole platform again.': '重新显示整个平台。',
    'Copying images to the clipboard is not supported on macOS yet. Use Save Image instead.': 'macOS 暂不支持将图片复制到剪贴板。请改用“保存图片”。',
    'Install wl-clipboard (Wayland) or xclip (X11) to copy images.': '请安装 wl-clipboard（Wayland）或 xclip（X11）以复制图片。',
    'Copy Error': '复制出错',
    'No-clear brush': '禁清除画笔',
    "A blocked block can't be marked.": '被阻挡的方块无法标记。',
    "A block holding a cleared dispenser can't be marked as unable to be cleared.": '放有清除发射器的方块无法标记为不可清除。',
    "A block marked as unable to be cleared can't hold a cleared dispenser.": '标记为不可清除的方块无法放置清除发射器。',
    'No-clear brush: click or drag over blocks to mark them as unable to support a cleared dispenser (click a marked block to unmark it). Searches never make a dispenser there cleared; an uncleared one can still go there. Alt+click marks one block without the brush.\nEvery optimiser avoids marked blocks.': '禁清除画笔：点击或拖过方块，将其标记为无法支持清除发射器（点击已标记的方块可取消标记）。搜索绝不会在这些位置放置清除发射器；未清除的发射器仍可放在那里。按住 Alt 点击可不使用画笔而标记单个方块。\n所有优化器都会避开已标记的方块。',
    'Left-click: Dispenser • Right-click: Inspect Block': '左键：发射器 • 右键：查看方块',
    'Clear placed dispensers, blocked blocks & no-clear marks.\nShift-click: reset all parameters too.': '清除已放置的发射器、阻挡方块和禁清除标记。\nShift+点击：同时重置所有参数。',
    'Clear placed dispensers and blocked blocks.\nShift-click: reset all parameters too.': '清除已放置的发射器和阻挡方块。\nShift+点击：同时重置所有参数。',
    "Middle-click or Ctrl+Left-click a dispenser to toggle a clearing dispenser, or on nylium to toggle a blocked block.\n\nA cleared dispenser inside the platform only produces foliage. One on the edge also grows fungi (40% per cycle) and a grown stem jams it. Details are under Help -> What's this Tool For?\n\nWith 2+ cycles, switch on the No-clear brush under the grid (or Alt+click a tile) and click or drag over blocks that can't support a cleared dispenser to mark them. All three optimisers then never clear a dispenser there.\n\nRight-click any tile to inspect block and dispenser stats.\n\nClick the bottom-right corner badge of a placed dispenser (when 2+ dispensers are placed) to swap its firing order.\n\nShift-click Reset Grid (or use Reset All) to restore Crimson defaults.\n\nShift-click Export YAML / Import YAML to copy or paste layout YAML via clipboard.\n\nDouble-click the Min. Net Bone Meal or Blast Chamber Eff. slider to reset it to its default.": '中键点击或 Ctrl+左键点击发射器可切换清除发射器，点击菌岩可切换阻挡方块。\n\n平台内部的清除发射器只产出 Foliage。边缘上的还会催熟菌（每周期 40%），长出的菌柄会让它卡住。详情见 帮助 -> 此工具有什么用？\n\n周期数为 2 及以上时，打开网格下方的“禁清除画笔”（或按住 Alt 点击方块），然后点击或拖过无法支持清除发射器的方块来标记它们。此后三个优化器都绝不会在那里放置清除发射器。\n\n右键点击任意方块可查看方块与发射器数据。\n\n点击已放置发射器右下角的角标（放置 2 个及以上发射器时）可交换其发射顺序。\n\n按住 Shift 点击“重置网格”（或使用“全部重置”）可恢复绯红默认设置。\n\n按住 Shift 点击“导出 YAML / 导入 YAML”可通过剪贴板复制或粘贴布局 YAML。\n\n双击“最低净骨粉”或“Blast Chamber 效率”滑块可将其恢复为默认值。',
    "Middle-click or Ctrl+Left-click a dispenser to toggle a clearing dispenser, or on nylium to toggle a blocked block.\n\nA cleared dispenser inside the platform only produces foliage. One on the edge also grows fungi (40% per cycle) and a grown stem jams it. Details are under Help -> What's this Tool For?\n\nRight-click any tile to inspect block and dispenser stats.\n\nClick the bottom-right corner badge of a placed dispenser (when 2+ dispensers are placed) to swap its firing order.\n\nShift-click Reset Grid (or use Reset All) to restore Crimson defaults.\n\nShift-click Export YAML / Import YAML to copy or paste layout YAML via clipboard.\n\nDouble-click the Min. Net Bone Meal or Blast Chamber Eff. slider to reset it to its default.": '中键点击或 Ctrl+左键点击发射器可切换清除发射器，点击菌岩可切换阻挡方块。\n\n平台内部的清除发射器只产出 Foliage。边缘上的还会催熟菌（每周期 40%），长出的菌柄会让它卡住。详情见 帮助 -> 此工具有什么用？\n\n右键点击任意方块可查看方块与发射器数据。\n\n点击已放置发射器右下角的角标（放置 2 个及以上发射器时）可交换其发射顺序。\n\n按住 Shift 点击“重置网格”（或使用“全部重置”）可恢复绯红默认设置。\n\n按住 Shift 点击“导出 YAML / 导入 YAML”可通过剪贴板复制或粘贴布局 YAML。\n\n双击“最低净骨粉”或“Blast Chamber 效率”滑块可将其恢复为默认值。',
})

TEMPLATES.update({
    "The file is missing the required field '{}'.": '文件缺少必需字段“{}”。',
    "Unknown nylium type '{}' (expected 0 = Warped or 1 = Crimson).": '未知的菌岩类型“{}”（应为 0 = 诡异 或 1 = 绯红）。',
    "The value of '{}' is not a number.": '“{}”的值不是数字。',
    "The value of '{}' is not a finite number.": '“{}”的值不是有限数字。',
    'Imported layout ({} dispensers outside the grid were skipped)': '已导入布局（已跳过 {} 个位于网格之外的发射器）',
    'Limited to layers 1-{}': '限制为第 1-{} 层',
    'Could not copy the image:\n{}': '无法复制图片：\n{}',
})

TRANSLATIONS.update({
})
TEMPLATES.update({
    'Imported layout ({} no-clear marks were skipped)': '已导入布局（已跳过 {} 个禁清除标记）',
    'Imported layout ({} dispensers outside the grid and {} no-clear marks were skipped)': '已导入布局（已跳过 {} 个位于网格之外的发射器和 {} 个禁清除标记）',
})

TRANSLATIONS.update({
    'Wart Occlusion & Jamming': '疣块遮挡与堵塞',
    "Cleared dispensers\n\nA piston clears the foliage off a cleared dispenser's nylium between cycles, so it can produce again.\n\nOn the edge (a side touching the platform's border), a growth dispenser fits beside it. A fungus that generates there has a 40% chance to grow each cycle, and its stem then jams the clearing piston, so that dispenser produces nothing more until the core resets after the last cycle.\n\nInside the platform there's no room for a growth dispenser, so it never jams, but its fungi never grow either. Everything it produces is composted.\n\nWart blocks from grown fungi filling nearby gaps are covered by the Wart Occlusion & Jamming option in the Config menu. Not modelled yet: blocked blocks beside a cleared dispenser.\n\nOn Warped nylium, cleared dispensers follow the same rule: no fungus stays on the block, inside ones add nothing, and edge ones get a 40% growth chance each cycle.": '清除发射器\n\n每个周期之间，活塞会清掉清除发射器所在菌岩上的 Foliage，让它可以再次产出。\n\n在边缘（有一侧贴着平台边界）时，旁边能放一个催熟发射器。在那里生成的菌每个周期有 40% 的几率长大，长出的菌柄会卡住清理活塞，因此这个发射器在最后一个周期后核心重置之前不会再产出任何东西。\n\n在平台内部没有放催熟发射器的位置，所以永远不会卡住，但它上面的菌也永远不会长大。它产出的所有东西都会被堆肥。\n\n长大的菌产生的下界疣块填满附近空隙，由 Config 菜单中的 疣块遮挡与堵塞选项负责。尚未模拟：清除发射器旁边被阻挡的方块。\n\n在诡异菌岩上，清除发射器遵循同样的规则：方块上不会留下菌，内部的发射器没有产出，边缘的发射器每个周期有 40% 的几率长大。',
    'Shows Outputs, Block Stats and the heatmap preview as if Wart Occlusion & Jamming and Air-Space Root Popping were both on, even if you searched with them off. Searches, exports and saved layouts keep your own settings.': '让 Outputs、Block Stats 和热力图预览按疣块遮挡与堵塞、空气空间根须破坏都开启的情况显示，即使你搜索时把它们关了。搜索、导出和保存的布局仍使用你自己的设置。',
    'Counts wart blocks and stems that grown fungi put in the layer above the platform: they can block foliage and jam dispensers in later cycles. On by default; Crimson only.': '计算长大的菌放在平台上方一层 的疣块和菌柄：它们可能挡住 Foliage，并在之后的周期卡住发射器。默认开启；仅限 Crimson。',
    'Counts roots and foliage destroyed when a growing fungus takes the air space above them. On by default; Crimson only.': '计算正在长大的菌占用根须和 Foliage 上方空气空间 时被破坏的根须和 Foliage。默认开启；仅限 Crimson。',
    'How many layers of the core above the platform (growth dispensers on layer 2, feeder hoppers on layer 3) block fungi from growing upwards.': '平台上方核心的多少层（第 2 层的催熟发射器、第 3 层的供料漏斗）会阻止菌向上长。',
    'How much of the leftover foliage you collect and compost back into bone meal (default 82.5%). Used by every Net Bone Meal figure.': '你收集并堆肥回骨粉的剩余 Foliage 的比例（默认 82.5%）。所有净骨粉数值都会用到。',
    'How close to the best score (in %) a Simulated Annealing layout must be to be listed as an alternative. Branch-and-Bound lists exact ties only.': 'Simulated Annealing 布局的得分必须与最佳得分相差多少（%）以内才会作为备选列出。Branch-and-Bound 只列出完全相同的结果。',
    'Air-Space Root Popping': '空气空间根须破坏',
    'Overhead Core Occlusion': '上方核心遮挡',
    'None (0 layers)': '无（0 层）',
    'Layer 2 (Growth Dispensers)': '第 2 层（生长发射器）',
    'Layers 2 & 3 (+ Feeder Hoppers)': '第 2 和 3 层（+ 供给漏斗）',
    'Post-Round Growth': '回合后生长',
    'Reset Duration (gt)': '重置时长 (gt)',
    'Unlim': '无限',
    '  • Stems / hr': '  • 菌柄 / 小时',
    'Expected huge-fungus stems harvested per hour.': '每小时预计收获的巨型菌菌柄数量。', "Extra 4gt growth cycles after the K foliage cycles before reset activates.\nLeftmost ('Unlim') assumes unlimited growth attempts (gamma_fin = 1).\nFinite values (0..10) apply cycle-indexed growth efficiencies gamma_c(x).\nOn 'Unlim', Stems/hr counts only what grows before a reset straight after the last cycle.": '在 K 个 Foliage 周期之后、重置生效之前额外增加的 4 gt 生长周期。\n最左侧（“无限”）表示假定生长尝试次数不受限制 (gamma_fin = 1)。\n有限值 (0..10) 使用按周期计的生长效率 gamma_c(x)。\n选择“无限”时，菌柄/小时只计入在最后一个周期后立即重置之前长成的部分。',
    'Stage-2 piston reset duration in game ticks (0..60 gt; 1 gt = 0.05 s).\nDetermines full core rounds/hr = 72000 / (4K + 4*post_growth + reset_gt) and Stems/hr.': '第 2 阶段活塞重置时长，单位为游戏刻 (0..60 gt；1 gt = 0.05 秒)。\n决定完整核心回合数/小时 = 72000 / (4K + 4*post_growth + reset_gt) 以及菌柄/小时。',
    'Branch-and-Bound does not support 3D y+1 wart occlusion or root popping yet; use Brute Force or Simulated Annealing.': 'Branch-and-Bound 暂不支持 3D y+1 疣块遮挡或根须破坏；请使用 Brute Force 或 Simulated Annealing。',
    'Branch-and-Bound does not support finite post-round growth cycles yet; use Simulated Annealing.': 'Branch-and-Bound 暂不支持有限的回合后生长周期；请使用 Simulated Annealing。',
    'Annealing': 'Annealing'})
TEMPLATES.update({
    '{} cyc': '{} 周期',
    'Round = {} gt ({} rounds/hr) x {} 3D stems/round.': '回合 = {} gt（{} 回合/小时）x {} 个 3D 菌柄/回合。'})

TRANSLATIONS.update({
    'Save Alternate Placements...': '保存备选摆放方案...',
    'Save Alternate Placements': '保存备选摆放方案',
    'No alternate placements to save yet. Run Optimise first.': '还没有可保存的备选摆放方案。请先运行优化。',
    'Text file': '文本文件',
    'needs 2+ cycles': '需要 2+ 个周期',
    'not modelled on Warped': '未对诡异菌岩建模',
})
TEMPLATES.update({
    '{} ({})': '{}（{}）',
    'Alternate placements saved to:\n{}': '备选摆放方案已保存到：\n{}',
})

TRANSLATIONS.update({
    "Middle-click (or Ctrl+click): toggle a dispenser's cleared state, or a nylium block's blocked state.\nCtrl+MouseWheel: zoom the grid.\nAlt+click: mark a block as unable to hold a cleared dispenser (or use the No-clear brush).": '中键点击（或 Ctrl+点击）：切换发射器的清除状态，或菌岩方块的阻挡状态。\nCtrl+鼠标滚轮：缩放网格。\nAlt+点击：将方块标记为无法支持清除发射器（或使用“禁清除画笔”）。',
    "Middle-click (or Ctrl+click): toggle a dispenser's cleared state, or a nylium block's blocked state.\nCtrl+MouseWheel: zoom the grid.": '中键点击（或 Ctrl+点击）：切换发射器的清除状态，或菌岩方块的阻挡状态。\nCtrl+鼠标滚轮：缩放网格。',
})

TEMPLATES.update({
    "The text is not a valid layout (problem near line {}).": "该文本不是有效的布局（问题出现在第 {} 行附近）。",
})

TRANSLATIONS.update({
    "The text is not a valid layout.": "该文本不是有效的布局。",
})

TRANSLATIONS.update({
    'Show Results With Full Realism': '以完全真实模式显示结果',
    "Shown with full realism: wart occlusion and root popping on. The optimiser's best score used your current settings.": '已用完全真实模式显示：疣块遮挡和根须破坏已开启。优化器的最佳得分使用的是你当前的设置。',
    'View > Show Results With Full Realism: the numbers in Outputs, Block Stats and the heatmap preview are worked out with wart occlusion and root popping on, even if you searched without them. Searches, exports and saved layouts still use your own settings.': '视图 > 以完全真实模式显示结果：输出、方块数据和热力图预览中的数值会在开启疣块遮挡和根须破坏的情况下计算，即使你搜索时没有开启。搜索、导出和已保存的布局仍使用你自己的设置。',
})

TEMPLATES.update({
    'Optimisation complete: found {} optimal layouts in 1 position within 0.01% of the best.': '优化完成：在 1 个位置找到 {} 个与最佳结果相差 0.01% 以内的最优布局。',
    'Optimisation complete: found {} optimal layouts in 1 position.': '优化完成：在 1 个位置找到 {} 个最优布局。',
    'Optimisation complete: found {} optimal layouts in {} positions within 0.01% of the best.': '优化完成：找到 {} 个与最佳结果相差 0.01% 以内的最优布局，分布在 {} 个位置。',
    'Optimisation complete: found {} optimal layouts in {} positions.': '优化完成：找到 {} 个最优布局，分布在 {} 个位置。',
})

# Foliage Model and Annealing Run Time tooltips
TRANSLATIONS.update({
    'Kirkwood (recommended) tracks overlaps between pairs of dispensers.\nExact Tracking tracks every combination and gets slow with many overlapping dispensers.\nLight treats dispensers as independent and is the fastest.':
        'Kirkwood（推荐）考虑发射器两两之间的重叠。\nExact Tracking 追踪所有组合，重叠的发射器较多时会变慢。\nLight 将各发射器视为相互独立，速度最快。',
    'How long Simulated Annealing searches. Other optimisers ignore it.\nA suggested time follows your settings until you pick one.':
        'Simulated Annealing 的搜索时长。其他优化器会忽略它。\n在你自行选择之前，建议时间会随设置而变化。',
})
