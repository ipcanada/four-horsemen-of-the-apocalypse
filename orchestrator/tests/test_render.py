from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("vmrender", ROOT / "vms" / "render.py")
assert spec and spec.loader
render = importlib.util.module_from_spec(spec)
spec.loader.exec_module(render)


def _filled() -> dict:
    inv = render.load_inventory(ROOT / "vms" / "inventory.example.yaml")
    inv["lan_bridge"] = "br-lan"
    inv["orchestrator"]["ssh_authorized_key"] = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIexamplekey horsemen"
    for index, gpu in enumerate(inv["gpus"]):
        gpu["numa_node"] = 0 if index < 2 else 1
        gpu["host_cpu"] = 2 + index
        gpu["gpu_bdf"] = f"0000:3{index}:00.0"
        gpu["audio_bdf"] = f"0000:3{index}:00.1"
    return inv


class RenderTests(unittest.TestCase):
    def test_example_renders_and_reports_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            code = render.main(["--inventory", str(ROOT / "vms" / "inventory.example.yaml"), "--out", str(out)])
            gpu0 = (out / "gpu0.xml").read_text(encoding="utf-8")
            orch = (out / "orchestrator.xml").read_text(encoding="utf-8")
            dhcp = (out / "dnsmasq-horsemen.conf").read_text(encoding="utf-8")
        self.assertEqual(code, 2)
        self.assertEqual(gpu0.count("<interface "), 1)
        self.assertIn("<model type='e1000e'/>", gpu0)
        self.assertIn("listen='127.0.0.1'", gpu0)
        self.assertIn("<locked/>", gpu0)
        self.assertIn("br-horsemen", gpu0)
        self.assertIn("PLACEHOLDER GPU address", gpu0)
        self.assertNotIn("52:54:00:30:90:11", gpu0)
        self.assertEqual(orch.count("<interface "), 2)
        self.assertIn("<model type='virtio'/>", orch)
        self.assertNotIn("hostdev", orch)
        self.assertIn("port=0", dhcp)
        self.assertIn("dhcp-option=3", dhcp)
        self.assertNotIn("192.168.100.1,", dhcp)
        self.assertNotIn("192.168.100.1\n", dhcp)
        self.assertEqual(
            render.main(["--inventory", str(ROOT / "vms" / "inventory.example.yaml"), "--hugepage-plan"]),
            2,
        )

    def test_filled_inventory_is_clean_and_sizes_hugepages(self) -> None:
        inv = _filled()
        self.assertFalse(render.has_placeholders(inv))
        plan = {row["node"]: row["pages"] for row in render.hugepage_plan(inv)}
        self.assertEqual(plan, {"0": 64, "1": 64})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inventory.yaml"
            import yaml

            path.write_text(yaml.safe_dump(inv), encoding="utf-8")
            out = Path(tmp) / "out"
            code = render.main(["--inventory", str(path), "--out", str(out)])
            gpu0 = (out / "gpu0.xml").read_text(encoding="utf-8")
        self.assertEqual(code, 0)
        self.assertIn("bus='0x30'", gpu0)
        self.assertIn("nodeset='0'", gpu0)
        self.assertNotIn("PLACEHOLDER", gpu0)


if __name__ == "__main__":
    unittest.main()
