"""Run the action locally with act, against a git repo whose only remote is a local bare repo.

Nothing here talks to GitHub repositories: the action is taken from this checkout
(--local-repository) and pushes go to a bare repo inside the test repo's .git folder.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ACTION = "Semantic-partners/iri-obfuscate@v1"
IMAGE = "ubuntu-latest=catthehacker/ubuntu:act-latest"

WORKFLOW = """name: Obfuscate ontologies
on:
  pull_request:
  push:
    branches: [main]
concurrency:
  group: obfuscate-${{{{ github.head_ref || github.ref }}}}
  cancel-in-progress: true
jobs:
  obfuscate:
    runs-on: ubuntu-latest
    permissions:
      contents: write
      statuses: write
    steps:
      - uses: actions/checkout@v5
      - uses: Semantic-partners/iri-obfuscate@v1
{with_block}"""


def act_available() -> bool:
    if not shutil.which("act") or not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.org", *args],
        cwd=repo, check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()


def remote(repo: Path) -> Path:
    return repo / ".git" / "remote.git"


def init_repo(repo: Path, with_inputs: dict[str, str] | None = None, workflow_path: str = ".github/workflows/obfuscate.yml") -> Path:
    """Turn a folder into a git repo on main, with a local bare repo as its only remote."""
    with_block = ""
    if with_inputs:
        with_block = "        with:\n" + "".join(f"          {k}: {v}\n" for k, v in with_inputs.items())
    wf = repo / workflow_path
    wf.parent.mkdir(parents=True, exist_ok=True)
    wf.write_text(WORKFLOW.format(with_block=with_block))
    if not (repo / ".git").exists():
        git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "initial state")
    use_local_remote(repo)
    git(repo, "push", "-q", "origin", "main")
    return repo


def use_local_remote(repo: Path) -> None:
    """Drop every remote and make a fresh local bare repo the only one, as origin."""
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote(repo))], check=True)
    # A shallow clone can only be pushed when the receiver accepts shallow history.
    git(repo, "--git-dir", str(remote(repo)), "config", "receive.shallowUpdate", "true")
    for name in git(repo, "remote").split():
        git(repo, "remote", "remove", name)
    git(repo, "remote", "add", "origin", str(remote(repo)))
    assert_only_local_remotes(repo)


def clone_copy(source: Path, dest: Path) -> Path:
    """Copy an existing git clone without touching it; the copy is on main and has only a local remote."""
    subprocess.run(
        ["git", "clone", "-q", "--local", "--no-hardlinks", str(source), str(dest)],
        check=True, capture_output=True,
    )
    git(dest, "checkout", "-qB", "main")
    use_local_remote(dest)
    return dest


def assert_only_local_remotes(repo: Path) -> None:
    for line in git(repo, "remote", "-v").splitlines():
        url = line.split()[1]
        assert url.startswith("/"), f"refusing to run: remote {url} is not a local path"


def run_act(
    repo: Path, event: str, payload: dict | None = None, workflows: str | None = None,
) -> subprocess.CompletedProcess:
    """Run act for an event. `workflows` (-W) limits the run to one workflow file or folder."""
    assert_only_local_remotes(repo)
    cmd = [
        "act", event, "--bind", "-P", IMAGE, "--pull=false", "--action-offline-mode",
        "--local-repository", f"{ACTION}={REPO_ROOT}",
    ]
    if workflows is not None:
        cmd += ["-W", workflows]
    if payload is not None:
        event_file = repo.parent / f"{repo.name}-event.json"
        event_file.write_text(json.dumps(payload))
        cmd += ["-e", str(event_file)]
    # No -s GITHUB_TOKEN: without a token nothing can reach GitHub.
    return subprocess.run(cmd, cwd=repo, capture_output=True, text=True, timeout=900)


def pr_payload(repo: Path, head: str, fork: bool = False) -> dict:
    this = str(remote(repo))  # act derives github.repository from the origin URL
    head_repo = "someone-else/fork" if fork else this
    return {"pull_request": {
        "head": {"ref": head, "repo": {"full_name": head_repo}},
        "base": {"ref": "main", "repo": {"full_name": this}},
    }}


def remote_log(repo: Path, branch: str) -> list[str]:
    return git(repo, "--git-dir", str(remote(repo)), "log", "--format=%an|%s", branch).splitlines()


def remote_changed_files(repo: Path, branch: str) -> list[str]:
    out = git(repo, "--git-dir", str(remote(repo)), "show", "--name-only", "--format=", branch)
    return [line for line in out.splitlines() if line]
