"""
nexora/environment/repository.py
---------------------------------
Repository loader for the Nexora environment.

Responsible for preparing a local directory to be mounted into Docker.
Phase 3 supports local path mounts only.
Git URL cloning is planned for a later phase.
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class Repository:
    """
    Represents a local repository to be mounted into the Docker sandbox.

    Validates the path exists and is a directory before mounting.
    """

    def __init__(self, local_path: str) -> None:
        self.local_path = Path(local_path).resolve()
        self._validate()

    def _validate(self) -> None:
        if not self.local_path.exists():
            raise FileNotFoundError(
                f"Repository path does not exist: {self.local_path}"
            )
        if not self.local_path.is_dir():
            raise ValueError(
                f"Repository path is not a directory: {self.local_path}"
            )
        logger.info("Repository: validated local path %s", self.local_path)

    @property
    def mount_path(self) -> str:
        """Absolute path on the host to mount into the container."""
        return str(self.local_path)

    @property
    def name(self) -> str:
        """Directory name — used as the container working directory name."""
        return self.local_path.name

    @property
    def container_workdir(self) -> str:
        """Path inside the container where the repo will be mounted."""
        return f"/workspace/{self.name}"

    def __repr__(self) -> str:
        return f"Repository(local_path={self.local_path})"
