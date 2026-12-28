"""Deterministic traversal and bounded reads of a stable local tree."""

import os
import stat
from dataclasses import dataclass, field
from pathlib import Path

from .analysis import Module, SourceError, parse_module
from .contract import Blocked

EXCLUDED = {"__pycache__", "venv", "node_modules", "dist", "build", "site-packages"}


class InvalidRoot(Exception):
    """The supplied directory cannot be inspected."""


@dataclass(frozen=True)
class Limits:
    candidates: int = 2_000
    file_bytes: int = 512 * 1024
    total_bytes: int = 20 * 1024 * 1024


DEFAULT_LIMITS = Limits()


@dataclass
class Inventory:
    files: list[Module] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)
    truncated: bool = False


def _children(
    directory: Path, inventory: Inventory, root: Path
) -> list[tuple[str, Path, bool]]:
    entries = []
    with os.scandir(directory) as children:
        for child in children:
            if child.name.startswith("."):
                continue
            path = directory / child.name
            try:
                if child.is_symlink() or path.is_junction():
                    continue
                is_dir = child.is_dir(follow_symlinks=False)
                if is_dir:
                    if child.name in EXCLUDED:
                        continue
                elif not child.name.endswith(".py") or not child.is_file(follow_symlinks=False):
                    continue
            except OSError:
                inventory.warnings.append(
                    {"path": path.relative_to(root).as_posix(), "code": "io_error"}
                )
                continue
            relative = path.relative_to(root).as_posix()
            # The trailing slash orders a.py before a/child.py, even at a budget cutoff.
            entries.append((relative + "/" if is_dir else relative, path, is_dir))
    return sorted(entries, reverse=True)


def scan(
    directory: Path,
    limits: Limits = DEFAULT_LIMITS,
    *,
    capture: dict[str, bytes] | None = None,
    snapshot: dict[str, bytes] | None = None,
) -> Inventory:
    """Optionally keep exact parsed bytes for preselected paths only."""
    result = Inventory()
    try:
        if directory.is_symlink() or directory.is_junction():
            raise InvalidRoot("repository root cannot be a link or junction")
        root = directory.resolve(strict=True)
        if not root.is_dir():
            raise InvalidRoot("repository root must be a directory")
        stack = _children(root, result, root)
    except (OSError, RuntimeError, ValueError) as exc:
        raise InvalidRoot("repository root must be a readable directory") from exc

    count = consumed = 0
    while stack:
        relative, path, is_dir = stack.pop()
        try:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or path.is_junction():
                continue
            if not path.resolve(strict=True).is_relative_to(root):
                continue
            if is_dir:
                if stat.S_ISDIR(info.st_mode):
                    stack.extend(_children(path, result, root))
                continue
            if not stat.S_ISREG(info.st_mode):
                continue
            if count >= limits.candidates or consumed >= limits.total_bytes:
                result.truncated = True
                break
            count += 1
            size = info.st_size
            if size > limits.file_bytes:
                raise SourceError("too_large")
            if size > limits.total_bytes - consumed:
                result.truncated = True
                break
            with path.open("rb") as stream:
                data = stream.read(size)
                consumed += len(data)
                if len(data) != size or os.fstat(stream.fileno()).st_size != size:
                    raise SourceError("io_error")
            result.files.append(parse_module(relative, data))
            if snapshot is not None:
                if len(snapshot) >= 128 or consumed > 2 * 1024 * 1024:
                    raise Blocked("SNAPSHOT_LIMIT")
                snapshot[relative] = data
            if capture is not None and relative in capture:
                capture[relative] = data
        except SourceError as error:
            result.warnings.append({"path": relative, "code": str(error)})
        except (OSError, RuntimeError):
            result.warnings.append({"path": relative.rstrip("/"), "code": "io_error"})

    result.warnings.sort(key=lambda warning: (warning["path"], warning["code"]))
    if snapshot is not None and (result.truncated or result.warnings):
        raise Blocked("INCOMPLETE_SNAPSHOT")
    return result
