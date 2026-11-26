"""ملخص بلغة بسيطة للمستخدم من نتائج الوحدات (واجهة المنصة، FR-18): مستوى وعنوان ورسالة لكل فحص، دون أي رقم من عندنا.

المستويات: ok (لا مؤشر) / refer (يُنصح بالمراجعة) / unsure (غير حاسم). القرار الأصلي يبقى في ملف النتيجة؛ هذه طبقة عرض فقط، والتفاصيل التقنية تُرجَع منفصلة.
في الصورة الثابتة لا يصدر «سليم» عاماً أبداً: الحول المتقطع لا يظهر في صورة واحدة (جدول المخاطر)، فالأفضل عبارة «لا مؤشرات ظاهرة في هذه الصورة».
"""
from __future__ import annotations

SIDE = {"OD": "اليمنى", "OS": "اليسرى"}
DIRECTION = {"exo": "للخارج", "eso": "للداخل", "hyper_OD": "اليمنى أعلى", "hyper_OS": "اليسرى أعلى"}
ORDER = [("ptosis", "الجفون"), ("lidheight", "ارتفاع الجفن العلوي"), ("tropia", "انحراف العينين"), ("redness", "احمرار الملتحمة"), ("cover", "اختبار التغطية"), ("gaze9", "اتجاهات النظر"), ("anisocoria", "حجم الحدقتين"), ("nystagmus", "الرأرأة")]
MIN_PX_PER_MM = 20.0


def level(decision: str | None) -> str:
    return {"normal": "ok", "refer": "refer"}.get(decision or "", "unsure")


def _value(key: str, m: dict) -> str | None:
    try:
        if key == "ptosis" and m.get("eye"):
            return f"{SIDE[m['eye']]} شبه مغلقة والأخرى مفتوحة"
        if key == "ptosis" and m.get("mrd1_mm"):
            return " · ".join(f"{SIDE[k]} {v:.1f} ملم" for k, v in sorted(m["mrd1_mm"].items()))
        if key == "tropia" and m.get("value") is not None:
            return f"{abs(m['value']):.0f} درجة منشور {DIRECTION.get(m.get('direction'), '')}".strip()
        if key == "anisocoria" and m.get("median_od_mm") is not None:
            return f"{SIDE['OD']} {m['median_od_mm']:.1f} · {SIDE['OS']} {m['median_os_mm']:.1f} ملم"
        if key == "nystagmus" and m.get("decision") == "refer":
            return f"{m.get('frequency_hz', 0):.1f} هرتز، {m.get('value', 0):.1f}°"
        if key == "redness" and m.get("index"):
            return " · ".join(f"{SIDE[k]} {v:.1f}" for k, v in sorted(m["index"].items())) + " (مؤشر)"
        if key == "lidheight" and m.get("cover_mm"):
            return "تغطية الجفن للقزحية: " + " · ".join(f"{SIDE[k]} {v:.1f} ملم" for k, v in sorted(m["cover_mm"].items()))
        if key == "cover" and m.get("value") is not None:
            return f"{abs(m['value']):.0f} درجة منشور"
    except (KeyError, TypeError, ValueError):
        return None
    return None


