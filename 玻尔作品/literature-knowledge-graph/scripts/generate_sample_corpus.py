#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""generate_sample_corpus.py — deterministic two-paper synthetic corpus for the
literature-knowledge-graph skill self-test.

The corpus is labeled a synthetic EXAMPLE (not a formal case): two small papers
that share a generic method term (DFT) and one material (MAPbI3), but use
different functionals and different additional materials, so the skill can
exercise cross-paper merge vs no-merge decisions with real evidence.
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "examples", "corpus"))


def sha(text):
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


PRIMARY = {
    "source_id": "primary",
    "doi": "10.1000/primary.1",
    "title": "Band-Gap Engineering of Methylammonium Lead Iodide via Density Functional Theory",
    "authors": ["A. First", "B. Second"],
    "license": "CC-BY-4.0",
    "paragraphs": [
        {"paragraph_id": "P1", "section": "abstract",
         "text": ("We study the electronic band gap of methylammonium lead iodide (MAPbI3) "
                  "using density functional theory (DFT). The Perdew-Burke-Ernzerhof (PBE) "
                  "functional yields a band gap of 1.55 eV, below the experimental value.")},
        {"paragraph_id": "P2", "section": "introduction",
         "text": ("MAPbI3 is a widely used perovskite absorber. Its band gap is a key metric "
                  "for solar cells, and first-principles methods are often used to predict it.")},
        {"paragraph_id": "P3", "section": "methods",
         "text": ("We performed DFT calculations with the PBE functional and a plane-wave cutoff "
                  "of 520 eV. The structure was relaxed before the band-gap calculation.")},
        {"paragraph_id": "P4", "section": "results",
         "text": ("The PBE band gap of MAPbI3 is 1.55 eV. This value is 0.2 eV lower than the "
                  "experimental band gap of 1.75 eV.")},
        {"paragraph_id": "P5", "section": "conclusion",
         "text": ("DFT-PBE underestimates the MAPbI3 band gap. A hybrid functional is needed "
                  "for quantitative agreement with experiment.")},
    ],
}

SECONDARY = {
    "source_id": "secondary",
    "doi": "10.2000/secondary.2",
    "title": "Hybrid-Functional Band Gaps of CsPbI3 and MAPbI3 Perovskites",
    "authors": ["C. Third", "D. Fourth"],
    "license": "CC-BY-4.0",
    "paragraphs": [
        {"paragraph_id": "S1", "section": "abstract",
         "text": ("We compute band gaps of cesium lead iodide (CsPbI3) and MAPbI3 with the "
                  "Heyd-Scuseria-Ernzerhof (HSE06) hybrid functional. HSE06 gives 1.70 eV for "
                  "CsPbI3 and 1.60 eV for MAPbI3.")},
        {"paragraph_id": "S2", "section": "introduction",
         "text": ("Perovskite solar cells (PSC) need accurate band gaps. DFT with the PBE "
                  "functional is cheap but underestimates gaps, as reported for MAPbI3.")},
        {"paragraph_id": "S3", "section": "methods",
         "text": ("We used DFT with the HSE06 functional. The CsPbI3 and MAPbI3 cells were "
                  "modeled with the same protocol.")},
        {"paragraph_id": "S4", "section": "results",
         "text": ("HSE06 yields 1.70 eV for CsPbI3 and 1.60 eV for MAPbI3. Compared with the "
                  "PBE value of 1.55 eV for MAPbI3, HSE06 is closer to experiment.")},
        {"paragraph_id": "S5", "section": "conclusion",
         "text": ("HSE06 outperforms PBE for perovskite band gaps. The two materials CsPbI3 "
                  "and MAPbI3 have distinct band gaps and must not be merged.")},
    ],
}


def write(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    print("wrote", os.path.relpath(path, os.path.dirname(OUT)))


def main():
    os.makedirs(OUT, exist_ok=True)
    primary = dict(PRIMARY)
    primary["source_hash"] = sha(json.dumps(PRIMARY["paragraphs"], ensure_ascii=False, sort_keys=True))
    secondary = dict(SECONDARY)
    secondary["source_hash"] = sha(json.dumps(SECONDARY["paragraphs"], ensure_ascii=False, sort_keys=True))

    # corpus manifest: metadata per source; root fields belong to the PRIMARY paper only
    manifest = {
        "sources": [
            {"source_id": "primary", "doi": primary["doi"], "title": primary["title"],
             "authors": primary["authors"], "license": primary["license"],
             "source_hash": primary["source_hash"]},
            {"source_id": "secondary", "doi": secondary["doi"], "title": secondary["title"],
             "authors": secondary["authors"], "license": secondary["license"],
             "source_hash": secondary["source_hash"]},
        ]
    }
    write(os.path.join(OUT, "corpus-manifest.json"), manifest)

    # material.json: aggregate paragraph index across both papers
    material = {
        "sources": ["primary", "secondary"],
        "paragraphs": [],
    }
    for src in (primary, secondary):
        for p in src["paragraphs"]:
            material["paragraphs"].append({
                "source_id": src["source_id"], "paragraph_id": p["paragraph_id"],
                "section": p["section"], "text": p["text"],
            })
    write(os.path.join(OUT, "material.json"), material)

    write(os.path.join(OUT, "primary-material.json"), primary)
    write(os.path.join(OUT, "secondary-material.json"), secondary)
    print("corpus ready:", OUT)


if __name__ == "__main__":
    main()
