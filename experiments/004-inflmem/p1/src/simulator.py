"""兼容层：P1 的 simulator 已抽到 experiments/004-inflmem/shared/simulator.py（共享模拟器 v1.0.0）。

本文件只把共享模块的公开名字重新导出，保证
- P1 的 run_p1.py / make_figures.py 照常 `from simulator import ...`；
- P2 adapter 按文件路径加载本文件时行为不变。
请不要在这里改逻辑，改动请提到 shared/simulator.py。
"""
import importlib.util as _ilu
import sys as _sys
from pathlib import Path as _Path

_PATH = _Path(__file__).resolve().parents[2] / "shared" / "simulator.py"
_NAME = "inflmem_shared_simulator"
if _NAME in _sys.modules:
    _mod = _sys.modules[_NAME]
else:
    _spec = _ilu.spec_from_file_location(_NAME, _PATH)
    _mod = _ilu.module_from_spec(_spec)
    _sys.modules[_NAME] = _mod
    _spec.loader.exec_module(_mod)

globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