def _message(key: str, m: dict) -> str:
    d = m.get("decision")
    r = " ".join(m.get("reasons", [])).lower()
    if key == "ptosis":
        if m.get("eye") and d == "refer":
            return "عين واحدة شبه مغلقة بينما الأخرى مفتوحة (جفن شديد الانخفاض لا يُقاس بالملم). يُنصح بمراجعة الطبيب."
        if d == "normal":
            return "ارتفاع الجفن العلوي طبيعي ومتقارب بين العينين."
        if d == "refer":
            return "الجفن العلوي منخفض في إحدى العينين أو الفرق بين العينين كبير."
        return "لم يُحسم القياس. أعد التصوير بعينين مفتوحتين ونظر مباشر إلى العدسة."
    if key == "tropia":
        if d == "normal":
            return "لا انحراف ظاهر بين العينين في هذه الصورة."
        if d == "refer":
            if m.get("hidden_iris_eye"):
                return "قزحية إحدى العينين تميل بشدة نحو زاوية العين، وهذا يوحي بحول واضح. يُنصح بمراجعة طبيب العيون."
            if "symmetric pattern" in r:
                return "ظهر انحراف بين العينين، لكن نمطه متماثل وقد يكون سببه موضع النظر. أعد التصوير بنظر مباشر إلى العدسة قبل الاستنتاج."
            return "ظهر انحراف بين العينين بمقدار يستحق الفحص."
        if "symmetric" in r:
            return "الانحراف متماثل بين العينين وقد يكون سببه موضع النظر. انظر مباشرة إلى العدسة وأعد التصوير."
        h, u = m.get("horizontal_pd"), m.get("h_u_pd")
        if isinstance(h, (int, float)) and isinstance(u, (int, float)) and abs(h) < 4 and u >= 4:
            return (f"لا مؤشر على انحراف في هذه الصورة (القياس نحو {abs(h):.0f} درجة منشور)، لكن هامش الخطأ (±{u:.0f}) أكبر من أن يحسم، "
                    "وهذا لا يعني وجود حول. انظر مباشرة إلى العدسة وأعد التصوير.")
        return "الانحراف قريب من الحد. أعد التصوير بنظر مباشر إلى العدسة."
    if key == "redness":
        if d == "refer":
            w = m.get("worse_eye")
            return (f"ظهر احمرار أوضح في العين {SIDE[w]}. " if w and m.get("asymmetry") and m["asymmetry"] >= 3.5 else "ظهر احمرار في بياض العينين. ") + "يُنصح بمراجعة الطبيب (قد يكون التهاباً أو حساسية أو تهيجاً)."
        if d == "normal":
            return "لا احمرار ظاهر في بياض العينين."
        return "الاحمرار قريب من الحد أو الإضاءة غير مناسبة. أعد التصوير بإضاءة بيضاء متجانسة وعينين مفتوحتين."
    if key == "lidheight":
        return {"normal": "الجفنان العلويان يغطيان جزءاً من القزحية كالمعتاد.", "refer": "الجفن العلوي مرتفع ويظهر بياض العين فوق القزحية. يُنصح بمراجعة الطبيب (من أسبابه أمراض الغدة الدرقية)."}.get(d, "ارتفاع الجفن العلوي غير حاسم. أعد التصوير بنظر مباشر إلى العدسة وعينين مفتوحتين.")
    if key == "anisocoria":
        return {"normal": "الحدقتان متقاربتان في الحجم.", "refer": "الحدقتان مختلفتان في الحجم."}.get(d, "فرق حجم الحدقتين غير حاسم.")
    if key == "cover":
        return {"normal": "لم تتحرك العين عند التغطية والكشف.", "refer": "تحركت العين لإعادة التثبيت عند التغطية."}.get(d, "نتيجة التغطية غير حاسمة. أعد الفحص بتغطية كاملة وثابتة.")
    if key == "gaze9":
        return {"normal": "الحركة متماثلة في اتجاهات النظر.", "refer": "اختلاف بين اتجاهات النظر."}.get(d, "اتجاهات النظر غير حاسمة.")
    if key == "nystagmus":
        return {"normal": "لا اهتزاز إيقاعي في العينين.", "refer": "اهتزاز إيقاعي في العينين."}.get(d, "الاهتزاز غير حاسم.")
    return ""


def build_items(modules: dict) -> list[dict]:
    items = []
    for key, title in ORDER:
        m = modules.get(key)
        if not isinstance(m, dict) or "decision" not in m:
            continue
        lv = level(m["decision"])
        v = _value(key, m)
        if key == "tropia" and lv == "refer" and "symmetric pattern" in " ".join(m.get("reasons", [])).lower():
            lv, v = "unsure", None        # نمط متماثل = قد يكون النظر أبعد من العدسة (لا انحرافاً حقيقياً)؛ لا يُفرَّق من إطار واحد فلا إحالة منه (قاعدة 16، ADR-41)
        items.append({"key": key, "title": title, "level": lv, "value": ("≈ " + v) if (v and lv == "unsure") else v, "message": _message(key, m),
                      "details": {"decision": m["decision"], "reasons": m.get("reasons", []), "versions": m.get("versions", {})}})
    return items


