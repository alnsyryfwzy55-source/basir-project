"""تشغيل تقييم التدلي محلياً (بلا Colab): تنزيل Periorbital من Zenodo بتحقق البصمة ثم التقييم. المعالج يكفي.

    python -m training.ptosis_eval_local --accept-terms --model model_best_1.onnx --out ptosis_eval_out [--quick] [--data-dir DIR]

`--data-dir` يتجاوز التنزيل (مجلد فيه combined_output_images وcombined_output_masks). لا يفتح الاختبار المقفل أبداً (قاعدة 8).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import time
import zipfile
from pathlib import Path

RECORD = "13916845"
EXPECTED_SHA256 = "7c1cd92e4bc58e5b288c6eeb1769a98fa119338bfb25a2d3bb7ccebed8d99011"
EXPECTED_SPLIT_PREFIX = "09739aed"
GROUPS_CSV = Path(__file__).resolve().parent / "data" / "periorbital_groups.csv"


def download(work: Path) -> Path:
    import requests
    from training import periorbital_data as pdata
    from training.data_tools import sha256_file
    work.mkdir(parents=True, exist_ok=True)
    rec = requests.get(f"https://zenodo.org/api/records/{RECORD}", timeout=60).json()
    files = rec["files"] if isinstance(rec["files"], list) else list(rec["files"].values())
    zf = max([f for f in files if (f.get("key") or f.get("filename") or "").lower().endswith(".zip")], key=lambda f: f["size"])
    name = zf.get("key") or zf.get("filename")
    url = (zf.get("links") or {}).get("self") or f"https://zenodo.org/records/{RECORD}/files/{name}?download=1"
    arch = work / name
    if not arch.exists() or arch.stat().st_size != zf["size"]:
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(arch, "wb") as out:
                for chunk in r.iter_content(1 << 20):
                    out.write(chunk)
    sha = sha256_file(arch)
    if sha != EXPECTED_SHA256:
        raise SystemExit(f"archive sha256 {sha[:12]} differs from the audited one ({EXPECTED_SHA256[:12]}): stop and report")
    x = work / "x"
    if not x.exists():
        zipfile.ZipFile(arch).extractall(x)
    return pdata.find_data_dir(x), sha


def evaluate_dir(data_dir: Path, model: Path, out: Path, quick: bool = False, expected_pairs: int | None = 2842, groups: dict | None = None, archive_sha: str | None = None) -> dict:
    from core.perception.onnx_segmenter import load_segmenter
    from training import periorbital_data as pdata, ptosis_eval as pe
    from training.data_tools import sha256_file
    groups = groups or pdata.read_groups(GROUPS_CSV)
    man = pdata.build_manifest(data_dir, groups, expected_pairs=expected_pairs)
    splits = pdata.make_splits(man, seed=1234)
    print("kept:", len(man["kept"]), "| splits sha:", splits["sha256"][:12], f"(expected prefix {EXPECTED_SPLIT_PREFIX})")
    if quick:
        man = {**man, "kept": man["kept"][:200]}
    seg = load_segmenter(str(model))
    t0 = time.time()
    manual_rows, eval_rows = pe.run_dataset(man, splits, seg.labels, "val", progress=lambda k, n: print(f"  {k}/{n} | {time.time() - t0:.0f}s", flush=True))
    res = pe.summarize(manual_rows, eval_rows)
    res["meta"] = {"model": Path(model).name, "model_sha256": sha256_file(model), "archive_sha256": archive_sha, "splits_sha256": splits["sha256"], "splits_prefix_matches_expected": splits["sha256"].startswith(EXPECTED_SPLIT_PREFIX),
                   "eval_split": "val", "quick": quick, "note": "manual annotation reference, not clinical; validation split was used for model selection (optimistic); scale from population iris diameter 11.8 mm (+-4%)"}
    out.mkdir(parents=True, exist_ok=True)
    (out / "ptosis_eval_results.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    cols = ["stem", "side", "source", "group", "cover", "mrd_manual", "pkg", "mrd_known", "mrd_e2e", "cover_pred", "cover_pred_e2e", "reason_manual", "reasons"]
    with open(out / "ptosis_eval_eyes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in eval_rows:
            w.writerow({k: r.get(k) for k in cols})
    return res


def diagnose_main():
    """python -m training.ptosis_eval_local --diagnose ...: تشخيص الرفض بالأقنعة اليدوية فقط (بلا نموذج)."""
    from training import periorbital_data as pdata, ptosis_refusal_diagnostic as dg
    ap = argparse.ArgumentParser()
    ap.add_argument("--accept-terms", action="store_true")
    ap.add_argument("--out", type=Path, default=Path("refusal_diag_out"))
    ap.add_argument("--work", type=Path, default=Path("ptosis_eval_work"))
    ap.add_argument("--data-dir", type=Path)
    a = ap.parse_args()
    if not a.accept_terms:
        raise SystemExit("pass --accept-terms after reading the dataset terms")
    dd = a.data_dir or download(a.work)[0]
    man = pdata.build_manifest(dd, pdata.read_groups(GROUPS_CSV), expected_pairs=None if a.data_dir else 2842)
    rows = dg.run(man)
    a.out.mkdir(parents=True, exist_ok=True)
    res = dg.summarize(rows)
    (a.out / "refusal_diagnostic.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    dg.write_csv(rows, a.out / "refusal_diagnostic_eyes.csv")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    import sys
    if "--diagnose" in sys.argv:
        sys.argv.remove("--diagnose")
        diagnose_main()
        raise SystemExit(0)
    ap = argparse.ArgumentParser()
    ap.add_argument("--accept-terms", action="store_true", help="confirms the source terms (CFD, CelebAMask-HQ, Periorbital) were read and research use is permitted")
    ap.add_argument("--model", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("ptosis_eval_out"))
    ap.add_argument("--work", type=Path, default=Path("ptosis_eval_work"))
    ap.add_argument("--data-dir", type=Path)
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    if not a.accept_terms:
        raise SystemExit("pass --accept-terms after reading the dataset terms")
    sha = None
    if a.data_dir:
        dd = a.data_dir
    else:
        dd, sha = download(a.work)
    r = evaluate_dir(dd, a.model, a.out, a.quick, 2842 if not a.data_dir else None, archive_sha=sha)
    m, e = r["manual_all"], r["eval"]
    print(json.dumps({"manual_mrd1": m["mrd1_mm"], "by_source": m["by_source"], "definition_agreement": m["definition_agreement_ours_minus_package"],
                      "pred_known_minus_manual": e["pred_known_scale_minus_manual"], "pred_e2e_minus_manual": e["pred_e2e_minus_manual"], "refusal": e["refusal"],
                      "by_cover": e["by_cover"], "threshold_2mm": e.get("threshold_2mm_agreement")}, indent=1, ensure_ascii=False))
