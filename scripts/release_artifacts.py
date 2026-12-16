"""Release artifact checks shared by Meters release tooling."""

from __future__ import annotations

import hashlib
import ntpath
import re
import shutil
import stat
import zipfile
from pathlib import Path, PureWindowsPath


REQUIRED_EXES = {
    "Meters Tool.exe",
    "meters-tool.exe",
    "meters-tool-webui-launcher.exe",
    "meters-tool-webui-host.exe",
}

# The unified Windows directory carries the Desktop executable, the shared
# PyInstaller bundle, its license notices, and the offline Help/static assets.
REQUIRED_BUNDLE_FILES = REQUIRED_EXES | {
    "LICENSE",
    "THIRD_PARTY_NOTICES.txt",
    "third_party/licenses/zeroconf-COPYING",
    "_internal/meters_tool_cli/help/cli.html",
    "_internal/meters_tool_cli/help/cli.zh-TW.html",
    "_internal/meters_tool_cli/help/supported-models.html",
    "_internal/meters_tool_cli/help/supported-models.zh-TW.html",
    "_internal/meters_tool_cli/help/help.css",
    "_internal/meters_tool_webui/static/index.html",
    "_internal/meters_tool_webui/static/styles.css",
    "_internal/meters_tool_webui/static/app.js",
    "_internal/meters_tool_webui/static/help/webui.html",
    "_internal/meters_tool_webui/static/help/webui.zh-TW.html",
    "_internal/meters_tool_webui/static/help/supported-models.html",
    "_internal/meters_tool_webui/static/help/supported-models.zh-TW.html",
    "_internal/meters_tool_webui/static/help/help.css",
}

FORBIDDEN_BUNDLE_FILES = {
    "_internal/meters_tool_cli/help/webui.html",
    "_internal/meters_tool_cli/help/webui.zh-TW.html",
    "_internal/meters_tool_webui/static/help/cli.html",
    "_internal/meters_tool_webui/static/help/cli.zh-TW.html",
}


def release_names(version: str) -> tuple[str, str, str, str]:
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+(?:[a-zA-Z0-9.+-]*)", version):
        raise ValueError("Invalid release version")
    return (
        f"meters-tool-{version}-windows-x64.zip",
        f"meters_tool-{version}-py3-none-any.whl",
        f"meters_tool-{version}.tar.gz",
        "checksums.txt",
    )


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return _hash(stream)


def _hash(stream) -> str:
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def linked(path: Path) -> bool:
    try:
        info = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return False
    # Windows exposes junctions through lstat even before Python 3.12.
    return (stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1))


def _exact_files(directory: Path, names: tuple[str, ...]) -> None:
    if linked(directory) or not directory.is_dir():
        raise ValueError("Expected a regular release directory")
    entries = list(directory.iterdir())
    if {entry.name for entry in entries} != set(names) or any(
        linked(entry) or not entry.is_file() for entry in entries
    ):
        raise ValueError("Release directory must contain exactly the expected regular files")


def write_checksums(directory: Path, version: str) -> dict[str, str]:
    names = release_names(version)
    _exact_files(directory, names[:-1])
    hashes = {name: sha256_file(directory / name) for name in names[:-1]}
    with (directory / names[-1]).open("x", encoding="utf-8", newline="\n") as stream:
        stream.writelines(f"{hashes[name]}  {name}\n" for name in sorted(hashes))
    return verify_assets(directory, version)


def verify_assets(
    directory: Path, version: str, *, accepted_hashes: dict[str, str] | None = None
) -> dict[str, str]:
    names = release_names(version)
    _exact_files(directory, names)
    entries: dict[str, str] = {}
    for line in (directory / names[-1]).read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})  (.+)", line)
        if not match or match[2] not in names[:-1] or match[2] in entries:
            raise ValueError("Malformed, duplicate, or unexpected checksum entry")
        entries[match[2]] = match[1].lower()
    actual = {name: sha256_file(directory / name) for name in names}
    if entries != {name: actual[name] for name in names[:-1]}:
        raise ValueError("Release SHA-256 mismatch")
    if accepted_hashes is not None and actual != accepted_hashes:
        raise ValueError("Release files differ from acceptance report")
    return actual


def _reserved_windows_name(part: str) -> bool:
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(part)
    return PureWindowsPath(part).is_reserved()


def _member_parts(name: str) -> tuple[str, ...]:
    parts = tuple(name.removesuffix("/").split("/"))
    for part in parts:
        if (
            not part
            or part in {".", ".."}
            or part[-1] in ". "
            or re.search(r'[<>:"\\|?*\x00-\x1f]', part)
            or _reserved_windows_name(part)
        ):
            raise ValueError(f"Unsafe ZIP member: {name!r}")
    return parts


