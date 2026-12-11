"""Metadata, translation parity, manifest, and brand asset tests."""

from __future__ import annotations

import json
from pathlib import Path
import re
import struct
import tomllib

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPONENT_DIR = REPO_ROOT / "custom_components" / "rpi_power_ng"


def _flatten(obj: object, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(obj, dict):
        for key, value in obj.items():
            next_prefix = f"{prefix}.{key}" if prefix else str(key)
            out.update(_flatten(value, next_prefix))
    else:
        out[prefix] = str(obj)
    return out


def test_translations_match_strings_json() -> None:
    """Verify every translation file matches strings.json keys and placeholders."""
    strings = _flatten(
        json.loads((COMPONENT_DIR / "strings.json").read_text(encoding="utf-8"))
    )
    translation_files = sorted((COMPONENT_DIR / "translations").glob("*.json"))
    assert {file.stem for file in translation_files} == {"de", "en", "es", "fr", "pt"}

    for file in translation_files:
        trans = _flatten(json.loads(file.read_text(encoding="utf-8")))
        assert set(trans) == set(strings), f"Key mismatch in {file.name}"
        for key, source_val in strings.items():
            assert "[%key:" not in trans[key], f"Unresolved ref in {file.name}:{key}"
            assert set(re.findall(r"\{[^}]+\}", trans[key])) == set(
                re.findall(r"\{[^}]+\}", source_val)
            ), f"Placeholder mismatch in {file.name}:{key}"


def test_manifest_hassfest_key_order_and_versions() -> None:
    """Verify manifest.json key order and version parity with pyproject.toml."""
    manifest = json.loads((COMPONENT_DIR / "manifest.json").read_text(encoding="utf-8"))
    keys = list(manifest.keys())
    assert keys[:2] == ["domain", "name"]
    assert keys[2:] == sorted(keys[2:])

    pyproject = tomllib.loads(
        (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )
    assert manifest["version"] == pyproject["project"]["version"]
    assert manifest["requirements"] == pyproject["project"]["dependencies"]


def test_hacs_json_and_brand_images() -> None:
    """Verify hacs.json zip_release settings and brand PNG dimensions."""
    hacs = json.loads((REPO_ROOT / "hacs.json").read_text(encoding="utf-8"))
    assert "render_readme" not in hacs
    assert hacs["zip_release"] is True
    assert hacs["filename"] == "rpi_power_ng.zip"
    assert hacs["homeassistant"] == "2026.3.0"

    expected_sizes = {"icon.png": (256, 256), "icon@2x.png": (512, 512)}
    for filename, expected_dims in expected_sizes.items():
        header = (COMPONENT_DIR / "brand" / filename).read_bytes()
        assert header[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", header[16:24]) == expected_dims
