"""NFR-04: يفشل إذا وُجد متطلب (FR/NFR) بلا اختبار آلي، أو اختبار مذكور غير موجود، أو متطلب مرحلته الحالية لم يُغطَّ.

    python tools/check_traceability.py            # يقرأ docs/traceability.csv و docs/specification.md
المتطلبات المستخرجة من جدولي المتطلبات في docs/specification.md. المتطلبات المؤجلة لمراحل لاحقة تُعدّ
(مؤجلة) ولا تُفشل الفحص إلا إذا كانت مرحلتها <= المرحلة الحالية.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CURRENT_STAGE = 0
# NFR التي يغطيها اختبار آلي أو فحص آلي في المرحلة 0. غير المذكورة هنا تحتاج تغطية مكتوبة (مراجعة) في docs/.
MANUAL_REVIEW_DOCS = {"NFR-06": "docs/privacy_policy.md", "NFR-12": "docs/risk_register.csv"}
# المرحلة التي يجب أن يغطَّى فيها كل NFR (المواصفات تحدد المرحلة في قائمة مرحلة 0 للبعض فقط؛ الباقي بحسب
# طريقة التحقق المذكورة له). هذا جدول تتبع لا معيار نجاح، وتغييره يُسجَّل في سجل التقدم.
NFR_STAGE = {"NFR-01": 0, "NFR-02": 0, "NFR-03": 1, "NFR-04": 0, "NFR-05": 2, "NFR-06": 0, "NFR-07": 1,
             "NFR-08": 0, "NFR-09": 0, "NFR-10": 2, "NFR-11": 1, "NFR-12": 0}
# يُثبت بتقرير البوابة نفسه (reports/stage0_report.md) لا باختبار آلي؛ يُطبع كمعلّق ولا يُفشل الفحص.
PENDING_AT_GATE = {"NFR-08"}


def spec_requirements(agents: str) -> dict[str, int | None]:
    reqs: dict[str, int | None] = {}
    for line in agents.splitlines():
        m = re.match(r"\|\s*(FR-\d+)\s*\|.*\|\s*(\d+|من \d+)\s*\|\s*$", line)
        if m:
            stage = m.group(2).replace("من", "").strip()
            reqs[m.group(1)] = int(stage)
            continue
        m = re.match(r"\|\s*(NFR-\d+)", line)
        if m:
            reqs[m.group(1)] = NFR_STAGE[m.group(1)]
    return reqs


def check(root: Path = ROOT, stage: int = CURRENT_STAGE) -> list[str]:
    errors: list[str] = []
    reqs = spec_requirements((root / "docs/specification.md").read_text(encoding="utf-8"))
    rows = list(csv.DictReader((root / "docs/traceability.csv").open(encoding="utf-8")))
    covered: dict[str, list[str]] = {}
    for r in rows:
        t = r["test"]
        if not (root / t).exists():
            errors.append(f"{r['requirement']}: test file missing: {t}")
            continue
        covered.setdefault(r["requirement"], []).append(t)
        if r["requirement"] not in reqs:
            errors.append(f"{r['requirement']}: not a requirement in docs/specification.md")
        if not r["risk"].strip():
            errors.append(f"{r['requirement']}: row without a risk (NFR-04 needs requirement -> test -> risk)")
    for rid, rs in sorted(reqs.items()):
        due = rs <= stage
        if rid in covered or not due or rid in PENDING_AT_GATE:
            continue
        doc = MANUAL_REVIEW_DOCS.get(rid)
        if doc and (root / doc).exists():
            continue
        errors.append(f"{rid}: no automated test (stage {rs})")
    return errors


def main() -> int:
    errs = check()
    for e in errs:
        print("FAIL:", e)
    print(f"{len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
