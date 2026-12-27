from pathlib import Path, PureWindowsPath


_ALLOWED_GIT_ARGUMENTS = frozenset(
    {
        ("rev-parse", "--show-toplevel"),
        ("rev-parse", "--verify", "--quiet", "HEAD^{commit}"),
        ("ls-files", "--cached", "-z"),
    }
)


def validate_git_arguments(args: tuple[str, ...]) -> None:
    if args not in _ALLOWED_GIT_ARGUMENTS:
        raise ValueError("Unsupported Git command or arguments.")


def workspace_file(root: Path, raw_path: str, *, for_write: bool) -> Path:
    """Resolve a file under an already-resolved workspace root."""
    windows_path = PureWindowsPath(raw_path)
    if (
        not raw_path.strip()
        or "\x00" in raw_path
        or windows_path.anchor
        or raw_path.endswith(("/", "\\"))
    ):
        raise ValueError("Expected a workspace-relative file path.")

    # Treat both separator styles consistently on Windows and Linux.
    parts = raw_path.replace("\\", "/").split("/")
    for part in parts:
        if (
            part in {"", ".", ".."}
            or ":" in part
            or part.endswith((" ", "."))
            or PureWindowsPath(part).is_reserved()
        ):
            raise ValueError("Expected a workspace-relative file path.")

    candidate = root.joinpath(*parts)

    if for_write:
        parent = candidate.parent.resolve(strict=True)
        resolved = parent / candidate.name
    else:
        resolved = candidate.resolve(strict=True)

    if not resolved.is_relative_to(root):
        raise ValueError("File resolves outside the workspace.")

    if for_write:
        relative_parts = resolved.relative_to(root).parts
        if any(part.casefold() == ".git" for part in (*parts, *relative_parts)):
            raise ValueError("Writing Git metadata is forbidden.")

    return resolved