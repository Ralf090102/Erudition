"""What a vault declares about itself: its manifest, its note interface and
the Erudition version it wants.

The one place that calls the two files' loaders and asks the manifest for its
version; R6 and R9 in `tests/test_code_rules.py` refuse both anywhere else.
"""

from __future__ import annotations

from functools import cached_property
from pathlib import Path

from erudition.config import EruditionConfig
from erudition.interface import Interface, load_interface
from erudition.manifest import DEFAULT_MANIFEST_PATH, Manifest, load_manifest

TYPE_CHECKING = False
if TYPE_CHECKING:
    from erudition.pins import Pin


class Vault:
    """One reading: each file is read on first use and kept, so a step sees
    one state of the vault. A pull or another session can change the files, so
    every hook step and every request makes its own `Vault`; what lives longer
    keeps the config.

    A file that doesn't parse or validate raises ManifestError or
    InterfaceError where it is first used, any other failure to read it comes
    through as it is, and the next use reads it again."""

    def __init__(self, path: Path, manifest_path: str = DEFAULT_MANIFEST_PATH):
        self.path = Path(path)
        self._manifest_path = manifest_path

    @classmethod
    def of(cls, config: EruditionConfig) -> Vault:
        """The configured vault, its manifest where the config says: the way
        in for whoever holds a config (R6). A bare path has it at the default
        place, where `erudition access` and `erudition bootstrap` write it."""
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
        return load_manifest(self.path, self._manifest_path)

    @cached_property
    def interface(self) -> Interface | None:
        """None when the manifest names none."""
        return load_interface(self.path, self.manifest)

    @property
    def pin(self) -> Pin:
        """The Erudition version the vault wants. Read again at each use: a
        page's server keeps a `Vault` for as long as the manifest stays the
        same, and `System/pins.toml` changes without it."""
        from erudition.pins import pin_of

        return pin_of(self.path, self.manifest.erudition_version)