def _validate_layout(files: dict[str, str], dirs: set[str]) -> None:
    if not REQUIRED_BUNDLE_FILES <= files.keys():
        missing = sorted(REQUIRED_BUNDLE_FILES - files.keys())
        raise ValueError(f"Missing required Windows bundle file: {missing[0]}")
    if FORBIDDEN_BUNDLE_FILES & files.keys():
        raise ValueError("CLI and WebUI Help must stay in their own directories")
    if any(
        name == "meters_tool_cli/help" or name.startswith("meters_tool_cli/help/")
        or name == "meters_tool_webui/static/help"
        or name.startswith("meters_tool_webui/static/help/")
        for name in files.keys() | dirs
    ):
        raise ValueError("Duplicate Help outside _internal")
    if {name for name in dirs if name.split("/")[-1].casefold() == "_internal"} != {
        "_internal"
    } or "resources" not in dirs:
        raise ValueError("Expected one shared root _internal directory and resources")
    for name in files.keys() | dirs:
        folded = name.casefold()
        if folded == "resources/backend" or folded.startswith("resources/backend/"):
            raise ValueError("Duplicate Desktop backend")
        if folded.endswith("-portable.exe"):
            raise ValueError("Unexpected portable executable")


def _tree_manifest(root: Path) -> tuple[dict[str, str], set[str]]:
    if linked(root) or not root.is_dir():
        raise ValueError("Expected a regular build directory")
    files: dict[str, str] = {}
    dirs: set[str] = set()
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        _member_parts(name)
        if linked(path):
            raise ValueError(f"Linked build output: {name}")
        if path.is_dir():
            dirs.add(name)
        elif path.is_file():
            files[name] = sha256_file(path)
        else:
            raise ValueError(f"Unexpected build output: {name}")
    _validate_layout(files, dirs)
    return files, dirs


def _zip_manifest(archive: zipfile.ZipFile, version: str):
    root = f"meters-tool-{version}"
    files: dict[str, str] = {}
    dirs: set[str] = set()
    index: dict[str, tuple[str, bool]] = {}
    explicit: set[str] = set()
    members = []
    for member in archive.infolist():
        parts = _member_parts(member.orig_filename)
        if parts[0] != root:
            raise ValueError("ZIP must contain only the versioned root")
        mode = stat.S_IFMT(member.external_attr >> 16)
        directory = member.is_dir()
        if mode not in (0, stat.S_IFDIR if directory else stat.S_IFREG):
            raise ValueError("Unexpected ZIP member type")
        if len(parts) == 1 and not directory:
            raise ValueError("Versioned ZIP root must be a directory")
        full = "/".join(parts)
        if full.casefold() in explicit:
            raise ValueError("Duplicate ZIP member")
        explicit.add(full.casefold())
        for count in range(1, len(parts) + 1):
            name = "/".join(parts[:count])
            is_dir = count < len(parts) or directory
            value = (name, is_dir)
            if index.setdefault(name.casefold(), value) != value:
                raise ValueError("Conflicting ZIP member paths")
            if is_dir and count > 1:
                dirs.add("/".join(parts[1:count]))
        relative = "/".join(parts[1:])
        if not directory:
            with archive.open(member) as stream:
                files[relative] = _hash(stream)
        members.append((member, parts))
    _validate_layout(files, dirs)
    return files, dirs, members


def create_windows_zip(source: Path, destination: Path, version: str) -> None:
    release_names(version)
    expected = _tree_manifest(source)
    root = f"meters-tool-{version}"
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(source, root)
        for path in sorted(source.rglob("*")):
            archive.write(path, f"{root}/{path.relative_to(source).as_posix()}")
    with zipfile.ZipFile(destination) as archive:
        files, dirs, _ = _zip_manifest(archive, version)
    if (files, dirs) != expected:
        raise ValueError("ZIP differs from the built Desktop directory")


def extract_windows_zip(path: Path, destination: Path, version: str) -> Path:
    release_names(version)
    with zipfile.ZipFile(path) as archive:
        files, dirs, members = _zip_manifest(archive, version)
        destination.mkdir(parents=False, exist_ok=False)
        for member, parts in members:
            target = destination.joinpath(*parts)
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, target.open("xb") as output:
                    shutil.copyfileobj(source, output)
    root = destination / f"meters-tool-{version}"
    if _tree_manifest(root) != (files, dirs):
        raise ValueError("Extracted files differ from ZIP contents")
    return root
