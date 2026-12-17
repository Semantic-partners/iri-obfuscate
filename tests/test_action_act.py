"""End-to-end runs of the GitHub Action with act (marker: act). Slow; needs Docker."""

import shutil

import pytest

from acthelpers import (
    REPO_ROOT, act_available, git, init_repo, pr_payload, remote_changed_files, remote_log, run_act,
)

pytestmark = [
    pytest.mark.act,
    pytest.mark.skipif(not act_available(), reason="act and a running Docker are needed"),
]

SHOP = "ontologies/approved/shop/shop.ttl"
SHOP_OUT = "ontologies/published/shop/shop_obfuscated.ttl"
BOT_MESSAGE = "github-actions[bot]|chore(obfuscation): regenerate obfuscated ontologies [skip ci]"


def make_repo(tmp_path, with_inputs=None):
    repo = tmp_path / "repo"
    shutil.copytree(REPO_ROOT / "examples", repo)
    return init_repo(repo, with_inputs)


def edit_on_branch(repo, branch):
    git(repo, "checkout", "-qb", branch)
    src = repo / SHOP
    src.write_text(src.read_text().replace('"Product"@en', '"Article"@en'))
    git(repo, "commit", "-qam", "rename a label")
    git(repo, "push", "-q", "origin", branch)


def test_act_check_on_push_main(tmp_path):
    repo = make_repo(tmp_path)
    result = run_act(repo, "push")
    assert result.returncode == 0, result.stdout[-3000:]
    assert "mode=check" in result.stdout
    assert remote_log(repo, "main") == ["Test|initial state"]


def test_act_check_fails_when_stale(tmp_path):
    repo = make_repo(tmp_path)
    src = repo / SHOP
    src.write_text(src.read_text().replace('"Product"@en', '"Article"@en'))
    git(repo, "commit", "-qam", "edit without regenerating")
    git(repo, "push", "-q", "origin", "main")
    result = run_act(repo, "push")
    assert result.returncode != 0
    assert "shop_obfuscated.ttl" in result.stdout


def test_act_pr_writes_and_commits(tmp_path):
    repo = make_repo(tmp_path)
    edit_on_branch(repo, "feature")
    result = run_act(repo, "pull_request", pr_payload(repo, "feature"))
    assert result.returncode == 0, result.stdout[-3000:]
    assert remote_log(repo, "feature")[0] == BOT_MESSAGE
    assert remote_changed_files(repo, "feature") == [SHOP_OUT]
    assert "skipping commit status" in result.stdout


def test_act_pr_from_fork_checks_only(tmp_path):
    repo = make_repo(tmp_path)
    edit_on_branch(repo, "feature")
    result = run_act(repo, "pull_request", pr_payload(repo, "feature", fork=True))
    assert "mode=check" in result.stdout
    assert result.returncode != 0  # outputs are stale and a fork can't be written to
    assert remote_log(repo, "feature")[0] == "Test|rename a label"


def test_act_commit_false(tmp_path):
    repo = make_repo(tmp_path, {"commit": "false"})
    edit_on_branch(repo, "feature")
    result = run_act(repo, "pull_request", pr_payload(repo, "feature"))
    assert result.returncode == 0, result.stdout[-3000:]
    assert "Updated:" in result.stdout
    assert remote_log(repo, "feature")[0] == "Test|rename a label"
    assert SHOP_OUT in git(repo, "status", "--porcelain")


def test_act_pull_request_target_checks_only(tmp_path):
    repo = make_repo(tmp_path)
    wf = repo / ".github/workflows/obfuscate.yml"
    wf.write_text(wf.read_text().replace("  pull_request:\n", "  pull_request_target:\n"))
    git(repo, "commit", "-qam", "use pull_request_target")
    git(repo, "push", "-q", "origin", "main")
    edit_on_branch(repo, "feature")
    result = run_act(repo, "pull_request_target", pr_payload(repo, "feature"))
    assert "mode=check" in result.stdout
    assert remote_log(repo, "feature")[0] == "Test|rename a label"
