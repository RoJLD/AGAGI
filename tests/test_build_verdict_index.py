"""The public verdict index lists every record, links only what is public, and withholds private wording."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import build_verdict_index as bvi  # noqa: E402


def _git(repo, *args):
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
    return subprocess.check_output(["git", "-c", "user.name=t", "-c", "user.email=t@example.com",
                                    "-c", "commit.gpgsign=false"] + list(args),
                                   cwd=repo, text=True, env=env).strip()


def _record(repo, rel, body):
    full = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)


def test_index_lists_all_links_public_only_and_withholds_private_wording(tmp_path):
    repo = str(tmp_path)
    _git(repo, "init", "-q")
    _record(repo, "docs/EDR/A-001_Public.md",
            '---\nid: EDR-A-001\ntype: EDR\ntitle: "A null | result"\nstatus: refuted\nverdict: NULL\n---\nbody\n')
    _record(repo, "docs/EDR/007_Old.md", "no front matter here\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "public state")
    sha = _git(repo, "rev-parse", "HEAD")
    _record(repo, "docs/EDR/B-002_Later.md",
            '---\nid: EDR-B-002\ntype: EDR\ntitle: "Run on batcave"\nstatus: active\nverdict: OK\n---\nbody\n')
    out = os.path.join(repo, "VERDICTS.md")

    bvi.main(repo, sha, out)
    text = open(out, encoding="utf-8").read()

    assert "All 3 records" in text
    assert "[EDR-A-001](%s%s/docs/EDR/A-001_Public.md)" % (bvi.BASE, sha) in text
    assert "A null \\| result" in text and "| refuted |" in text
    old = [line for line in text.split("\n") if "007_Old.md" in line][0]
    assert old.startswith("| [007](") and "| EDR | no header |" in old
    later = [line for line in text.split("\n") if "EDR-B-002" in line][0]
    assert "](" not in later, "a record absent from the public commit must not be linked"
    assert "batcave" not in text.lower() and "title withheld" in later


def test_unpublished_record_leaks_no_private_word_through_id_status_or_gate(tmp_path):
    repo = str(tmp_path)
    _git(repo, "init", "-q")
    _record(repo, "docs/EDR/NEXUS-001_Public.md",
            "---\nid: EDR-NEXUS-001\ntype: EDR\ntitle: Public already\nstatus: active\n---\nbody\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "public state")
    sha = _git(repo, "rev-parse", "HEAD")
    _record(repo, "docs/EDR/C-003_Later.md",
            "---\nid: EDR-BATCAVE-003\ntype: EDR\ntitle: Fine\nstatus: run-on-nexus\ngate: forge\n---\nbody\n")
    out = os.path.join(repo, "VERDICTS.md")

    bvi.main(repo, sha, out)
    text = open(out, encoding="utf-8").read()

    assert "[EDR-NEXUS-001](" in text, "the id of an already public record keeps its public name"
    later = [line for line in text.split("\n") if "Fine" in line][0]
    assert "id withheld" in later and later.count("withheld") == 3
    without_public = "\n".join(line for line in text.split("\n") if "NEXUS-001_Public.md" not in line)
    assert not bvi.PRIVATE.search(without_public)


def test_public_record_whose_id_gained_a_private_word_has_its_id_withheld(tmp_path):
    repo = str(tmp_path)
    _git(repo, "init", "-q")
    _record(repo, "docs/EDR/D-004_Plain.md", "---\nid: EDR-D-004\ntype: EDR\ntitle: Plain\nstatus: active\n---\nbody\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "public state")
    sha = _git(repo, "rev-parse", "HEAD")
    # Same public file, but the lab has since renamed its id after a machine.
    _record(repo, "docs/EDR/D-004_Plain.md",
            "---\nid: EDR-BATCAVE-004\ntype: EDR\ntitle: Plain\nstatus: active\n---\nbody\n")
    out = os.path.join(repo, "VERDICTS.md")

    bvi.main(repo, sha, out)
    text = open(out, encoding="utf-8").read()

    assert "batcave" not in text.lower() and "id withheld" in text


def test_a_private_word_is_not_public_because_a_longer_public_word_contains_it():
    public = "https://example.invalid/x"
    assert not bvi.id_is_public("EDR-FORGE-004", "docs/EDR/D-004_Forgetting.md", public)
    assert bvi.id_is_public("EDR-FORGE-004", "docs/EDR/D-004_Forge_Run.md", public)
    assert not bvi.id_is_public("EDR-FORGE-004", "docs/EDR/D-004_Forge_Run.md", "")
    assert bvi.id_is_public("EDR-D-004", "docs/EDR/D-004_Plain.md", "")


def test_an_underscore_or_a_digit_does_not_hide_a_private_word():
    assert not bvi.id_is_public("EDR_FORGE_004", "docs/EDR/D-004_Plain.md", "")
    for hidden in ("run_forge_2", "forge2", "by_robin", "x_Forge"):
        assert bvi.PRIVATE.search(hidden), hidden
    for clean in ("forgetting", "Robinson", "reforged"):
        assert not bvi.PRIVATE.search(clean), clean
