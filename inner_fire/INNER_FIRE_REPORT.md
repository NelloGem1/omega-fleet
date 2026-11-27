# Ω INNER FIRE — FINAL REPORT (Project INNER FIRE, v0.1.0 prototype)

## 1. Architecture overview

Software-only web experience. One shared beat clock (`AC.currentTime` audio clock) drives music scheduling, fireworks spawning, light pulsing, vibration visualization, and the heartbeat display — true synchronization by construction, not by approximation.

```
inner_fire/
  server.py    — :8912 localhost; static host + POST /api/feedback + /api/session + /api/safety
  index.html   — entire client: sync controller + 5 engines + safety + feedback UI
  feedback.jsonl / sessions.jsonl — append-only audit logs (written at runtime)
tests/test_inner_fire.py — 10 endpoint/validation tests
watchdog.py   — inner_fire registered (:8912, auto-restart)
```

## 2. Root design decisions
- **Web Audio synthesis instead of audio files** — all music is generated (pads, kick, hats, bass, arps). Original by construction → zero licensing risk, tiny footprint, tempo-flexible.
- **Single-file client** — no build step, works offline once served, easy rollback (delete folder).
- **Audio clock as master timeline** — visuals read `beatPhase()` from the same clock that schedules notes, so sync error ≈ 0 (vs. rAF drift).
- **localhost-only binding** — sensory experience is personal; not funnel-exposed. Flip to `0.0.0.0` + tailscale serve only if the user wants remote access.
- **Simulation over hardware** — vibration = on-screen bar visualization; heartbeat = synthetic ECG trace; both labeled SIMULATED in UI *and* persisted in feedback records.

## 3. Files created/modified
- NEW `fleet/inner_fire/server.py`, `fleet/inner_fire/index.html`
- NEW `fleet/tests/test_inner_fire.py`
- MOD `fleet/watchdog.py` (+1 service line)
- Runtime: `inner_fire/feedback.jsonl`, `sessions.jsonl`

## 4. Working features (implemented + tested)
- 3 modes: INNER CALM (62bpm pads/warm), INNER FIRE (104bpm drive), SUPERNOVA (128bpm + fireworks)
- Music: synthesized ambient/energetic/dynamic engines, tempo slider (±30%), volume, auto/manual mode
- Frequency spectrum + beat-synced fireworks (canvas particles, gravity, color palettes per mode)
- Light engine: warm/cool/auto palettes, brightness slider, beat-responsive pulse (clamped)
- Vibration engine (SIMULATED): intensity + frequency sliders, beat-synced bar visualization
- Heartbeat engine (SIMULATED): scrolling ECG-style waveform, adjustable BPM, explicit "not a measurement" label
- Sync status chips, FPS/particle perf monitor, event log, session clock
- Pause/resume, emergency stop + 60s cool-down, auto session timeout (20min, warn at 17min)
- Feedback: 5× 1–10 sliders (relaxation/motivation/excitement/comfort/energy) + pleasant/unpleasant + note → persisted JSONL with disclaimer

## 5. Simulated features (explicitly NOT real)
- Vibration — visual bars only; no motor/hardware
- Heartbeat — synthetic waveform; no PPG/ECG sensor; UI badge + in-canvas text + API disclaimer all say SIMULATED
- "Light" — screen overlay only; no room lighting, no UV/IR/x-ray (declared in safety config)

## 6. Hardware requirements
None for the prototype. Future optional integrations (haptic motor, LED strip, PPG sensor) require: USB/WebSerial or BLE interface, current-limited drivers, hardware safety review, and explicit enable flags — all currently absent by design.

## 7. Test results
- `tests/test_inner_fire.py`: **10/10 PASS** — health, index, safety config, feedback clamp (−5→0, 99→10), disclaimer attached, garbage-input safe, session events, bad-event 400, session listing, 404.
- `node --check` on extracted client JS: clean.
- Live: `GET /health` → ok, `GET /` → 200 (23.2KB).
- NOT tested (honest): actual audio output quality, real fps under load, subjective effects — requires a human at the dashboard.

## 8. Safety verification
Enforced client-side AND mirrored server-side (`/api/safety`):
- Master gain capped (≤0.5 effective), brightness ≤0.85, reduced-motion mode halves particle rate and disables pulse
- No strobe: visual pulse is sinusoidal ≤ beat rate; fireworks spawn ≤1/beat, particle cap 400
- EMERGENCY STOP: instant mute + blackout + particle clear + 60s cool-down before re-arm
- Auto-timeout 1200s with warning at 1020s; pause; per-component sliders can zero any channel
- No heat/pain/insect stimuli, no electrical stimulation, no radiation — software only
- Subjective ratings stored with explicit "not a physiological or medical measurement" disclaimer

## 9. Known limitations
- Audio only plays after first user gesture (browser autoplay policy) — mode cards double as the unlock.
- Music is synthesized chiptune-class, not studio production.
- No real hardware path exists yet — vibration/heartbeat are visual metaphors.
- Sync is sample-accurate for scheduling; visual pulse uses rAF (display-refresh bound).
- Feedback is anonymous local JSONL — no aggregation UI yet.
- Session timeout relies on client clock; a closed tab just ends the session (logged as nothing — honest gap).

## 10. Launch
```
cd fleet && python inner_fire/server.py     # or let watchdog manage it (:8912)
open http://127.0.0.1:8912/                  # click a mode card → experience starts
```
Watchdog auto-restarts it (registered). Rollback: remove the watchdog line + delete `fleet/inner_fire/` — zero coupling to other services.
