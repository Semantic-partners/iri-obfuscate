import json
import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "commit.sh"
BRANCH = "main"


def git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=_base_env()
    )
    return result.stdout.strip()


def _base_env() -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"GITHUB_TOKEN", "ACT", "GITHUB_REPOSITORY", "GITHUB_API_URL"}
        and not k.startswith("GIT_")
    }
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    return env


def clone(bare: Path, dest: Path) -> Path:
    subprocess.run(
        ["git", "clone", "-q", str(bare), str(dest)], check=True, capture_output=True, env=_base_env()
    )
    git(dest, "config", "user.name", "Test")
    git(dest, "config", "user.email", "test@example.com")
    return dest


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, Path]:
    bare = tmp_path / "origin.git"
    subprocess.run(
        ["git", "init", "-q", "--bare", "-b", BRANCH, str(bare)],
        check=True,
        capture_output=True,
        env=_base_env(),
    )
    work = clone(bare, tmp_path / "work")
    (work / "out").mkdir()
    (work / "out" / "a_obfuscated.ttl").write_text("a\n")
    (work / "out" / "old_obfuscated.ttl").write_text("old\n")
    (work / "out" / "x_obfuscated.ttl").write_text("x\n")
    (work / "out" / "x_pub.ttl").write_text("x\n")
    (work / "README.md").write_text("readme\n")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "initial")
    git(work, "push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}")
    return bare, work


def run_script(work: Path, **overrides: str) -> subprocess.CompletedProcess[str]:
    env = _base_env()
    env.update(
        {
            "OUTPUT_ROOT": "out",
            "COMMIT_MESSAGE": "chore(obfuscation): regenerate [skip ci]",
            "TARGET_BRANCH": BRANCH,
        }
    )
    env.update(overrides)
    return subprocess.run(
        ["bash", str(SCRIPT)], cwd=work, env=env, capture_output=True, text=True
    )


def bare_head(bare: Path) -> str:
    return git(bare, "rev-parse", f"refs/heads/{BRANCH}")


def show(bare: Path, path: str) -> str:
    return git(bare, "show", f"{BRANCH}:{path}")


def test_no_changes(repo):
    bare, work = repo
    before = bare_head(bare)
    result = run_script(work)
    assert result.returncode == 0, result.stderr
    assert "no changes" in result.stdout
    assert bare_head(bare) == before


def test_commits_only_outputs(repo):
    bare, work = repo
    (work / "out" / "a_obfuscated.ttl").write_text("a2\n")
    (work / "README.md").write_text("changed\n")
    result = run_script(work)
    assert result.returncode == 0, result.stderr
    head = bare_head(bare)
    assert result.stdout.strip().splitlines()[-1] == head
    assert show(bare, "out/a_obfuscated.ttl") == "a2"
    assert show(bare, "README.md") == "readme"
    assert git(work, "status", "--porcelain") == "M README.md"
    author = git(bare, "log", "-1", "--format=%an <%ae>|%cn <%ce>", BRANCH)
    bot = "github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>"
    assert author == f"{bot}|{bot}"


def test_deletion_staged(repo):
    bare, work = repo
    (work / "out" / "old_obfuscated.ttl").unlink()
    result = run_script(work)
    assert result.returncode == 0, result.stderr
    files = git(bare, "ls-tree", "-r", "--name-only", BRANCH).splitlines()
    assert "out/old_obfuscated.ttl" not in files
    assert "out/a_obfuscated.ttl" in files


def test_rebase_retry(repo, tmp_path):
    bare, work = repo
    other = clone(bare, tmp_path / "other")
    (other / "unrelated.txt").write_text("unrelated\n")
    git(other, "add", "unrelated.txt")
    git(other, "commit", "-q", "-m", "unrelated")
    git(other, "push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}")

    (work / "out" / "a_obfuscated.ttl").write_text("a3\n")
    result = run_script(work)
    assert result.returncode == 0, result.stderr
    subjects = git(bare, "log", "--format=%s", BRANCH).splitlines()
    assert subjects[:2] == ["chore(obfuscation): regenerate [skip ci]", "unrelated"]
    assert show(bare, "out/a_obfuscated.ttl") == "a3"
    assert show(bare, "unrelated.txt") == "unrelated"
    assert result.stdout.strip().splitlines()[-1] == bare_head(bare)


def test_push_fails_twice(repo):
    bare, work = repo
    hook = bare / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    before = bare_head(bare)
    (work / "out" / "a_obfuscated.ttl").write_text("a4\n")
    result = run_script(work)
    assert result.returncode == 1
    assert "commit: false" in result.stderr
    assert "branch protection" in result.stderr
    assert bare_head(bare) == before


def test_skips_status_without_token(repo):
    bare, work = repo
    (work / "out" / "a_obfuscated.ttl").write_text("a5\n")
    result = run_script(
        work, GITHUB_API_URL="http://127.0.0.1:9", GITHUB_REPOSITORY="o/r"
    )
    assert result.returncode == 0, result.stderr
    assert "skipping commit status" in result.stdout
    assert result.stdout.strip().splitlines()[-1] == bare_head(bare)


def test_custom_suffix(repo):
    bare, work = repo
    (work / "out" / "x_pub.ttl").write_text("pub2\n")
    (work / "out" / "x_obfuscated.ttl").write_text("obf2\n")
    result = run_script(work, OUTPUT_SUFFIX="_pub")
    assert result.returncode == 0, result.stderr
    assert show(bare, "out/x_pub.ttl") == "pub2"
    assert show(bare, "out/x_obfuscated.ttl") == "x"
    assert git(work, "status", "--porcelain") == "M out/x_obfuscated.ttl"


def test_posts_status_with_token(repo):
    bare, work = repo
    received: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append(
                {
                    "path": self.path,
                    "auth": self.headers["Authorization"],
                    "body": json.loads(body),
                }
            )
            self.send_response(201)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    try:
        (work / "out" / "a_obfuscated.ttl").write_text("a6\n")
        result = run_script(
            work,
            GITHUB_TOKEN="t0ken",
            GITHUB_REPOSITORY="o/r",
            GITHUB_API_URL=f"http://127.0.0.1:{server.server_port}",
            STATUS_CONTEXT="ctx",
            NO_PROXY="*",
            no_proxy="*",
        )
        thread.join(timeout=5)
    finally:
        server.server_close()
    assert result.returncode == 0, result.stderr
    sha = bare_head(bare)
    assert result.stdout.strip().splitlines()[-1] == sha
    assert received == [
        {
            "path": f"/repos/o/r/statuses/{sha}",
            "auth": "Bearer t0ken",
            "body": {
                "state": "success",
                "context": "ctx",
                "description": "Obfuscated outputs are up to date",
            },
        }
    ]
