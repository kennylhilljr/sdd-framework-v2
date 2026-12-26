"""Run a command in a clean copy of the last commit, with no network and an empty home folder."""

import contextlib
import functools
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

# Parts of the home folder that hold tools and no personal data.
TOOLS = (
    ".nvm",
    ".pyenv",
    ".rustup",
    ".cargo/bin",
    ".local/share/uv",
    ".local/bin",
    ".bun/bin",
    ".deno/bin",
    "go/bin",
)
# A new network namespace starts with localhost down. This turns it on, then becomes the given command.
LOCALHOST = (
    "import fcntl, os, socket, struct, sys\n"
    "fcntl.ioctl(socket.socket(), 0x8914, struct.pack('16sh22x', b'lo', 1))\n"
    "os.execvp(sys.argv[1], sys.argv[1:])"
)
UNSHARE = ["unshare", "-rn", sys.executable, "-I", "-c", LOCALHOST]
NOT_ISOLATED = "not isolated: this system cannot block the network for a command."


class NotIsolated(ValueError):
    """Commands cannot be isolated here, and nobody accepted that."""


IGNORED = shutil.ignore_patterns(".git", "node_modules", ".venv", "venv", "__pycache__")


@contextlib.contextmanager
def clean_copy(root):
    """Yield (folder, notes). The working copy is only read."""
    root = Path(root).resolve()
    with tempfile.TemporaryDirectory(prefix="sdd-") as tmp:
        tmp = Path(tmp).resolve()
        work, notes = tmp / "repo", []
        top = _git(root, "rev-parse", "--show-toplevel")
        if top and _git(root, "rev-parse", "HEAD"):
            # An empty template keeps hooks from the owner's machine out of the copy.
            # sdd: SDD-35
            p = subprocess.run(
                ["git", "clone", "-q", "--no-hardlinks", "--template=", top, str(work)],
                capture_output=True,
                text=True,
            )
            if p.returncode:
                raise ValueError(f"git could not copy {top}: {p.stderr.strip()}")
            if _git(root, "status", "--porcelain"):
                notes.append("uncommitted changes are not in the copy")
            work = work / root.relative_to(Path(top).resolve())
        else:
            shutil.copytree(root, work, ignore=IGNORED)
            notes.append("no commit found, so the copy holds the files as they are")
        for name in ("home", "tmp"):
            (tmp / name).mkdir()
        yield work, notes


def _git(root, *args):
    p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ""


@functools.lru_cache
def isolation():
    """The tool that can block the network here, or None."""
    tries = {
        "darwin": (
            "sandbox-exec",
            [
                "sandbox-exec",
                "-p",
                "(version 1)(allow default)(deny network*)",
                "/usr/bin/true",
            ],
        ),
        "linux": ("unshare", [*UNSHARE, "true"]),
    }
    name, cmd = tries.get(sys.platform, (None, None))
    if (
        name
        and shutil.which(name)
        and subprocess.run(cmd, capture_output=True).returncode == 0
    ):
        return name
    return None


def require(weak):
    """Notes for the report. Without isolation nothing may run unless the person accepted that."""
    if isolation():
        return []
    # sdd: SDD-21
    if not weak:
        raise NotIsolated(f"{NOT_ISOLATED} Add --weak to run without that protection")
    return [f"{NOT_ISOLATED} It ran without that protection"]


def _profile(base):
    home = Path.home().resolve()
    tools = " ".join(f'(subpath "{home / t}")' for t in TOOLS)
    return (
        '(version 1)(allow default)(deny network*)(allow network-outbound (remote ip "localhost:*"))(allow network-bind network-inbound (local ip "localhost:*"))'
        f'(deny file-read* (subpath "{home}"))(allow file-read* (literal "{home}") {tools} (subpath "{base}"))'
        f'(allow file-read-metadata (subpath "{home}"))'
        f'(deny file-write*)(allow file-write* (subpath "{base}") (regex #"^/dev/"))'
    )


def prepare(work, commands, timeout=600):
    """Run the setup commands. A copy that is not ready can prove nothing, so a failure stops the whole command."""
    for command in commands:
        code, out = run(command, work, network=True, timeout=timeout)
        if code:
            raise ValueError(
                f"setup failed: {command} ended with code {code}. The end of its output:\n{out.strip()[-1500:]}"
            )


def run(command, work, network=False, timeout=600):
    """(exit code, output). 124 means it ran out of time."""
    base = next(p for p in Path(work).parents if p.name.startswith("sdd-"))
    keep = {
        k: os.environ[k]
        for k in ("PATH", "LANG", "LC_ALL", "SYSTEMROOT", "PYENV_ROOT", "RUSTUP_HOME")
        if k in os.environ
    }
    env = {
        **keep,
        "HOME": str(base / "home"),
        "TMPDIR": str(base / "tmp"),
        "CI": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    cmd = ["/bin/bash", "-c", command]
    if not network:
        env.update(
            dict.fromkeys(
                ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"),
                "http://127.0.0.1:9",
            )
        )
        if isolation() == "sandbox-exec":
            cmd = ["sandbox-exec", "-p", _profile(base), *cmd]
        elif isolation() == "unshare":
            cmd = [*UNSHARE, *cmd]
    with tempfile.TemporaryFile(dir=base) as log:
        p = subprocess.Popen(
            cmd,
            cwd=work,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            code = p.wait(timeout)
        except subprocess.TimeoutExpired:
            code = 124
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        log.seek(0)
        return code, log.read().decode("utf-8", "replace")
