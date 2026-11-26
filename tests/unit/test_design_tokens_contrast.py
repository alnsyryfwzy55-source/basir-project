"""تصميم الواجهة (ADR-47): ألوان الفاتح والداكن تحقق تبايناً ≥ 4.5 (WCAG AA) لكل أزواج النص والخلفية المستعملة."""
import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[2] / "tools" / "app" / "web" / "css" / "app.css").read_text(encoding="utf-8")
PAIRS = [("text", "bg"), ("text", "surface"), ("text", "surface-2"), ("muted", "bg"), ("muted", "surface"), ("muted", "surface-2"),
         ("brand", "surface"), ("brand", "bg"), ("brand", "brand-soft"), ("brand-ink", "brand"),
         ("ok", "ok-bg"), ("refer", "refer-bg"), ("unsure", "unsure-bg"), ("ok", "surface"), ("refer", "surface"), ("unsure", "surface")]


def _tokens(block: str) -> dict:
    out = {}
    for k, v in re.findall(r"--([a-z0-9-]+):(#[0-9a-fA-F]{3,6})\b", block):
        out[k] = "#" + "".join(ch * 2 for ch in v[1:]) if len(v) == 4 else v
    return out


def _blocks():
    light = _tokens(re.search(r":root\{(.*?)color-scheme:light\}", CSS, re.S).group(1))
    dark = {**light, **_tokens(re.search(r':root\[data-theme="dark"\]\{(.*?)color-scheme:dark\}', CSS, re.S).group(1))}
    return {"light": light, "dark": dark}


def _lum(h: str) -> float:
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_all_text_pairs_meet_wcag_aa_in_light_and_dark():
    bad = []
    for name, t in _blocks().items():
        for fg, bg in PAIRS:
            r = ratio(t[fg], t[bg])
            if r < 4.5:
                bad.append(f"{name}: {fg} on {bg} = {r:.2f}")
    assert not bad, bad


def test_dark_block_overrides_every_light_color_token():
    b = _blocks()
    light_only = re.search(r":root\{(.*?)color-scheme:light\}", CSS, re.S).group(1)
    dark_txt = re.search(r':root\[data-theme="dark"\]\{(.*?)color-scheme:dark\}', CSS, re.S).group(1)
    for k in _tokens(light_only):
        if k in ("shadow", "radius", "ribbon", "font", "font-display"):
            continue
        assert k in _tokens(dark_txt), f"dark theme misses --{k}"
