"""共享模拟器回归测试。

在仓库根目录运行：
    python -m unittest discover -s experiments/004-inflmem/shared/tests -v
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
EXP = SHARED.parent
P1 = EXP / "p1"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sim = _load("inflmem_shared_simulator", SHARED / "simulator.py")

# P1 已提交结果里“主实验”部分（不含参数扫描）的文件；共享实现必须逐数复现。
P1_RESULT_FILES = [
    "effects_summary.csv", "metrics_by_seed.csv", "classification.csv",
    "confusion_matrix.csv", "type_profile_biased.csv", "dose_response.csv",
]


class SharedSimTests(unittest.TestCase):
    def test_default_config_equals_p1_config(self):
        a = json.loads((SHARED / "configs" / "default.json").read_text(encoding="utf-8"))
        b = json.loads((P1 / "configs" / "p1_default.json").read_text(encoding="utf-8"))
        self.assertEqual(a, b)

    def test_generation_is_deterministic(self):
        cfg = sim.load_config()
        for dom in cfg["domains"]:
            r1 = sim.generate_records(cfg, dom, "biased", 3)
            r2 = sim.generate_records(cfg, dom, "biased", 3)
            self.assertEqual(r1, r2)

    def test_writer_view_strips_all_gt_fields(self):
        cfg = sim.load_config()
        for cond in cfg["conditions"]:
            for r in sim.generate_records(cfg, "shopping", cond, 0, with_gt=False):
                self.assertFalse(set(r) & set(sim.GT_FIELDS), cond)

    def test_strict_writer_view_is_whitelist_without_metadata(self):
        cfg = sim.load_config()
        banned = {"seed", "condition", "phase", "negcontrol_attribute",
                  "independent_choice", "independent_choices"} | set(sim.GT_FIELDS)
        for cond in cfg["conditions"]:
            for r in sim.generate_records(cfg, "travel", cond, 2, with_gt=False):
                self.assertLessEqual(set(r), set(sim.STRICT_WRITER_FIELDS))
                self.assertFalse(set(r) & banned, cond)
                self.assertNotIn("seed", r)

    def test_crn_null_user_has_same_choices_as_no_rec_free_draws(self):
        # 零模型（用户不受影响）下，独立选择只取决于潜在偏好和共同随机数：
        # biased_no_influence 与 randomized_no_influence 的独立选择必须完全相同。
        cfg = sim.load_config()
        a = sim.generate_records(cfg, "shopping", "biased_no_influence", 1)
        b = sim.generate_records(cfg, "shopping", "randomized_no_influence", 1)
        self.assertEqual([r["independent_choices"] for r in a], [r["independent_choices"] for r in b])

    def test_p1_shim_reexports_shared_objects(self):
        shim = _load("p1_sim_shim_under_test", P1 / "src" / "simulator.py")
        self.assertIs(shim.simulate, sim.simulate)
        self.assertEqual(shim.GT_FIELDS, sim.GT_FIELDS)

    def test_p1_regression_numbers_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(
                [sys.executable, str(P1 / "src" / "run_p1.py"), "--config", str(P1 / "configs" / "p1_default.json"),
                 "--out", tmp, "--skip-sweep"],
                check=True, capture_output=True, cwd=str(P1))
            for f in P1_RESULT_FILES:
                old = pd.read_csv(P1 / "results" / f)
                new = pd.read_csv(Path(tmp) / "results" / f)
                with self.subTest(file=f):
                    # 允许 1e-9 的浮点求和顺序差异（不同 pandas 版本），其余必须完全相同
                    pd.testing.assert_frame_equal(old, new, check_exact=False, rtol=1e-9, atol=1e-12)


if __name__ == "__main__":
    unittest.main()