def _friendly_eye_issue(reason: str) -> str:
    r = (reason or "").lower()
    if "blink" in r:
        return "إحدى العينين مغمضة أو شبه مغمضة."
    if r.startswith("glint"):
        return "لم يظهر انعكاس الفلاش بوضوح في إحدى العينين. شغّل الفلاش وانظر إلى العدسة."
    if "scale" in r or "limbus" in r or "refine" in r:
        return "لم تتضح حدود القزحية في إحدى العينين. حسّن الإضاءة وافتح العينين أكثر."
    return "تعذر قياس إحدى العينين."


def _overall(items: list[dict], advice_unsure: str, ok_text: str) -> dict:
    refer = [i["title"] for i in items if i["level"] == "refer"]
    unsure = [i["title"] for i in items if i["level"] == "unsure" and not i.get("capped")]
    if not refer and not unsure and any(i.get("capped") for i in items):
        return {"level": "ok", "title": "لا مؤشرات ظاهرة في الجفون والحدقتين", "message": "الحول لا يُستبعد بصورة واحدة. إن اشتبهت به فراجع الطبيب."}
    if refer:
        return {"level": "refer", "title": "يُنصح بمراجعة طبيب العيون", "message": "ظهر مؤشر في: " + "، ".join(refer) + "."}
    if unsure or not items:
        oks = [i["title"] for i in items if i["level"] == "ok"]
        res = [i["message"] for i in items if i["level"] == "unsure" and not i.get("capped") and (i.get("details") or {}).get("min_tier")]
        head = ("لا مؤشر ظاهر في: " + "، ".join(oks) + ". ") if oks else ""
        why = ("غير حاسم: " + "، ".join(unsure) + ". ") if unsure else ""
        return {"level": "unsure", "title": "النتيجة غير حاسمة", "message": head + why + (res[0] if res else advice_unsure)}
    return {"level": "ok", "title": "لا مؤشرات ظاهرة", "message": ok_text}


def overall_for(items: list[dict]) -> dict:
    """الحكم العام لقائمة بنود (للجلسات متعددة الصور): نفس صياغة الصورة الواحدة."""
    return _overall(items, "أعد التصوير بإضاءة جيدة ونظر مباشر إلى العدسة.", "لا مؤشرات ظاهرة في هذه الصور. الصور وحدها لا تكشف الحول المتقطع.")


def photo_summary(doc: dict) -> dict:
    modules = {"ptosis": doc.get("one_eye_closed_decision") or doc.get("ptosis_decision"), "lidheight": doc.get("lidheight_decision"), "tropia": doc.get("tropia_experimental"), "redness": doc.get("redness_decision"), "anisocoria": doc.get("anisocoria_experimental")}
    items = build_items({k: v for k, v in modules.items() if v})
    for i in items:                                           # الحول من صورة واحدة لا يُطمئن أبداً (docs/tropia_nuisance_analysis.md): «طبيعي» قد يخفي حولاً حقيقياً
        if i["key"] == "tropia" and i["level"] == "ok":
            i["level"], i["capped"] = "unsure", True
            i["message"] = "لا انحراف ظاهر في هذه الصورة، لكن الصورة وحدها لا تستبعد الحول."
    notes = []
    for name, e in (doc.get("eyes") or {}).items():
        if not e.get("ok"):
            notes.append(_friendly_eye_issue(e.get("reason", "")))
    ppms = [e.get("px_per_mm_used") for e in (doc.get("eyes") or {}).values() if e.get("px_per_mm_used")]
    if ppms and min(ppms) < MIN_PX_PER_MM:
        notes.append("الصورة بعيدة قليلاً. قرّب الهاتف لدقة أفضل.")
    overall = _overall(items, "أعد التصوير بإضاءة جيدة ونظر مباشر إلى العدسة.", "لا مؤشرات ظاهرة في هذه الصورة. الصورة وحدها لا تكشف الحول المتقطع.")
    return {"kind": "photo", "overall": overall, "items": items, "notes": list(dict.fromkeys(notes))}


