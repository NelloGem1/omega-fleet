# OBJECT HIERARCHY SCHEMA — vstruct.py (Phase 9)

## Object
```json
{
  "name": "bird", "kind": "bird",
  "components": { "<cid>": Component },
  "order": ["body","head", ...],          // draw order, parents first
  "rels":    [ Relationship, ... ],
  "poses":   { "<pose_name>": { "<cid>": PartialTransform } },
  "required": ["<cid>", ...]              // missing-component checks
}
```

## Component
```json
{
  "parent": "<cid>" | null,     // hierarchy edge; null = root
  "pos":    [x, y],             // local offset in parent's frame
  "scale":  1.0,                // uniform, must be > 0
  "rot":    0.0,                // degrees, about local origin
  "shapes": [ geo shape dicts ],// geo.py primitives (circle/ellipse/rect/poly/line/arc)
  "hidden": false
}
```

## Relationship (explicit data, never inferred)
```json
{ "a": "<cid>", "b": "<cid>", "type": "<REL>", "joint": "<optional axis/joint label>" }
```
REL ∈ `attached_to, connected_to, above, below, inside, behind, in_front_of, symmetrical_with, supports, rotates_around`
- `symmetrical_with` requires `joint` = `"x=<v>"` or `"y=<v>"` mirror axis (validated numerically)
- `rotates_around`/`attached_to` may carry a joint label (`shoulder`, `axle`, `hip`…)

## Pose
Named bundle of partial transforms: `{cid: {pos?|rot?|scale?|hidden?}}`.
`vstruct.set_pose(obj,'fly')` → overrides; `render(obj,pose='fly')` resolves names.
Multiple ops compose via `vstruct.xform(obj,cid, move=|pos=|rot=|scale=|hide=|show=)`.

## Transform composition
`world_tf()` composes parent chain: `M_new = M_old ∘ T_node` matching geo.xf order
(rotate → scale → translate). Child transforms are expressed in the parent's frame —
rotating `torso` carries `head`/`arm_*`/`leg_*` with it; unaffected siblings untouched.

## Validation (`vstruct.validate(obj, strict_overlap=False)`)
Errors: `missing_component`, `invalid_parent`, `parent_cycle`, `not_in_draw_order`,
`invalid_rel_type`, `rel_missing_component`, `missing_transform`, `invalid_transform`,
`nonpositive_scale`, `invalid_pos`, `symmetry_violation`.
Warnings: `symmetry_axis_undeclared`, `symmetry_axis_bad`, `sibling_overlap` (bbox heuristic, >60% overlap of smaller sibling).

## Render
`flatten(obj, pose, overrides)` → geo shape list → `geo.render_shapes` (existing renderer, untouched).
`render(obj,W,H,bg,pose,overrides)` → PIL RGB.

## Demo objects (vstruct.LIB)
bird (9 comps: body/head/eye/beak/wing_l/wing_r/tail/leg_l/leg_r; poses stand/fly/land),
human (6 comps; stand/walk/sit), vehicle (5; parked/moving — wheels `rotates_around` axle),
gear (4; idle/spin — teeth connected_to rim, axis rotates), building (6; day/night —
floors/windows inside walls, roof above, foundation supports).
