import numpy as np
import yaml
from dataclasses import dataclass, field, asdict
from typing import TypeAlias, Any, List, Dict, Tuple, Callable, Optional


# Custom representer for tuples
def represent_tuple(dumper, data):
    return dumper.represent_sequence("tag:yaml.org,2002:python/tuple", data)

# Custom constructor for tuples
def construct_tuple(loader, node):
    return tuple(loader.construct_sequence(node))

# Register the custom representer and constructor with PyYAML
yaml.add_representer(tuple, represent_tuple)
yaml.add_constructor("tag:yaml.org,2002:python/tuple", construct_tuple)


NyliumType: TypeAlias = int
ClearedStatus: TypeAlias = bool


@dataclass
class Dimensions:
    length: int
    width: int
    
@dataclass
class Dispenser:
    row: int
    col: int
    timestamp: int
    cleared: ClearedStatus
    pin: int = 0  # 0 free, 1 position locked (cell fixed), 2 fully locked (cell and cleared state fixed)

    def __post_init__(self):
        self.pin = int(self.pin)
        self.row = int(self.row)
        self.col = int(self.col)
        self.timestamp = float(self.timestamp) if isinstance(self.timestamp, float) or type(self.timestamp).__module__ == "numpy" and np.issubdtype(type(self.timestamp), np.floating) else int(self.timestamp)
        self.cleared = int(self.cleared)  # always the 0 / 1 of UNCLEARED / CLEARED

    def copy(self):
        return Dispenser(self.row, self.col, self.timestamp, self.cleared, self.pin)
 
@dataclass
class PlayerlessCore:
    num_disps: int
    disp_coords: List[Dispenser]
    size: Dimensions
    nylium_type: NyliumType
    cycles: int
    blocked_blocks: List[Tuple[int, int]]
    wb_per_fungus: float
    blast_chamber_effic: float
    run_time: int
    additional_property: bool # For future use
    solver_type: str = "kirkwood"
    optimiser_mode: str = "bnb"
    include_cleared: Optional[bool] = None  # "Include cleared in search"; only set in YAML
    min_disps: Optional[int] = None  # dispenser count range searched (None: just ``num_disps``)
    max_disps: Optional[int] = None
    min_net_bm: Optional[float] = None  # minimum per-harvest Net Bone Meal buffer (None = unconstrained)
    no_clear_blocks: List[Tuple[int, int]] = field(default_factory=list)  # blocks that can't support a cleared dispenser
    post_growth_cycles: Optional[int] = None  # extra 4gt growth cycles after K foliage cycles (None = unlimited, gamma_fin=1)
    reset_ticks: int = 0  # Stage-2 reset duration in game ticks (0..60 gt), used for rounds/hr and stems/hr
    wart_occlusion: bool = True  # [P1 §11.1] PBLOCK ring-2 wart occlusion & wart-induced cleared-dispenser jamming at y_plat+1
    root_popping: bool = True  # [P1 §11.1] placeHat air-space root thinning at y_plat+1
    overhead_occluded_layers: int = 0  # [Paper 03] 0=none, 1=layer 2 (dy=1 growth disps), 2=layers 2&3 (+ hoppers)
        
    def to_payload(self) -> dict:
        payload = asdict(self)
        if self.include_cleared is None:
            del payload["include_cleared"]
        else:
            payload["include_cleared"] = bool(self.include_cleared)
        for key in ("min_disps", "max_disps"):
            if payload[key] is None:
                del payload[key]
            else:
                payload[key] = int(payload[key])
        payload["min_net_bm"] = None if self.min_net_bm is None else float(self.min_net_bm)
        payload["num_disps"] = int(self.num_disps)
        payload["cycles"] = int(self.cycles)
        payload["nylium_type"] = int(self.nylium_type)
        payload["run_time"] = int(self.run_time)
        payload["wb_per_fungus"] = float(self.wb_per_fungus)
        payload["blast_chamber_effic"] = float(self.blast_chamber_effic)
        payload["additional_property"] = bool(self.additional_property)
        payload["size"] = {"length": int(self.size.length), "width": int(self.size.width)}
        payload["blocked_blocks"] = [[int(r), int(c)] for r, c in self.blocked_blocks]
        if self.no_clear_blocks:  # only written when some are marked, so older readers still open the file
            payload["no_clear_blocks"] = [[int(r), int(c)] for r, c in self.no_clear_blocks]
        else:
            payload.pop("no_clear_blocks", None)
        for key, default in (("post_growth_cycles", None), ("reset_ticks", 0),
                             ("wart_occlusion", True), ("root_popping", True),
                             ("overhead_occluded_layers", 0)):
            if payload.get(key) == default:
                payload.pop(key, None)
        payload["disp_coords"] = [
            {
                "row": int(d.row),
                "col": int(d.col),
                "timestamp": float(d.timestamp) if isinstance(d.timestamp, float) else int(d.timestamp),
                "cleared": bool(d.cleared) if isinstance(d.cleared, bool) else int(d.cleared),
                **({"pin": int(d.pin)} if d.pin else {}),  # only written for locked dispensers
            }
            for d in self.disp_coords
        ]
        return payload

    def to_yaml_str(self) -> str:
        return yaml.dump(self.to_payload())

    def to_yaml(self, file_path: str):
        payload = self.to_payload()
        with open(file_path, 'w', encoding='utf-8') as file:
            yaml.dump(payload, file)

    @classmethod
    def from_yaml_str(cls, yaml_text: str):
        data = yaml.load(yaml_text, Loader=yaml.FullLoader)
        if not isinstance(data, dict):
            raise ValueError("Clipboard does not contain a valid YAML layout.")
        return cls.from_dict(data)

    @classmethod
    def from_yaml(cls, file_path: str):
        with open(file_path, 'r', encoding='utf-8-sig', errors='replace') as file:  # Notepad may add a BOM
            data = yaml.load(file, Loader=yaml.FullLoader)
            if not isinstance(data, dict):
                raise ValueError("File does not contain a valid YAML layout.")
            # Convert the dictionary to the original dataclass format
            return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data):
        # Convert nested dictionaries if needed
        data = dict(data)
        data['disp_coords'] = [Dispenser(**disp) for disp in data['disp_coords']]
        data['size'] = Dimensions(**data['size'])
        data['no_clear_blocks'] = [tuple(b) for b in (data.get('no_clear_blocks') or [])]
        if 'post_growth_cycles' in data and data['post_growth_cycles'] is not None:
            data['post_growth_cycles'] = max(0, int(data['post_growth_cycles']))
        if 'reset_ticks' in data:
            data['reset_ticks'] = max(0, min(60, int(data['reset_ticks'] or 0)))
        for bkey in ('wart_occlusion', 'root_popping'):
            if bkey in data:
                data[bkey] = bool(data[bkey])
        if 'overhead_occluded_layers' in data:
            data['overhead_occluded_layers'] = max(0, min(2, int(data['overhead_occluded_layers'] or 0)))
        if 'wb_per_fungus' not in data:
            data['wb_per_fungus'] = 1_000_000.0
        if 'min_net_bm' in data:
            if data['min_net_bm'] is not None:
                data['min_net_bm'] = float(data['min_net_bm'])
        else:
            wb = float(data['wb_per_fungus'])
            data['min_net_bm'] = None if (wb >= 10_000.0 or abs(wb - 120.0) < 0.5) else 1.0
        return cls(**data)

