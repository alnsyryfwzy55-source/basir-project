from bench.decision_reliability import run


def test_fr13_false_normal_rate_is_bounded_and_symmetric_deviation_is_flagged_after_adr26():
    res = run(n=150, sigma_px_list=(1.0, 3.0), true_pd_list=(0, 10, 14, 20))
    for c in res["cells"]:
        if c["kind"] == "unilateral" and c["true_pd"] >= 10:
            assert c["normal"] <= 0.10, c                    # «سليم» خاطئ لانحراف أحادي ≥ 10 درجات منشور
        if c["true_pd"] == 0:
            assert c["refer"] <= 0.03, c                     # إحالة خاطئة لعين سليمة
        if c["noise_px"] == 1.0 and c["kind"] == "symmetric" and c["true_pd"] >= 14:
            assert c["refer"] >= 0.9                         # بعد ADR-26 لا يُفرَّق المتماثل عن الأحادي من صورة واحدة: يُحال ويُكتب تنبيه التثبيت
