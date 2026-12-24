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

# `forge` and `robin` are whole words only (not "forgetting"); an underscore or a digit does not hide them.
PRIVATE = re.compile(r"robla|nexus|batcave|elysium|quant-lab|(?<![A-Za-z])forge(?![A-Za-z])"
                     r"|(?<![A-Za-z])robin(?![A-Za-z])|[A-Za-z]:[/\\]|flywire", re.I)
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


def id_is_public(rid, rel, linked):
    """True if every private word of the id is, as a whole word, in the name of a file that is public."""
    if not PRIVATE.search(rid):
        return True
    public_words = {m.group(0).lower() for m in PRIVATE.finditer(os.path.basename(rel).replace("_", " "))}
    return bool(linked) and all(m.group(0).lower() in public_words for m in PRIVATE.finditer(rid))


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
            # A record stays listed, so the index stays complete; only what names something private is held back.
            held = False
            if PRIVATE.search(row["title"] + " " + row["verdict"]):
                held = True
                row["title"], row["verdict"] = "(title withheld: names internal infrastructure or restricted data)", ""
            for field in ("type", "status", "gate"):
                if PRIVATE.search(row[field]):
                    held = True
                    row[field] = "withheld"
            # A private word in an id is let through only where the public file name already carries it.
            row["rel"] = rel
            if not id_is_public(row["id"], rel, row["link"]):
                held = True
                row["id"] = "(record %d, id withheld)" % (len(rows) + 1)
            if held:
                flagged.append(row["id"])
            rows.append(row)
    if flagged:
        print("withheld wording for %d record(s): %s" % (len(flagged), ", ".join(flagged)))
    by = collections.Counter(r["status"] for r in rows)
    head = ["# AGAGI: index of every decision record", "",
            "All %d records, whatever their outcome. Counts by status: %s." % (
                len(rows), ", ".join("%s %d" % kv for kv in by.most_common())), "",
            "Records with a link are readable at the last fully public state of the repository (%s). "
            "Later records are listed with their verdict only." % sha[:8], "",
            "| Record | Type | Status | Gate | Verdict | Title |", "| --- | --- | --- | --- | --- | --- |"]
    lines, leaks = [], [h for h in head if PRIVATE.search(h)]
    for r in rows:
        rest = "| %s | %s | %s | %s | %s |" % (r["type"], r["status"], r["gate"], cell(r["verdict"]), cell(r["title"]))
        name = "[%s](%s)" % (r["id"], r["link"]) if r["link"] else r["id"]
        # Fail closed: outside an id the public file name carries, and its permalink, no private word may remain.
        if PRIVATE.search(rest) or not id_is_public(r["id"], r["rel"], r["link"]):
            leaks.append(r["id"])
        lines.append("| %s %s" % (name, rest))
    if leaks:
        sys.exit("private word left in %d line(s), nothing written: %s" % (len(leaks), ", ".join(leaks)))
    with open(dest, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(head + lines) + "\n")
    print(len(rows), dict(by), "without link:", sum(1 for r in rows if not r["link"]))


if __name__ == "__main__":
    main(*sys.argv[1:4])
