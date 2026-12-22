"""R03-49 wp: write ENTRY_POINTS_R03_49.json from the entry-point guard (tests/test_v10_r0349_wp_entry_points.py holds the scanner and the
reviewed classification; this wrapper only runs it and writes the document). Repository tool, not packaged.

    python3 -B tools/r0349_wp_entry_points.py --out <ENTRY_POINTS_R03_49.json> [--site <site-packages of an installed build>]"""
import argparse
import json
import pathlib
import sys


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--site"); a = ap.parse_args()
    if a.site:
        sys.path.insert(0, str(pathlib.Path(a.site).resolve()))
    else:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
    sys.path.insert(1, str(pathlib.Path(__file__).resolve().parents[1] / "tests"))
    import test_v10_r0349_wp_entry_points as T
    doc = T.entry_points_document(T.scan())
    pathlib.Path(a.out).write_text(json.dumps(doc, indent=1, ensure_ascii=False))
    print(json.dumps({"out": a.out, "root": doc["scan"]["root"], "modules": doc["scan"]["modules"], "decode_sites": len(doc["decode_sites"]), "unclassified": doc["unclassified"],
                      "caller_violations": doc["caller_violations"]}))
    return 0 if not doc["unclassified"] and not doc["caller_violations"] else 1


if __name__ == "__main__":
    sys.exit(main())
