#!/usr/bin/env python3
"""REGRESSION: OMEGA video spec = exactly 721 frames for the archived
8-scene x 7.5s @12fps production. Rejects 719/720/722, missing or
duplicated frame indices, and non-uniform frame durations.
Runs the REAL pipeline (edit->concat->grade), not a simulation."""
import os, sys, json, glob, re, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
CINEMA = os.path.join(HERE, '..', 'cinema')
sys.path.insert(0, CINEMA)
import core

SPEC_FRAMES = 721
EVIDENCE = os.path.join(CINEMA, 'audit_evidence', 'frame721_evidence.json')

def ffprobe(path, entries, extra=None):
    cmd = ['ffprobe','-v','error','-select_streams','v:0'] + (extra or []) + \
          ['-show_entries', entries, '-of', 'json', path]
    return json.loads(subprocess.run(cmd, capture_output=True, text=True, timeout=600).stdout or '{}')

def decoded_frames(mp4):
    r = subprocess.run(['ffprobe','-v','error','-count_frames','-select_streams','v:0',
                        '-show_entries','stream=nb_read_frames','-of','csv=p=0',mp4],
                       capture_output=True, text=True, timeout=600)
    return int(r.stdout.strip().split('\n')[0])

def frame_indices(frames_dir):
    """per-scene contiguous index check -> list of defects."""
    defects = []
    by_scene = {}
    for f in glob.glob(os.path.join(frames_dir, 's*_*.png')):
        m = re.search(r's(\d+)_(\d+)\.png', f)
        if m: by_scene.setdefault(int(m.group(1)), []).append(int(m.group(2)))
    for s, seq in sorted(by_scene.items()):
        seq.sort()
        if seq != list(range(len(seq))):
            defects.append(f'scene {s}: non-contiguous indices {seq[:5]}...{seq[-3:]}')
    return defects

def timestamp_check(mp4):
    """uniform frame interval ~1/RENDER_FPS via sorted pts diffs
    (B-frames make packet order non-monotonic; mp4 lacks pkt_duration)."""
    fr = ffprobe(mp4, 'frame=pts_time')
    pts = sorted(float(f['pts_time']) for f in fr.get('frames', []) if 'pts_time' in f)
    if len(pts) < 2: return {'ok': False, 'note': 'no pts'}
    expected = 1.0 / core.RENDER_FPS
    diffs = [round(b - a, 6) for a, b in zip(pts, pts[1:])]
    bad = [d for d in diffs if abs(d - expected) > 0.01]
    return {'ok': not bad and abs(pts[-1] - pts[0] - (len(pts)-1)*expected) < 0.05,
            'n': len(pts), 'expected_s': expected, 'first_pts': pts[0], 'last_pts': pts[-1],
            'min_diff': min(diffs), 'max_diff': max(diffs), 'bad_diffs': len(bad)}

def main():
    evidence = {'ts': __import__('time').time(), 'spec': 'OMEGA=721 frames',
                'source_spec': '8 scenes x 7.5s @ 12fps + 1 closing endpoint frame',
                'checks': []}
    def check(name, ok, detail):
        evidence['checks'].append({'name': name, 'pass': bool(ok), 'detail': detail})
        print(('PASS' if ok else 'FAIL'), name, '-', str(detail)[:160])

    src = os.path.join(CINEMA, 'renders', 'prod-last-broadcast', 'screenplay.json')
    spec = json.load(open(src))
    scenes = [dict(s) for s in spec['scenes']]
    exp = sum(max(8, int(s['duration']*core.RENDER_FPS)) for s in scenes) + 1
    check('expected_is_721', exp == SPEC_FRAMES, f'formula={exp}')

    outdir = os.path.join(CINEMA, 'renders', 'prod-last-broadcast-v2')
    os.makedirs(outdir, exist_ok=True)
    movie, clips = core.edit(scenes, outdir)
    graded = core.grade(movie, spec.get('genre','forest'),
                        os.path.join(outdir, 'movie_graded.mp4'))
    final = graded if os.path.exists(graded) else movie

    pngs = len(glob.glob(os.path.join(outdir, 'frames', 's*_*.png')))
    check('png_count_721', pngs == SPEC_FRAMES, f'pngs={pngs}')

    idx_defects = frame_indices(os.path.join(outdir, 'frames'))
    check('frame_indices_contiguous', not idx_defects, idx_defects or 'all scenes contiguous')

    meta = ffprobe(final, 'stream=nb_frames,nb_read_frames,duration,avg_frame_rate,width,height:format=duration')
    st = (meta.get('streams') or [{}])[0]
    check('nb_frames_721', int(st.get('nb_frames', -1)) == SPEC_FRAMES,
          f"nb_frames={st.get('n_frames')}")
    dec = decoded_frames(final)
    check('decoded_721', dec == SPEC_FRAMES, f'nb_read_frames={dec}')
    check('rejects_720', dec != 720, f'decoded={dec} (720 would FAIL)')

    tc = timestamp_check(final)
    check('timestamps_uniform', tc['ok'], tc)

    evidence['ffprobe'] = meta
    evidence['decoded_frames'] = dec
    evidence['png_count'] = pngs
    os.makedirs(os.path.dirname(EVIDENCE), exist_ok=True)
    json.dump(evidence, open(EVIDENCE, 'w'), indent=1)
    npass = sum(c['pass'] for c in evidence['checks'])
    print(f"\n=== {npass}/{len(evidence['checks'])} PASS === evidence -> {EVIDENCE}")
    return 0 if npass == len(evidence['checks']) else 1

if __name__ == '__main__':
    sys.exit(main())
