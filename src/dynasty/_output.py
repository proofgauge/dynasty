"""Keep the previous export readable until its replacement is ready."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dynasty.config import RenderConfig
    from dynasty.models import DynastyDoc


def source_paths(doc: DynastyDoc, cfg: RenderConfig) -> tuple[Path, ...]:
    audio = None if cfg.audio in {"synth", "bed", "1", "true"} else cfg.audio
    return tuple(Path(p) for p in (doc.source_path, cfg.file, cfg.config, audio) if p)


def _check_paths(destination: Path, inputs: tuple[Path, ...], captions: bool) -> None:
    seen = [(path, path.resolve()) for path in inputs]
    outputs = (destination, destination.with_suffix(".srt")) if captions else (destination,)
    for target in outputs:
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError(f"Choose a regular output file: {target}")
        resolved = target.resolve()
        for other, known in seen:
            if (
                resolved == known
                or known in resolved.parents
                or resolved in known.parents
                or (target.is_file() and other.is_file() and target.samefile(other))
            ):
                raise ValueError(f"Choose separate input and output files: {target} and {other}")
        seen.append((target, resolved))


@contextmanager
def staged_output(
    destination: Path, *, inputs: tuple[Path, ...] = (), captions: bool = False,
    allow_empty: bool = False,
) -> Iterator[Path]:
    """Preserve the extension for encoders and keep rename on one filesystem."""
    destination = destination.absolute()
    inputs = tuple(path.absolute() for path in inputs)
    _check_paths(destination, inputs, captions)
    destination.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(prefix=".dynasty-", dir=destination.parent) as directory:
        staged = Path(directory) / destination.name
        yield staged
        subtitle = staged.with_suffix(".srt")
        paired = subtitle != staged and subtitle.is_file()
        _check_paths(destination, inputs, paired or captions)
        if staged.is_symlink() or not staged.is_file() or (
            not allow_empty and not staged.stat().st_size
        ):
            raise RuntimeError(f"No data produced for {destination.name}")
        if destination.is_file():
            staged.chmod(destination.stat().st_mode & 0o777)
        # Do not expose a new subtitle file if writing the video failed.
        if captions and not paired:
            raise RuntimeError("Missing subtitle output")
        if not paired:
            staged.replace(destination)
            return
        previous = destination.with_suffix(".srt")
        if subtitle.is_symlink() or not subtitle.stat().st_size:
            raise RuntimeError("No subtitle data produced")
        backup = staged.parent / f"{staged.name}.previous"
        if previous.exists():
            copy2(previous, backup)
            subtitle.chmod(previous.stat().st_mode & 0o777)
        subtitle.replace(previous)
        try:
            staged.replace(destination)
        except OSError:
            if backup.exists():
                backup.replace(previous)
            else:
                previous.unlink(missing_ok=True)
            raise