@dataclass
class PlayerlessCoreOutput:
    total_foliage: float
    total_des_fungi: float
    bm_for_prod: float
    bm_for_grow: float
    bm_total: float
    disp_foliage_grids: np.ndarray
    disp_des_fungi_grids: np.ndarray
    disp_bm_used: Optional[List[float]] = None
    # The dispensers in the order the per-dispenser arrays above use (firing order); the layout's own list is left as is
    disp_coords: Optional[List[Dispenser]] = None

@dataclass
class PlayerlessCoreDistOutput:
    total_foliage_grid: np.ndarray
    total_des_fungi_grid: np.ndarray
    disp_foliage_grids: np.ndarray
    disp_des_fungi_grids: np.ndarray
    sprouts_grid: np.ndarray
    twisting_grid: np.ndarray
    bm_for_prod: float
    disp_bm_used: Optional[List[float]] = None

@dataclass
class PlayerfulCoreOutput:
    avg_stems: float
    avg_shrooms: float
    avg_warts: float
    stems_effic: float
    shrooms_effic: float
    wb_per_fungus: float
    vrm0s: int
    vrm1s: int
    vrm2s: int
    vrm3s: int 

@dataclass    
class DisplayInfo:
    output_label: Dict
    output_value: Dict
    info_label: Dict
    info_value: Dict
    selected_block: Tuple[int, int]

@dataclass
class SimAnnealingParams:
    optimise_func: Callable
    current_energy: float
    optimal_energy: float
    initial_solution: Any
    current_solution: Any
    best_solution: Any
    start_temp: float
    end_temp: float
    time_budget: float # Seconds the cooling schedule is spread over
    max_iterations: Optional[int] = None # Replaces the clock when set (for deterministic runs)
    iterations: int = 0
    solver_type: str = "light"