def video_summary(res: dict) -> dict:
    items = build_items(res.get("modules", {}))
    sd = res.get("session_decision") or {}
    if sd.get("decision") == "refer" or not sd:
        overall = _overall(items, "أعد التصوير وفق الخطوات.", "")
    elif sd["decision"] == "normal":
        overall = {"level": "ok", "title": "لا مؤشرات ظاهرة", "message": "اكتملت الفحوص المطلوبة ولم يظهر ما يستدعي الإحالة."}
    else:
        weak = [i["title"] for i in items if i["level"] == "unsure"]
        skipped = [dict(ORDER)[k] for k in ("cover",) if "skipped" in (res.get("modules", {}).get(k) or {})]
        parts = []
        if weak:
            parts.append("غير حاسم: " + "، ".join(weak) + ".")
        if skipped:
            parts.append("لم يُجرَ: " + "، ".join(skipped) + ".")
        overall = {"level": "unsure", "title": "النتيجة غير حاسمة", "message": " ".join(parts) or "أعد التصوير وفق الخطوات."}
        if any(i["level"] == "refer" for i in items):
            overall = _overall(items, "", "")
    notes = []
    if res.get("partial"):
        notes.append("النتيجة جزئية: أُوقفت المعالجة قبل نهاية الفيديو.")
    return {"kind": "video", "overall": overall, "items": items, "notes": notes}


REFRACTIVE_MSG = {
    "likely_refractive": ("unsure", "تحسّنت الرؤية بالثقب، وهذا يوحي بخطأ انكساري (قصر نظر أو طول نظر أو استجماتزم). يُنصح بفحص النظر وتصحيحه."),
    "not_explained": ("refer", "الرؤية ضعيفة ولم تتحسن بالثقب. قد يكون السبب غير انكساري، فيُنصح بمراجعة الطبيب."),
    "no_signal": ("ok", "لا مؤشر على خطأ انكساري مؤثر. الفحص لا يستبعد الأخطاء الصغيرة."),
    "inconclusive": ("unsure", "فحص الثقب غير حاسم. أعد الاختبار مع تثبيت الثقب أمام العين."),
}


def va_summary(res: dict) -> dict:
    """ملخص اختبار حدة البصر (وفحص الثقب إن أُجري) بلغة بسيطة."""
    from core.visual_acuity.snellen import decimal_acuity, snellen6
    dec = res.get("decision", {})
    items = []
    for eye, nm in (("OD", "العين اليمنى"), ("OS", "العين اليسرى")):
        r, d = res["results"].get(eye), dec.get(eye, {})
        if not r:
            continue
        msg = {"normal": "حدة البصر ضمن المعتاد.", "refer": "حدة البصر أقل من المعتاد."}.get(d.get("decision"), "حدة البصر غير حاسمة. أعد الاختبار.")
        if r.get("limit") == "floor":
            val = f"أفضل من {snellen6(r['logmar'])}"
        else:
            val = f"{snellen6(r['logmar'])} تقريباً ({r['logmar']:.2f} logMAR)"
        items.append({"key": "va_" + eye, "title": nm, "level": level(d.get("decision")), "value": val, "message": msg + (" (بالنظارة)" if res.get("wears_correction") else ""),
                      "details": {"decision": d.get("decision"), "reasons": d.get("reasons", []), "ci95": r.get("ci95"), "decimal": decimal_acuity(r["logmar"])}})
    for eye, nm in (("OD", "العين اليمنى"), ("OS", "العين اليسرى")):
        rf = (res.get("refractive") or {}).get(eye)
        if rf:
            lv, m = REFRACTIVE_MSG.get(rf["decision"], REFRACTIVE_MSG["inconclusive"])
            items.append({"key": "ref_" + eye, "title": "فحص الثقب · " + nm, "level": lv, "value": f"{snellen6(rf['plain_logmar'])} ← {snellen6(rf['pinhole_logmar'])}" if "plain_logmar" in rf else None, "message": m,
                          "details": {"decision": rf["decision"], "reasons": rf.get("reasons", [])}})
    overall = {"normal": ("ok", "لا مؤشر على ضعف في النظر", "حدة البصر في العينين ضمن المعتاد."), "refer": ("refer", "يُنصح بفحص النظر", "حدة البصر أقل من المعتاد في إحدى العينين أو بينهما فرق."),
               "inconclusive": ("unsure", "النتيجة غير حاسمة", "أعد الاختبار بمسافة وإضاءة صحيحتين.")}[dec.get("decision", "inconclusive")]
    notes = []
    if any(i["key"].startswith("ref_") and i["level"] == "unsure" and "تحسّنت" in i["message"] for i in items):
        notes.append("تحسّن الرؤية بالثقب يوحي بخطأ انكساري. هذا فحص أولي لا يقيس الديوبتر.")
    return {"kind": "acuity", "overall": {"level": overall[0], "title": overall[1], "message": overall[2]}, "items": items, "notes": notes}


