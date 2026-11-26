"""تقرير التدلي (FR-18): ملف JSON بعقد المواصفات + صفحة HTML ذاتية الاحتواء (الصورة مضمَّنة) بقيم وعدم يقين وسبب القرار والإصدارات.

لا يضيف أي رقم من عنده: يعرض ما في نتيجة `decide_ptosis` فقط. التحذير ثابت في أعلى الصفحة ولا يُحذف (الادعاء المسموح: نموذج أولي بحثي).
"""
from __future__ import annotations

import base64
import html
import json
import subprocess
from pathlib import Path

DISCLAIMER = "نموذج أولي بحثي لفحص مبدئي، غير مُعايَر سريرياً وليس تشخيصاً ولا يحل محل الطبيب. العتبات مسودة غير مجمّدة."
DECISION_AR = {"normal": "سليم (ضمن الحدود المسودة)", "refer": "إحالة لفحص طبيب", "inconclusive": "غير حاسم"}


def git_sha() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True,
                              cwd=Path(__file__).resolve().parent).stdout.strip()
    except Exception:
        return "unknown"


def result_json(decision: dict, model_sha256: str | None, protocol: str = "protocol_v1", n_frames: int = 1, code_sha: str | None = None) -> dict:
    """عقد `result_ptosis.json`. القيمة = أصغر MRD1 بين العينين المقيستين؛ الفاصل تقريبي (عدم يقين محافظ، صورة واحدة)."""
    mrd, u = decision.get("mrd1_mm", {}), decision.get("mrd1_u_mm", {})
    value = ci = None
    if mrd:
        k = min(mrd, key=mrd.get)
        value = mrd[k]
        ci = [round(mrd[k] - 1.96 * u[k], 3), round(mrd[k] + 1.96 * u[k], 3)]
    return {"module": "ptosis", "value": value, "unit": "mm", "direction": None, "ci95": ci, "n_frames_used": n_frames,
            "decision": decision["decision"], "reasons": decision["reasons"],
            "mrd1_mm": mrd, "mrd1_u_mm": u, "asymmetry_mm": decision.get("asymmetry_mm"), "asymmetry_u_mm": decision.get("asymmetry_u_mm"),
            "proxy_eyes": decision.get("proxy_eyes", []), "eyes_used": decision.get("eyes_used", []),
            "versions": {"code": code_sha or git_sha(), "model": model_sha256 or "unknown", "decision": decision["versions"]["decision"],
                         "decision_status": decision["versions"]["status"], "protocol": protocol}}


def render_html(res: dict, overlay_jpg: Path | None = None) -> str:
    e = html.escape
    rows = "".join(f"<tr><td>{e(k)}</td><td>{v:.2f}</td><td>±{res['mrd1_u_mm'][k]:.2f}</td>"
                   f"<td>{'تقدير من مركز الحوف (اللمعة غائبة)' if k in res['proxy_eyes'] else 'من اللمعة'}</td></tr>" for k, v in res["mrd1_mm"].items())
    asym = "" if res["asymmetry_mm"] is None else f"<p>الفرق بين العينين: {res['asymmetry_mm']:.2f} ملم (±{res['asymmetry_u_mm']:.2f}).</p>"
    img = ""
    if overlay_jpg and Path(overlay_jpg).exists():
        img = '<img alt="الإطار مع القياس" style="max-width:100%" src="data:image/jpeg;base64,' + base64.b64encode(Path(overlay_jpg).read_bytes()).decode() + '">'
    v = res["versions"]
    reasons = "".join(f"<li>{e(r)}</li>" for r in res["reasons"])
    return f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>تقرير التدلي</title><style>body{{font-family:system-ui,sans-serif;max-width:820px;margin:16px auto;padding:0 16px;line-height:1.7}}
.warn{{background:#fff3cd;border:1px solid #e0b100;padding:10px;border-radius:6px}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ccc;padding:6px}}
.dec{{font-size:1.4em;font-weight:bold}}</style></head><body>
<h1>تقرير تدلي الجفن (MRD1)</h1><p class="warn">{e(DISCLAIMER)}</p>
<p class="dec">القرار: {e(DECISION_AR.get(res['decision'], res['decision']))}</p>
<h2>أسباب القرار</h2><ul>{reasons}</ul>
<h2>القياسات (ملم، صورة واحدة)</h2><table><tr><th>العين</th><th>MRD1</th><th>عدم اليقين</th><th>الطريقة</th></tr>{rows}</table>{asym}
<p>أصغر MRD1: {res['value'] if res['value'] is None else round(res['value'], 2)} ملم، فاصل تقريبي {res['ci95']}، عدد الإطارات: {res['n_frames_used']}.</p>
{img}
<h2>الإصدارات</h2><ul><li>الكود: {e(v['code'])}</li><li>النموذج (SHA-256): {e(v['model'])}</li><li>القواعد: {e(v['decision'])} ({e(v['decision_status'])})</li><li>البروتوكول: {e(v['protocol'])}</li></ul>
</body></html>"""


def write_report(decision: dict, out_dir: Path, overlay_jpg: Path | None = None, model_sha256: str | None = None, code_sha: str | None = None) -> dict:
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    res = result_json(decision, model_sha256, code_sha=code_sha)
    (out_dir / "result_ptosis.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    (out_dir / "report_ptosis.html").write_text(render_html(res, overlay_jpg), encoding="utf-8")
    return res
