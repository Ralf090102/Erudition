"""What a vault declares about itself: its manifest and its note interface.

The one place that reads the two files; R6 in `tests/test_code_rules.py`
refuses a call of their loaders anywhere else.
"""

from __future__ import annotations

from functools import cached_property
from pathlib import Path

from erudition.config import EruditionConfig
from erudition.interface import Interface, load_interface
from erudition.manifest import DEFAULT_MANIFEST_PATH, Manifest, load_manifest


class Vault:
    """One reading: each file is read on first use and kept, so a step sees
    one state of the vault. A pull or another session can change the files, so
    every hook step and every request makes its own `Vault`; what lives longer
    keeps the config.

    A file that can't be read raises ManifestError or InterfaceError where it
    is first used, and is read again on the next use."""

    def __init__(self, path: Path, manifest_path: str = DEFAULT_MANIFEST_PATH):
        self.path = Path(path)
        self.manifest_path = manifest_path

    @classmethod
    def of(cls, config: EruditionConfig) -> Vault:
        """The configured vault, its manifest where the config says. A bare
        path has it at the default place, where `erudition access` and
        `erudition bootstrap` write it."""
        return cls(config.vault_path, config.manifest_path)

    @classmethod
    def with_manifest(cls, path: Path, manifest: Manifest) -> Vault:
        """The vault as a `manifest` the caller has read declares it."""
        vault = cls(path)
        vault.manifest = manifest
        return vault

    @cached_property
    def manifest(self) -> Manifest:
        """The defaults for a vault without one."""
        return load_manifest(self.path, self.manifest_path)

    @cached_property
    def interface(self) -> Interface | None:
        """None when the manifest names none."""
        return load_interface(self.path, self.manifest)
