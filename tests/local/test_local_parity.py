"""Parity of uri-obfuscate with a repository's previous obfuscation script (marker: local).

The cases live outside version control, in local-validation/cases.yml, because they
describe private repositories. Run with:

    URI_OBFUSCATE_LOCAL_REPOS=<folder with the clones> python -m pytest -m local -s

Each clone is only read: tests work on a copy whose only remote is a local bare repo.
"""

import os
import shutil
from pathlib import Path

import pytest
import yaml

from acthelpers import (
    REPO_ROOT, WORKFLOW, act_available, clone_copy, git, pr_payload, remote_changed_files,
    remote_log, run_act,
)
from uri_obfuscate.cli import main
from uri_obfuscate.config import load_config
from uri_obfuscate.parity import compare_trees

LOCAL_DIR = REPO_ROOT / "local-validation"
CASES_FILE = LOCAL_DIR / "cases.yml"
REPOS = os.environ.get("URI_OBFUSCATE_LOCAL_REPOS")
OUR_WORKFLOW = ".github/workflows/uri-obfuscate.yml"
BOT_MESSAGE = "github-actions[bot]|chore(obfuscation): regenerate obfuscated ontologies [skip ci]"

pytestmark = [
    pytest.mark.local,
    pytest.mark.skipif(not REPOS or not CASES_FILE.exists(),
                       reason="set URI_OBFUSCATE_LOCAL_REPOS and provide local-validation/cases.yml"),
]

CASES = yaml.safe_load(CASES_FILE.read_text()) if CASES_FILE.exists() else []
by_case = pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])


def copy_case(case: dict, tmp_path: Path) -> Path:
    source = Path(REPOS) / case["clone"]
    repo = clone_copy(source, tmp_path / case["name"])
    shutil.copy(LOCAL_DIR / case["config"], repo / ".uri-obfuscate.yml")
    return repo


def old_outputs(repo: Path, output_root: Path, suffix: str) -> dict[str, str]:
    """The committed outputs at HEAD, keyed by their path under output-root."""
    rel_root = output_root.relative_to(repo).as_posix()
    files = git(repo, "ls-files", "--", rel_root).splitlines()
    return {
        Path(f).relative_to(rel_root).as_posix(): git(repo, "show", f"HEAD:{f}") + "\n"
        for f in files if f.endswith(f"{suffix}.ttl")
    }


def write(repo: Path, monkeypatch, capsys) -> str:
    monkeypatch.chdir(repo)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    capsys.readouterr()
    assert main(["write"]) == 0
    return capsys.readouterr().out


@by_case
def test_cli_parity(case, tmp_path, monkeypatch, capsys):
    repo = copy_case(case, tmp_path)
    cfg, _ = load_config(repo / ".uri-obfuscate.yml")
    old = old_outputs(repo, cfg.output_root, cfg.output_suffix)
    write(repo, monkeypatch, capsys)
    report = compare_trees(
        cfg.source_root, old, cfg.output_root, cfg.output_suffix, cfg.namespaces,
        case["expected-readable"],
    )
    with capsys.disabled():
        print(f"\n[{case['name']}] {report.summary()}")
    assert report.ok, report.summary()
    assert len(report.files) == case["expected-outputs"]


@by_case
def test_idempotent(case, tmp_path, monkeypatch, capsys):
    repo = copy_case(case, tmp_path)
    write(repo, monkeypatch, capsys)
    before = git(repo, "status", "--porcelain")
    assert "Nothing to update." in write(repo, monkeypatch, capsys)
    assert git(repo, "status", "--porcelain") == before
    assert main(["check"]) == 0


@pytest.mark.act
@pytest.mark.skipif(not act_available(), reason="act and a running Docker are needed")
@by_case
def test_act_pr(case, tmp_path, monkeypatch, capsys):
    repo = copy_case(case, tmp_path)
    for path in case["remove-workflows"]:
        git(repo, "rm", "-q", path)
    workflow = repo / OUR_WORKFLOW
    workflow.parent.mkdir(parents=True, exist_ok=True)
    workflow.write_text(WORKFLOW.format(with_block=""))
    write(repo, monkeypatch, capsys)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "switch to uri-obfuscate")
    git(repo, "push", "-q", "origin", "main")

    git(repo, "checkout", "-qb", "feature")
    edit = case["edit"]
    target = repo / edit["file"]
    text = target.read_text(encoding="utf-8")
    assert edit["find"] in text
    target.write_text(text.replace(edit["find"], edit["replace"], 1), encoding="utf-8")
    git(repo, "commit", "-qam", "edit a label")
    git(repo, "push", "-q", "origin", "feature")

    result = run_act(repo, "pull_request", pr_payload(repo, "feature"), workflows=OUR_WORKFLOW)
    assert result.returncode == 0, result.stdout[-3000:]
    assert remote_log(repo, "feature")[0] == BOT_MESSAGE
    assert remote_changed_files(repo, "feature") == [case["expected-changed"]]

    # Merge the PR locally (the bot commit comes from the local bare repo) and check main.
    git(repo, "checkout", "-q", "main")
    git(repo, "fetch", "-q", "origin", "feature")
    git(repo, "merge", "-q", "--ff-only", "FETCH_HEAD")
    git(repo, "push", "-q", "origin", "main")
    result = run_act(repo, "push", workflows=OUR_WORKFLOW)
    assert result.returncode == 0, result.stdout[-3000:]
    assert "mode=check" in result.stdout
    assert remote_log(repo, "main")[0] == BOT_MESSAGE