def farpoint_summary(res: dict, klass: str) -> dict:
    """ملخص تقدير قصر النظر بالنقطة البعيدة: تقدير مبدئي بلغة بسيطة وتنبيه صريح أنه ليس وصفة."""
    if not res.get("ok"):
        return {"level": "unsure", "title": "تعذّر التقدير", "message": "القياسات غير كافية أو غير متسقة. أعد قياس مسافة الوضوح لثلاثة أحجام حروف مرتين لكل حجم."}
    lo, hi = res["myopia_ci95"]
    rng = f"بين {lo:.1f} و{hi:.1f}" if lo is not None and hi is not None else "غير محدد"
    est = f"قصر نظر تقديري نحو {res['myopia_d']:.1f} ديوبتر ({rng})"
    title, level = {"none": ("لا قصر نظر واضح", "ok"), "myopia": ("مؤشر على قصر النظر", "refer"), "high": ("مؤشر على قصر نظر عالٍ", "refer")}.get(klass, ("غير حاسم", "unsure"))
    return {"level": level, "title": title, "message": est + ". تقدير أولي لا يغني عن فحص النظر ولا يُستعمل وصفةً."}


def color_summary(res: dict) -> dict:
    d = res["decision"]
    lv = level(d)
    if d == "normal":
        o = {"level": lv, "title": "رؤية الألوان (الأحمر والأخضر) طبيعية", "message": f"قرأت {res['correct']} من {res['n_rg']} لوحات بنجاح."}
    elif d == "refer":
        o = {"level": lv, "title": "يُنصح بفحص رؤية الألوان عند الطبيب", "message": f"قرأت {res['correct']} من {res['n_rg']} لوحات فقط. قد يدل ذلك على ضعف في إدراك الأحمر أو الأخضر، وهو شائع ولا يعني بالضرورة مرضاً في العين. تأكد أن الشاشة بأعلى سطوع وبلا مرشح ألوان ثم أعد الاختبار."}
    else:
        o = {"level": lv, "title": "النتيجة غير حاسمة", "message": "تعذّر الحكم بثقة (لوحة التحكم لم تُقرأ أو النتيجة بين الحدين). ارفع سطوع الشاشة، عطّل مرشح الضوء الأزرق، وأعد الاختبار."}
    return {"kind": "color", "overall": o, "items": [{"key": "color", "title": "رؤية الألوان", "level": lv, "value": f"{res['correct']} من {res['n_rg']}", "message": o["message"], "details": {"decision": d, "reasons": res.get("reasons", [])}}], "notes": []}


def amsler_summary(res: dict) -> dict:
    d = res["decision"]
    lv = level(d)
    items = []
    names = {"wavy": "خطوط متموّجة أو منحنية", "missing": "منطقة غائبة أو معتمة", "blurry": "منطقة ضبابية", "no_center": "عدم رؤية النقطة المركزية"}
    for k, v in sorted(res["eyes"].items()):
        msg = "لا تشوّه ولا بقع غائبة." if v["decision"] == "normal" else ("لاحظت: " + "، ".join(names[a] for a in v["answers"]) + ("، " if v["answers"] and v["marks"] else "") + (f"وعلّمت {v['marks']} خلية" if v["marks"] else "") + (" قرب المركز." if v["central_marks"] else "."))
        items.append({"key": "amsler_" + k, "title": "العين " + SIDE[k], "level": level(v["decision"]), "value": None, "message": msg, "details": {"decision": v["decision"], "reasons": []}})
    if d == "normal":
        o = {"level": lv, "title": "لا تشوّه ظاهر في الشبكة", "message": "لم تُلاحَظ تشوهات أو بقع في أي من العينين. كرّر الاختبار دورياً، ولا يغني عن الفحص الدوري."}
    elif d == "refer":
        o = {"level": lv, "title": "يُنصح بمراجعة طبيب العيون", "message": "لاحظت تشوهاً أو بقعة في الشبكة. إذا ظهر ذلك فجأة فراجع الطبيب في أقرب وقت."}
    else:
        o = {"level": lv, "title": "النتيجة غير حاسمة", "message": "اختبر العينين كلتيهما، كل عين على حدة، وأعد الاختبار."}
    return {"kind": "amsler", "overall": o, "items": items, "notes": []}
