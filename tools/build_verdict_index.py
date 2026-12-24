"""Build the public index of AGAGI verdicts from a lab checkout. Read-only on the lab.

    python build_verdict_index.py <lab_root> <public_ref_sha> <out.md>

Every record under docs/EDR, docs/SDR, docs/ADR and docs/REF gets one line, failures and retractions included.
A record that exists at <public_ref_sha> in the lab's history links to its public permalink; a later one has no link.
A record whose title or verdict contains a private word (PRIVATE below) stays listed, with its wording withheld.
"""
import collections
import glob
import os
import re
import subprocess
import sys

PRIVATE = re.compile(r"robla|nexus|batcave|elysium|quant-lab|\bforge\b|\brobin\b|[A-Za-z]:[/\\]|flywire", re.I)
DIRS = ["docs/EDR", "docs/SDR", "docs/ADR", "docs/REF"]
BASE = "https://github.com/RoJLD/AGAGI/blob/"


def front(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    out = {}
    if m:
        for line in m.group(1).split("\n"):
            k, _, v = line.partition(":")
            if re.match(r"^[a-z_]+$", k.strip()):
                out[k.strip()] = v.strip().strip('"')
    return out


def cell(s):
    return s.replace("|", "\\|").replace("\n", " ")


def main(lab, sha, dest):
    public = set(subprocess.check_output(["git", "ls-tree", "-r", "--name-only", sha, "--"] + DIRS,
                                         cwd=lab, text=True, encoding="utf-8").split("\n"))
    rows, flagged = [], []
    for d in DIRS:
        for record in sorted(glob.glob(os.path.join(lab, d, "*.md"))):
            rel = os.path.relpath(record, lab).replace("\\", "/")
            if os.path.basename(rel).lower() in ("readme.md", "index.md"):
                continue
            with open(record, encoding="utf-8", errors="replace") as fh:
                fm = front(fh.read())
            rid = fm.get("id") or os.path.basename(rel)[:-3].split("_")[0]
            title = fm.get("title") or os.path.basename(rel)[:-3].replace("_", " ")
            row = dict(id=rid, type=fm.get("type") or d.split("/")[1], status=fm.get("status") or "no header",
                       verdict=fm.get("verdict") or "", gate=fm.get("gate") or "", title=title,
                       link=(BASE + sha + "/" + rel) if rel in public else "")
            if PRIVATE.search(row["title"] + " " + row["verdict"]):
                # Still listed, so the index stays complete; only its wording is held back.
                flagged.append(rid)
                row["title"], row["verdict"] = "(title withheld: names internal infrastructure or restricted data)", ""
            rows.append(row)
    if flagged:
        print("withheld wording for %d record(s): %s" % (len(flagged), ", ".join(flagged)))
    by = collections.Counter(r["status"] for r in rows)
    with open(dest, "w", encoding="utf-8", newline="\n") as f:
        f.write("# AGAGI: index of every decision record\n\n")
        f.write("All %d records, whatever their outcome. Counts by status: %s.\n\n" % (
            len(rows), ", ".join("%s %d" % kv for kv in by.most_common())))
        f.write("Records with a link are readable at the last fully public state of the repository (%s). "
                "Later records are listed with their verdict only.\n\n" % sha[:8])
        f.write("| Record | Type | Status | Gate | Verdict | Title |\n| --- | --- | --- | --- | --- | --- |\n")
        for r in rows:
            name = "[%s](%s)" % (r["id"], r["link"]) if r["link"] else r["id"]
            f.write("| %s | %s | %s | %s | %s | %s |\n" % (name, r["type"], r["status"], r["gate"],
                                                         cell(r["verdict"]), cell(r["title"])))
    print(len(rows), dict(by), "without link:", sum(1 for r in rows if not r["link"]))


if __name__ == "__main__":
    main(*sys.argv[1:4])
