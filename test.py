import os
import platform
import shutil
import subprocess
import unittest
from pathlib import Path

from dataclasses import dataclass

THIS_DIR = Path(__file__).parent.resolve()


def run_west(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["west", *args],
        capture_output=True,
        text=True,
        cwd=THIS_DIR,
    )


@dataclass
class NotFound:
    text: str


@dataclass
class ConfigAndDeviceTree:
    # Expected rows in .config
    config: list[str | NotFound]
    # Expected rows in devicetree_generated.h
    device: list[str | NotFound]


class WestCommandsTests(unittest.TestCase):
    WEST_TOPDIR: Path
    BUILD_DIR: Path

    @classmethod
    def setUpClass(cls):
        cls.WEST_TOPDIR = Path(run_west(["topdir"]).stdout.strip())
        cls.BUILD_DIR = THIS_DIR / "build"

    @unittest.skipUnless(
        platform.system() == "Linux", "zmk-test is only supported on Linux"
    )
    def test_zmk_test(self):
        test_build_dir = self.BUILD_DIR / THIS_DIR.name
        shutil.rmtree(test_build_dir, ignore_errors=True)

        result = run_west(["zmk-test", "tests", "-m", ".", "-d", str(test_build_dir)])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS: test", result.stdout, result.stdout + result.stderr)
        self.assertIn("PASS: studio", result.stdout, result.stdout + result.stderr)
        self.assertNotIn("FAILED: ", result.stdout, result.stdout + result.stderr)

    def test_zmk_build(self):
        self._test_zmk_build(
            {
                "runtime_macro_board_feature_disabled": ConfigAndDeviceTree(
                    config=[
                        'CONFIG_ZMK_KEYBOARD_NAME="Module Test"',
                        "CONFIG_ZMK_USB=y",
                        "CONFIG_ZMK_BLE=y",
                        "# CONFIG_ZMK_RUNTIME_MACRO is not set",
                    ],
                    device=[
                        "DT_COMPAT_HAS_OKAY_zmk_keymap",
                    ],
                ),
                "runtime_macro_board_with_rpc": ConfigAndDeviceTree(
                    config=[
                        "CONFIG_ZMK_STUDIO=y",
                        "CONFIG_ZMK_RUNTIME_MACRO=y",
                        "CONFIG_ZMK_RUNTIME_MACRO_STUDIO_RPC=y",
                        "CONFIG_ZMK_BEHAVIOR_LOCAL_ID_TYPE_CRC16=y",
                        "CONFIG_ZMK_CUSTOM_SETTINGS=y",
                        "CONFIG_ZMK_CUSTOM_SETTINGS_STUDIO_RPC=y",
                        "# CONFIG_ZMK_STUDIO_LOCKING is not set",
                        "CONFIG_ZMK_STUDIO_RPC_RX_BUF_SIZE=192",
                        "CONFIG_ZMK_CUSTOM_SETTINGS_LARGE_VALUE_MAX_SIZE=256",
                        # The handlers keep large step buffers off the RPC
                        # thread stack, so the module builds at the 4096 default
                        # (no bump needed - regression guard for the GetMacro
                        # RPC-thread stack overflow).
                        "CONFIG_ZMK_STUDIO_RPC_THREAD_STACK_SIZE=4096",
                        "CONFIG_ZMK_RUNTIME_MACRO_MAX_BYTES=256",
                        "CONFIG_ZMK_RUNTIME_MACRO_POOL_BYTES=1024",
                    ],
                    device=["DT_COMPAT_HAS_OKAY_cormoran_zmk_behavior_runtime_macro"],
                ),
                "runtime_macro_board_without_rpc": ConfigAndDeviceTree(
                    config=[
                        "CONFIG_ZMK_RUNTIME_MACRO=y",
                        "CONFIG_ZMK_RUNTIME_MACRO_TEST=y",
                        "CONFIG_ZMK_BEHAVIOR_LOCAL_ID_TYPE_CRC16=y",
                        "CONFIG_ZMK_CUSTOM_SETTINGS=y",
                        "# CONFIG_ZMK_STUDIO is not set",
                        "CONFIG_ZMK_CUSTOM_SETTINGS_LARGE_VALUE_MAX_SIZE=256",
                        NotFound("CONFIG_ZMK_RUNTIME_MACRO_STUDIO_RPC"),
                    ],
                    device=[],
                ),
                "custom_settings_board": ConfigAndDeviceTree(
                    config=[
                        # Verify that zmk-feature-custom-settings is present and enabled
                        "zmk-feature-custom-settings",
                        "CONFIG_ZMK_STUDIO=y",
                        "CONFIG_ZMK_RUNTIME_MACRO=y",
                        "CONFIG_ZMK_RUNTIME_MACRO_STUDIO_RPC=y",
                        "CONFIG_ZMK_BEHAVIOR_LOCAL_ID_TYPE_CRC16=y",
                        "CONFIG_ZMK_CUSTOM_SETTINGS=y",
                        "CONFIG_ZMK_CUSTOM_SETTINGS_STUDIO_RPC=y",
                        "# CONFIG_ZMK_STUDIO_LOCKING is not set",
                        "CONFIG_ZMK_STUDIO_RPC_RX_BUF_SIZE=192",
                        "CONFIG_ZMK_LOW_PRIORITY_THREAD_STACK_SIZE=2048",
                        "CONFIG_ZMK_CUSTOM_SETTINGS_LARGE_VALUE_MAX_SIZE=256",
                        # The handlers keep large step buffers off the RPC
                        # thread stack, so the module builds at the 4096 default
                        # (no bump needed - regression guard for the GetMacro
                        # RPC-thread stack overflow).
                        "CONFIG_ZMK_STUDIO_RPC_THREAD_STACK_SIZE=4096",
                    ],
                    device=[],
                ),
                "runtime_macro_board_dt_defaults": ConfigAndDeviceTree(
                    config=[
                        "CONFIG_ZMK_RUNTIME_MACRO=y",
                        "CONFIG_ZMK_BEHAVIOR_LOCAL_ID_TYPE_CRC16=y",
                        "CONFIG_ZMK_CUSTOM_SETTINGS_LARGE_VALUE_MAX_SIZE=256",
                    ],
                    device=[
                        # Verify the devicetree default macro node in the
                        # runtime-macro-dt-defaults snippet was matched and compiled.
                        "DT_COMPAT_HAS_OKAY_cormoran_runtime_macro_default",
                    ],
                ),
            }
        )

    def _test_zmk_build(
        self, artifacts_and_expected_build_params: dict[str, ConfigAndDeviceTree]
    ):

        for artifact in artifacts_and_expected_build_params.keys():
            shutil.rmtree(self.BUILD_DIR / artifact, ignore_errors=True)

        result = run_west(
            [
                "zmk-build",
                "tests/zmk-config",
                "-m",
                ".",
                "-d",
                str(self.BUILD_DIR),
                "-q",
                "-P",
                "1",
            ]
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        for artifact, entries in artifacts_and_expected_build_params.items():
            artifact_dir = self.BUILD_DIR / artifact / "zephyr"
            config_path = artifact_dir / ".config"
            device_tree_path = (
                artifact_dir
                / "include"
                / "generated"
                / "zephyr"
                / "devicetree_generated.h"
            )
            self._test_strings_in_file(
                config_path, entries.config, f"{artifact} config"
            )
            if entries.device:
                self._test_strings_in_file(
                    device_tree_path, entries.device, f"{artifact} device tree"
                )
            self.assertTrue(
                (artifact_dir / "zmk.uf2").exists(),
                f"{artifact} zmk.uf2 is missing in {artifact_dir}",
            )

        self._check_ram(
            self.BUILD_DIR / "runtime_macro_board_with_rpc" / "zephyr" / "zmk.elf"
        )

    def _check_ram(self, elf: Path):
        nm = shutil.which("arm-zephyr-eabi-nm") or "nm"
        symbols = subprocess.check_output([nm, "-S", str(elf)], text=True)
        sizes = {
            fields[-1]: int(fields[1], 16)
            for line in symbols.splitlines()
            if len(fields := line.split()) == 4
        }
        total = next(
            int(row.split()[0], 16)
            for row in symbols.splitlines()
            if row.endswith(" _image_ram_size")
        )
        # One encoded body plus work items, and one shared List/Get snapshot.
        limits = {
            "player": 448,
            "snapshot": 384,
            "zmk_rpc_custom_subsystem_response_buffer_cormoran__runtime_macro": 128,
        }
        report = [
            "### Runtime macro RAM on XIAO BLE with Studio",
            f"Total RAM: {total:,} bytes",
            "",
            "| Symbol | Bytes | Budget |",
            "| --- | ---: | ---: |",
        ]
        for name, limit in limits.items():
            report.append(f"| `{name}` | {sizes.get(name, 'missing')} | {limit} |")
        if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(summary, "a", encoding="utf-8") as out:
                print("\n".join(report), file=out)
        for name, limit in limits.items():
            self.assertIn(name, sizes)
            self.assertLessEqual(sizes[name], limit, name)

    def _test_strings_in_file(
        self, file_path: Path, expected_strings: list[str | NotFound], hint: str
    ):
        self.assertTrue(file_path.exists(), f"{hint}: {file_path} is missing")
        file_text = file_path.read_text()

        for expected in expected_strings:
            if isinstance(expected, NotFound):
                if expected.text in file_text:
                    self.fail(
                        f"{hint}: {expected.text} found in {file_path}, but it should not be present"
                    )
            else:
                if expected not in file_text:
                    self.fail(f"{hint}: {expected} not found in {file_path}")


if __name__ == "__main__":
    unittest.main()
