"""Render a canonical Capr knowledge document to Markdown on stdout."""

import argparse
import sys

from study_agent_mcp.tools.phenotype_make_computable import _load_capr_knowledge


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", choices=("reference", "skill"))
    args = parser.parse_args()
    data = _load_capr_knowledge()
    document = next(doc for doc in data["documents"] if doc["id"] == args.document)
    sys.stdout.write("".join(section["content"] for section in document["sections"]))


if __name__ == "__main__":
    main()
