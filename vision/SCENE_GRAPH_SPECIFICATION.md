# SCENE GRAPH SPECIFICATION — Module 10

## Object entry
```json
{
  "oid": "bird",                 // unique within scene; required
  "kind": "bird",                // vstruct/VWORLD_LIB constructor name
  "category": "animal",          // free label from construction metadata
  "bbox": [x0,y0,x1,y1],         // world pixels, measured via vstruct.bbox_of
  "centroid": [cx,cy],
  "orient": 0.0, "depth": 1,     // depth: lower = drawn first = farther
  "pose": "stand|null",
  "visible": true,
  "provenance": "constructed|cinema_screenplay|api_spec|...",
  "components": 9,               // hierarchy size
  "hierarchy_ok": true           // vstruct.validate result
}
```

## Relationship record
```json
{"a":"bird","b":"branch","type":"supported_by","confidence":1.0,
 "provenance":"declared_spec","note":"perched on limb",
 "b_comp":"limb",                              // optional component hint
 "geom_check":{"consistent":true,"metric":{"x_overlap":1.0,"gap":2.0}}}
```

### The 14 types
| type | direction | evidence |
|---|---|---|
| above / below / left_of / right_of | A relative to B | centroid separation + bbox ordering, conf = separation/0.3·dim |
| inside / contains | bbox containment (±2px) | conf 0.9; contains derived from inside |
| overlaps | bbox intersection / min area > 5% | conf = overlap·3 |
| near | centroid dist < 22% of diagonal | conf = 1 − d/0.22 |
| supported_by | bottom within 8px of other's top + x-overlap > 30% | inferred BOTH directions; declared version geom-checked (gap<12, xov>0.25) |
| attached_to / connected_to | declared only | geom_check: centroid dist < 35% diagonal |
| moving_toward / moving_away_from | temporal only | WorldModel velocity, Δdistance > 2px/step |

Rules:
- Inferred relations never override declared ones (dedup on a,b,type).
- `provenance` is mandatory; consumers must not treat `inferred_bbox` as fact.
- Relations not listed above cannot be expressed — extend the enum deliberately.

## Placement (`vworld.place`)
`place(kind|obj, x, y, scale, rot, pose, anchor, oid, category, depth, provenance)`
- `anchor`: `bottom` (default, feet-on-ground), `center`, `top`.
- scale/rot applied to root components then the measured bbox is re-anchored — rot≠0 rotates about object-space origin (documented approximation).
- pose: named vstruct pose or overrides dict.

## Occlusion
`sg.occlusion()` → `[{occluder, occluded, frac}]` where frac = covered fraction of the occluded bbox (>15%). Draw order = ascending `depth`.

## Temporal (`WorldModel`)
`add_frame(sg)` per step → tracks[oid] = {positions, velocity, direction, speed, frames_seen}; events: appearance/disappearance/frame; `transitions(thresh)` → cut/whip; `temporal_rels()` → moving_toward/away.
