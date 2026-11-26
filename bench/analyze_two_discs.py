"""Stage 0 noise analysis for two printed discs (10 mm, centres 45 mm apart).
Runs anywhere with Python, numpy, opencv and ffmpeg. Output is a small JSON
(a few KB) to send back instead of the video.

    python -m bench.analyze_two_discs VIDEO.mp4 --out reports/stage0_run.json
"""
import argparse, json, subprocess, sys
import numpy as np, cv2

from core.aggregation.intervals import std_upper

GATE_NOISE_MM = 0.0125


def probe(path):
    o = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height,avg_frame_rate,codec_name,bit_rate,duration:stream_side_data=rotation',
                        '-of', 'json', path], capture_output=True, text=True, check=True).stdout
    s = json.loads(o)['streams'][0]
    w, h = int(s['width']), int(s['height'])
    rot = 0
    for sd in s.get('side_data_list', []):
        if 'rotation' in sd: rot = int(sd['rotation'])
    if abs(rot) in (90, 270): w, h = h, w
    a, b = s['avg_frame_rate'].split('/')
    return dict(W=w, H=h, fps=float(a) / float(b), codec=s['codec_name'],
                bitrate=int(s.get('bit_rate', 0)), duration=float(s.get('duration', 0)))


def centroid(g, cx, cy, S):
    x0, y0 = max(int(cx - S // 2), 0), max(int(cy - S // 2), 0)
    c = g[y0:y0 + S, x0:x0 + S]
    f = cv2.GaussianBlur(c, (0, 0), 1.0).astype(np.float64)
    bg, fg = np.percentile(f, 90), np.percentile(f, 0.5)
    mid = (bg + fg) / 2
    w = np.clip((mid - f) / (bg - fg) * 2 + 0.5, 0, 1); w[w < 0.02] = 0
    m = (w > 0.5).astype(np.uint8)
    _, lab, st, _ = cv2.connectedComponentsWithStats(m)
    k = 1 + np.argmax(st[1:, 4])
    w = w * (cv2.dilate((lab == k).astype(np.uint8), np.ones((9, 9))) > 0)
    s = w.sum(); ys, xs = np.indices(f.shape)
    return (w * xs).sum() / s + x0, (w * ys).sum() / s + y0, np.sqrt(4 * s / np.pi), (c >= 250).mean()


def find_discs(g):
    small = cv2.resize(g, None, fx=0.25, fy=0.25)
    _, bw = cv2.threshold(cv2.GaussianBlur(small, (0, 0), 2), 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    n, _, st, ce = cv2.connectedComponentsWithStats(bw)
    cand = [(st[i, 4], ce[i] * 4) for i in range(1, n)
            if 2000 < st[i, 4] < 20000 and 0.85 < st[i, 2] / st[i, 3] < 1.18]
    cand.sort(key=lambda t: -t[0])
    if len(cand) < 2: sys.exit('did not find two discs in the first frame')
    return sorted([c[1] for c in cand[:2]], key=lambda c: (c[1], c[0]))


def window_radial(x, y, fps):
    k = int(round(fps)); m = len(x) // k
    if m < 3: return m, None
    mx = x[:m * k].reshape(m, k).mean(1); my = y[:m * k].reshape(m, k).mean(1)
    return m, float(np.sqrt(mx.var(ddof=1) + my.var(ddof=1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('video'); ap.add_argument('--out', default='stage0_run.json')
    ap.add_argument('--spacing-mm', type=float, default=45.0)
    ap.add_argument('--diameter-mm', type=float, default=10.0)
    a = ap.parse_args()
    info = probe(a.video); W, H = info['W'], info['H']
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', a.video, '-vf', 'format=gray', '-f', 'rawvideo', '-'],
                         stdout=subprocess.PIPE, bufsize=W * H * 4)
    rows, init, prev, dup = [], None, None, 0
    S = int(round(min(W, H) * 0.26))
    while True:
        b = p.stdout.read(W * H)
        if len(b) < W * H: break
        g = np.frombuffer(b, np.uint8).reshape(H, W)
        sm = g[::8, ::8]
        if prev is not None and np.array_equal(sm, prev): dup += 1
        prev = sm.copy()
        if init is None: init = find_discs(g)
        r = []
        for cx, cy in init: r += list(centroid(g, cx, cy, S))
        rows.append(r)
    p.wait()
    r = np.array(rows); A, B = r[:, 0:4], r[:, 4:8]
    dist = np.hypot(A[:, 0] - B[:, 0], A[:, 1] - B[:, 1])
    ppm = dist.mean() / a.spacing_mm
    fps = info['fps']
    out = dict(video=a.video.split('/')[-1], info=info, frames=len(r), duplicate_frames=dup,
               px_per_mm_from_spacing=ppm,
               px_per_mm_from_diameter=[A[:, 2].mean() / a.diameter_mm, B[:, 2].mean() / a.diameter_mm],
               max_clipped_fraction=float(max(A[:, 3].max(), B[:, 3].max())), seconds=len(r) / fps, gate_mm=GATE_NOISE_MM)
    for name, x, y in [('A', A[:, 0], A[:, 1]), ('B', B[:, 0], B[:, 1]), ('A_minus_B', A[:, 0] - B[:, 0], A[:, 1] - B[:, 1])]:
        m, sd = window_radial(x, y, fps)
        t = np.arange(len(x)) / fps
        out[name] = dict(windows=m, window_radial_px=sd, window_radial_mm=None if sd is None else sd / ppm,
                         window_radial_upper95_mm=None if sd is None else std_upper(sd, m - 1) / ppm,
                         frame_std_mm=float(np.sqrt(x.var(ddof=1) + y.var(ddof=1)) / ppm),
                         drift_px_per_s=[float(np.polyfit(t, x, 1)[0]), float(np.polyfit(t, y, 1)[0])],
                         p2p_px=[float(np.ptp(x)), float(np.ptp(y))])
    out['window_means_A_px'] = [[float(v) for v in r[i:i + int(round(fps)), 0:2].mean(0)] for i in range(0, len(r) - int(round(fps)) + 1, int(round(fps)))]
    # ADR-16: البوابة نسبية. القرصان الجامدان مؤشر تمهيدي (proxy) لا دليل: يتحركان معاً فيخفيان أخطاء كشف اللمعة والحافة.
    rel = out['A_minus_B']['window_radial_upper95_mm']
    out['relative_proxy_upper95_mm'] = rel
    out['relative_proxy_ok'] = bool(rel is not None and rel <= GATE_NOISE_MM and out['seconds'] >= 59 and out['A_minus_B']['windows'] >= 59)
    out['absolute_reported_not_judged'] = {'A_upper95_mm': out['A']['window_radial_upper95_mm'], 'B_upper95_mm': out['B']['window_radial_upper95_mm']}
    n = out['A']['window_radial_upper95_mm']  # قاعدة 5: الحكم بالحد الأعلى 95% لا بالقيمة المتوسطة
    out['passes_noise_gate_provisional'] = bool(n is not None and n <= GATE_NOISE_MM and out['seconds'] >= 59 and out['A']['windows'] >= 59)
    json.dump(out, open(a.out, 'w'), indent=1)
    print(json.dumps({k: out[k] for k in ('video', 'frames', 'seconds', 'px_per_mm_from_spacing', 'A', 'B', 'A_minus_B', 'relative_proxy_upper95_mm', 'relative_proxy_ok', 'passes_noise_gate_provisional')}, indent=1))


if __name__ == '__main__':
    main()
