# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

**Read `NOTES.md` first.** It is the running handoff doc: current state, the constraint-priority
rationale, hard-won facts about the geometry stack, and open items awaiting Duncan's decisions.
This file covers commands and structure; `NOTES.md` covers why the code is the way it is. Keep
`NOTES.md` current when the state of play changes.

## Commands

```bash
python3 build.py              # headless build: writes build/*.obj + build/manifest.json
python3 build.py <bake.obj>   # ...over a baked substrate instead of the transcribed rig
                              #    (`build.stamped` adds the authored facts an OBJ cannot carry)
pytest -q                     # the suite; `python3 -m pytest` works too
pytest -q -k lap              # single test by name
pip install -e .              # make `skinning` importable elsewhere — needs a modern pip
```

**That last one needs a recent pip, in a venv.** This machine's system pip is 22.0.2 and
setuptools 59, and against those `pip install -e .` fails outright (no PEP 660 hook) while
`pip install .` is worse: it silently writes an `UNKNOWN-0.0.0` dist-info with **no package in
it** and exits 0. `python3 -m venv .venv && .venv/bin/pip install -U pip` first, or install into
an environment that already has one. See the comment in `pyproject.toml`.

Every tunable number is in `skin-parameters.yaml`, validated against
`skinning/skin/skin-parameters.schema.json`. `build.py` reads it and prints which file it used. A what-if is a
full copy of the file passed as `build(params=parameters.load_validated(path))` — never an
override of individual knobs. See **Parameters** below.

Run pytest from the repo root. The tests import `build`, the rig, as a top-level module, and
`pyproject.toml`'s `pythonpath = ["."]` is what puts the root on the path — before that line a
bare `pytest` failed collection with five errors and only `python3 -m pytest` worked, because
the `-m` form inserts the working directory and the plain one does not.

**Running the tests overwrites `build/`.** `tests/test_offset.py` calls `build(parts)` on the
synthetic rig, so a pytest run replaces whatever bake was last built — manifest included, which is
what `blender/display.py` reads. Build the bake you want *after* the tests, not before, or
`reload()` quietly shows you the rig. Caught once, after a reload displayed four `Substrate_N`
boxes instead of a 36-part bake.

`build.py` prints a per-skin line (residual, clearance, slope deviation, open/closed), what
`clean` removed from that skin, and the separation of every **pair** of skins. Every number but
the clean line is measured on the **raw** emission, before cleaning — see **Cleaning a mesh**.

A skin whose rules select no face of the substrate is **skipped, and said so** — no OBJ, no
manifest entry, and last run's file for that skin is swept out of `build/` with the stale
substrate copies, because it holds geometry offset from a different substrate. That is a real condition rather than a defect: a masonry skin needs a wall a
cornice finishes **and stamped with that masonry's material**, so the rig and the headhouse bake
build neither, the deck bakes build the firewall's alone and the unit8 bake the brick's alone. `pipeline.covered` is the test, and
its docstring records what an empty skin does to everything downstream of it if it is let through
(`clean`, `clearance`, `buried`, `separation` and `write_obj` all raise on a shape of `(0,)`).

**The verdict is `measure.intersects` and `measure.buried`, not `clearance`** (Duncan,
2026-08-25). A residual above ~1e-9 still means something broke. Beyond that the build warns when
a skin crosses itself, crosses the substrate, has a sample inside a part, or when any two skins
cross each other. Those are properties of the geometry: a crossing is a crossing however the
sheets are tiled, and containment is signed where a closest-point distance is not.

**Buried means strictly inside.** A sample *on* a part's surface does not count, and that has to
be said in code rather than left to `trimesh.contains`, which casts a ray in a random direction
and resolves a boundary point whichever way the ray leaves: the deck bake's cladding read 3 and 4
in alternate runs with nothing about the geometry changing. It is not a rare reading either —
`facade_offsets`' "the outer system owns the corner" branch offsets a facade by **zero**, which
puts the skin's vertices in a substrate face on purpose. So containment is confirmed against the
distance to the surface, and `measure.SURFACE_TOL = 1e-6` is the union's float32 floor rather than
a weld radius: the sample that flapped sat 6.390e-07 m from `CapPlate-Deck9-N`, on the plane its
cornice shares, and below that figure there is no fact of the matter about which side it is on.

`clearance` is now **printed and asserts nothing**. It could not tell a skin that deliberately
stops short of something standing proud of the wall from one folded through itself — it samples
vertices and centroids against every part — and worse, its answer depends on how the surface
happens to be triangulated: cleaning the cladding once moved it 63.9999 → 84.1503 mm with no
surface moved. What forced the change is that it would have warned **forever**: the cheek lining
Duncan asked for read 79.97 mm against an 85 mm offset inherently, because the reveal's mouth
sits on the headhouse roof. That reading is now **18 mm and correct** — the lining stands at
`reveal`, so on any substrate with a lined opening the cladding's clearance *is* the authored
reveal and `distance` is not the floor anywhere. The demotion was right for a further reason than
the one it was made for. It was never a crier of wolf — the warning it printed on the cornices
bake for weeks was **right**, and named a real defect four other checks missed — but a verdict
that fires on correct geometry stops being read. It stays printed because a low reading is still
worth seeing. See NOTES, *"The clearance verdict"*.

To view the result, in Blender's Python console:

```python
exec(open("/home/duncan/skin-test/blender/display.py").read())
reload()                    # skins only
reload(substrate=True)      # and the transcribed substrate, to check transcription
```

Substrate parts emitted from a bake keep their own names (`Substrate_Parapet-Headhouse-N`),
because eighteen boxes called `Substrate_7` are no use for checking one. The `Substrate_` prefix
stays regardless: the stale-copy sweep in `build()` globs on it.

**The module reads the substrate and never writes it.** `build()` emits skins only;
`build(emit_substrate=True)` additionally dumps the parts as OBJ, and `python3 build.py`
opts in because this rig transcribes its substrate rather than owning it. Do not opt in
where the substrate is live geometry — in the student-house the parts are Bonsai IFC
objects carrying semantic data, and a second dead copy of each beside the original would
leave two sources of truth in the scene. Manifest entries carry a `role` (`skin` /
`substrate`) and `display.reload()` skips `substrate` unless asked. The backstop is that
`clear()` removes only objects tagged `skin_generated`, so nothing here can delete or
overwrite geometry it did not itself import.

## Code review

Run `/code-review high` before a meaningful chunk of work lands — not per commit, and `high`
rather than the default because the changes here introduce seams rather than tweak lines. It
reviews the **current diff** by default, and also takes a path or branch target: use
`/code-review high skinning/skin/` to reach code that is committed and therefore outside any diff.

`git diff` does not see untracked files, so **`git add -N` any new file first** or it is invisible
to the review. A whole new module went unreviewed this way once before it was caught.

Two things that review catches and the rest of the stack cannot. The tests and the build both
exercise the happy path, so a knob that is only wrong when *supplied* passes everything —
`build(params=...)` skipped schema validation entirely and separation went 64.215 → 558.849 mm
(the figures the synthetic rig gave before its parameters were re-tuned on 2026-08-15)
with no error. And documentation that asserts a property the code does not have is invisible to a
test by construction. Both were found by an independent reader checking claims against code.

`--fix` applies findings to the working tree; omit it to see them first. Findings are a starting
point, not a verdict — verify each against the code before acting, because some are wrong.

## Architecture

The problem: offset a **substrate** (an assembly of solid parts) outward by a fixed distance to
produce **skins** — open surfaces covering a chosen subset of faces. Nothing in the Python
geometry stack ships a planar (mitered) offset, so `skinning/skin/offset.py` is ours.

Data flows one way:

```
skin-parameters.yaml                    every tunable number, JSON-Schema validated
   → skinning/skin/parameters.load_validated()   → dict; the ONLY file that reads it
   → rules.check_skins(params)          joins the numbers to RULES by `rules:`

build.py  PART_N vertex/face literals   (transcribed from Blender, snapped to 1 µm)
   → substrate.polyhedron()             list[Trimesh], one per part
     ...or substrate.from_obj()         a baked export, one part per `o` group
   → build.stamped()                    the authored facts an OBJ cannot carry:
                                        roof zone, masonry material, unsurveyed
   → pipeline.run(parts, params)        the seam: substrate in, skins out
       → pipeline.prepare()             group_cornices → group_caps → union → Faces
       → rules.skins(params, faces)     ...and one skin per instance the substrate
                                        carries: a membrane per roof
       → skin_over()                    planar_offset → keep() → lap
       → clean()                        coplanar overlap dissolved, after the fact
   → write_obj()                        build/*.obj as n-gons + manifest.json
   → blender/display.py                 imports, tags, displays
```

**The package is the migration.** Everything importable lives under `skinning/`, and the rig lives
outside it:

```
skinning/                  the distribution — `pip install -e .`, or from the git URL
  skin/                    the geometry. Knows nothing about buildings
  rules.py                 every derivation: what a wall is, which faces each skin covers
  pipeline.py              the seam: run(parts, params), plain data in and out
build.py                   this rig: PART_N substrate, OBJ emission, printed report
audit.py                   scratch: the mesh tables in NOTES, measured
skin-parameters.yaml       this rig's authored numbers
```

The student-house does `from skinning import pipeline, rules`, hands them its own parts and
`topo["skin"]`, and supplies its own reporting; `build.py` never leaves this repo. That is why the
rules are not in `skinning/skin/` and the emission is not in `pipeline`: each boundary is drawn
where the migration cuts, and `tests/test_seam.py` fails if the dependency ever points the other
way.

The **schema is inside the package and the parameter file is not**, which is the one place the two
stop looking alike. `skinning/skin/skin-parameters.schema.json` is the shape `rules.py` consumes —
code, like the `RULES` table, and read by every validation path — so it ships. `skin-parameters.yaml`
is this rig's numbers and stays at the root; an installed copy has no parameter file beside it and
`load` says so rather than raising `FileNotFoundError` at a path inside site-packages.

Split out 2026-08-28 and packaged the same day, with no geometry moved — the printed report and
every OBJ are byte-identical on all four substrates, which is the check to repeat after touching
any of it.

Key invariants, each of which spans several files:

- **Geometry is headless.** `blender/display.py` is the only file that imports `bpy`, and it only
  loads — it never authors geometry. Everything else is trimesh/numpy and runs without Blender.
- **The union is computed about the origin.** `substrate.union` shifts the parts to the origin,
  unions, and shifts back — manifold3d is float32, whose resolution scales with magnitude, and
  where two nearly-coplanar faces meet that error is amplified by the shallow angle between them.
  Measured: the headhouse parapets at 15 m out unioned into **two** bodies, the second a 359 mm
  sliver of mean thickness 0.04 µm, well under manifold3d's own accuracy floor. Centred, one clean
  body. The shift is snapped to the same 1 µm lattice so coordinates do not drift off it.
  **A component too thin to be a solid is dropped**, for the same reason: where two parts meet
  exactly on one plane — two cap plates mitred at a building corner, the ordinary way to turn a
  coping — manifold3d can leave the shared face behind as a detached **flap** of four triangles,
  two facing each way, enclosing nothing. The deck 9 bake returns two, at two of its four mitres.
  Volume-over-area against the 1 µm lattice separates them with nothing to tune: 197 mm of mean
  thickness for the body against 1.8 and 12.6 **nm** for the flaps. Leaving them in is not
  cosmetic — a flap is a knife, and once the deck's parapets are climbed the membrane covers both
  its sides and `_reconcile` refuses the vertex. `metadata["flaps_dropped"]` says how many, on every body `union` returns —
  zero included, so it never has to be guarded with `in`.
- **The union is a throwaway.** `skin_over` unions the parts solely to find the outer surface
  (faces where parts touch vanish, so no skin is generated between them), then discards it.
  `parts` is never mutated and stays the substrate. Tests assert this.
- **`_owner()` maps union faces back to parts.** The union merges coplanar faces across parts, so
  a perimeter plane carries faces from several parts that are *not* interchangeable — face
  selection filters on `owner`, not on the plane.
- **The offset is solved over the whole body, then faces are selected.** Vertices on the edge of
  a selection therefore sit on the miter they would have had if the neighbours were skinned too.
  ...and where a neighbour genuinely **is** skinned, at a different allowance, the honest miter is
  onto *that* plane. `planar_offset`'s `offsets` is a per-face distance for exactly that, `None`
  everywhere else. `rules.skin_offsets` is its only caller and composes the two rules that fill it
  in — `facade_offsets`, where this skin meets **another skin** (see **Where two cladding systems
  meet**), and `reveal_faces`, where it stops against a **substrate feature** (see **The reveal**).
  It is applied per **plane**, never per face. This is still not the per-face freedom in a cladding
  mesh that was deleted in 2026-08-15's list, but the line that used to say so — *every face a skin
  covers still moves by one `distance`* — stopped being true on 2026-08-27: a reveal lining
  **covers** its cheek and stands `reveal` off it, because a rainscreen returning into an opening
  closes its cavity down to a sheet.
- **A runaway vertex is refused.** `planar_offset` places each vertex where its offset planes
  intersect; if that lands further out than the body's own diagonal, those planes are effectively
  parallel and the intersection means nothing. It raises, naming the vertex. Not a tolerance to
  tune — it says the result is not a skin of this mesh. The cause is always a degenerate sliver,
  in practice a fragment a boolean left detached: the residual stays clean (the hard constraints
  *are* satisfied), so nothing else notices. `metadata["max_displacement"]` reports the worst.
  It is now a backstop rather than the front line — a fold is caught first, structurally, by the
  rule below.
- **At a knife, a vertex takes the covered side's plane.** Where two bodies meet exactly on one
  plane with both sides exposed, the substrate has no thickness and the two offset surfaces part
  by twice the distance. A skin is on one side of that, so `_knife_side` reads the far face's
  plane from its mate: the vertex still **lies on** that plane, and only the direction it offsets
  is wrong. Substituting, not dropping — dropping leaves the vertex under-constrained, and it
  misses the vertices where only the far face is incident, which is exactly where the defect was.
  Which side is decided per **body**: a skin is on the far side only if it dresses nothing of the
  body that face belongs to. Per face says the wrong thing whenever one skin covers both sides,
  which is ordinary — the membrane runs over the roof taper *and* laps down the parapet's inner
  face, and a per-face reading pushed it 8 mm into the parapet (`clearance 7.8808 → 0.2732 mm`,
  10 crossings). This runs before the fold test, so a knife it resolves never reaches
  `_reconcile`: the cladding's folds went 4 → 2 on the live bake and the membrane's are unmoved.
  Built 2026-08-25 as Duncan's *"cause 2"*.
- **A fold is reconciled against what the skin covers, or refused.** Where the surface turns back
  on itself a vertex lies on two planes facing opposite ways, and no offset exists for it: it
  would have to move `distance` both ways at once. `_reconcile` re-reads that vertex's planes
  from the **covered** faces alone — the ones `keep` selected plus the faces a lap reaches,
  which is
  why `skin_over` evaluates its predicates *before* the solve and passes the mask down. If the
  contradiction survives among those, it raises naming the vertex and the two normals. Applies at
  contradictory vertices and nowhere else, so no model that solves today changes by a bit; a
  hash of the rig and both parapet exports pins that. The reconciled vertices are reported in
  `metadata["folds"]` and printed by `build.py`, because a constraint the solve deliberately
  dropped must not be silent. Consequence, accepted by Duncan 2026-08-16: a degenerate sliver
  **no skin covers** is now tolerated rather than refused.
- **A horizontal edge whose two ends must rise by different amounts is not held level.** The
  solve keeps a substrate-horizontal edge horizontal by tying its endpoints' heights, and those
  ties **chain**: three vertices on two horizontal edges come out at one height, which is right,
  because each edge on its own must stay level. The chain is what needed the rule. Where an
  upward face and a downward face lie on **one level with no thickness between them**, the two
  offset surfaces part by twice the distance, and a run of horizontal edges leading from one
  sheet to the other then demands `+distance` and `-distance` of a single connected set of
  heights. Nothing satisfies that, and least-squares does not report it — it splits the
  difference and spreads the error over the whole body. Measured on the whole-building bake at
  `z = 6.75`, where the L4 lift's exposed top ring meets the L6 lift oversailing it: **5.15 mm**
  of residual on the membrane, 66.5 on the cladding, 96.6 on the masonry, and the membrane then
  crashed in `_tiling` naming the symptom rather than the cause. Refusing the tie refuses a claim
  that was never true, so nothing else moves — each end is still held by its own level plane, and
  it is the edge between them that is no longer level, which is what a tear *is*. The test is on
  the **rise**, not on the fold: two tops at one level agree and stay tied however folded the
  surface around them is, which is why all four substrates that solved before it are
  bit-identical with it in place. Reported in `metadata["torn"]` and printed, for the same reason
  folds are.
  The one shape the rise cannot see is a vertex the skin does not reach at all — `_reconcile`
  reads a fold's planes from the covered faces and there may be none — which demands nothing and
  so conducts the chain straight through. So a vertex that is **adrift** and has horizontal edges
  of two different sheets meeting at it is the two sheets' only join, and it is not one the skin
  has: those edges go too. Both pinch points at `z = 6.75` are that vertex for the membrane.
  All three earlier bakes carry an adrift fold with level edges on it — `v9`, `v33`/`v97` and
  `v49`, each at a roof layer's end knifing into a parapet — and every one of those has a
  **single** sheet on it, a soffit, so the join is not posed and the edges still tie.
- **A tiling the offset turned inside out is tiled again.** `planar_offset` moves vertices and
  keeps the union's triangulation, and manifold3d tiles a face with a hole cut in it by fanning
  across the hole. A hole corner that starts closer to one of those diagonals than `distance`
  crosses it when it moves, and its triangle comes out **inside out**, covering a sliver of the
  hole that the offset never placed. The outline and the holes are offset correctly and an
  inversion moves no boundary edge, so `_tiling` re-tiles the patch from its own loops.
  Detection is exact and wants no threshold — the body's own normal says which way each face is
  meant to face — and it applies to a patch that inverted and **nowhere else**, so nothing that
  tiles correctly changes by a bit. Measured: two faces on one substrate of the three.
  `_retiled` checks the tiled area against the area its loops enclose and raises if they
  disagree, the same check the ear clipper makes, because an outline that crossed itself would
  otherwise tile to well-formed triangles covering the wrong region.
- **Vertical/horizontal exact, sloped absorbs the error.** A sloped top over a concave plan
  over-determines the offset. `planar_offset` splits the plane equations into hard (|n_z| ≈ 0 or
  ≈ 1) and least-squares (sloped), plus hard equations keeping substrate-horizontal edges
  horizontal, and solves one KKT system over all vertex displacements. The test is on `|n_z|`,
  **not** axis-alignment: a wall at any plan angle must still come out exact.

## Parameters

`skin-parameters.yaml` holds every tunable number: `classify`'s two thresholds, `fall`, `reveal`,
`fascia` and the skin distances. `skinning/skin/parameters.py` is the **only** module that imports `yaml` or
`jsonschema`, and nothing else takes a path — the core takes a params *dict*. That is the
student-house seam exactly: `skin_pipeline.run(manifest, props, topo)` takes plain data and its
sub-modules read `topo["cladding"]["allowance"]` without parsing anything. Keep it that way, or
integration means writing an adapter.

Three rules carried over from student-house `bim/phase1/parameters.py`:

- **STRICT-COMPLETE.** The file specifies *every* knob. No built-in defaults, no partial overlay
  — a hidden default is what masks a bug. `substrate.classify` therefore **requires** `margin`
  and `aspect`, `_skin_from` uses no `.get`, and `Faces` has no default classifier: `Faces.roles`
  raises if none was passed. Do not "fix" any of those by restoring a default.
- **Schema does per-field, Python does cross-field.** Types, ranges, `required` and
  `additionalProperties: false` are in the JSON Schema. What a schema cannot express stays in
  Python: `parameters.check_seeds` (non-degenerate distances) and `rules.check_skins`'s join —
  which rule set a skin names, whether that rule set takes a `select` value and whether the file
  gave it one, and whether a skin that laps has a direction to lap in.
- **Fail at the seam, addressed.** Every raise names the field to edit, not the geometry that
  consumed it.

`parameters.check_seeds` enforces the **non-degenerate seed** rule: no two distances equal, none
an integer multiple of another. A zero distance is exempt, whichever of the three it is — it
means that feature is off, and zero is an integer multiple of everything. (This said "a zero
`out`" until 2026-08-26; the loop never distinguished the three, and `Masonry.drop` is authored
`0.0` beside `Cladding.out`.) The top-level **`reveal` is a seed and is read**, because it is a
distance between two surfaces exactly as a skin distance is; `base` and `close` are exempt for
being a datum and a bound on a cleanup, which is a reason `reveal` cannot borrow. It cost
something to keep: Duncan asked for 16 mm on 2026-08-27, which is 2x `Membrane.distance`, and
authored **0.018** rather than move the membrane off 8 mm. **`fascia`** (2026-11-30: a wrapped cornice's
front -- the coping's downturn -- stands this off the band instead of `distance`; `rules.fascia_faces`)
is a seed on the same terms; the rig carries 0.013, the student-house builds at 0.010. It is a named function the caller opts into, not part of
`validate`, because it is a discipline for a test rig rather than a code requirement.

Blender's python needs neither PyYAML nor jsonschema: `blender/display.py` imports only `bpy`,
`json` and `pathlib`, and never touches `skinning/skin/`.

**On migration** the host installs `skinning` (`pip install git+ssh://git@github.com/SnowyEgret/skin-test`,
or a path, or a submodule on `sys.path` — the wheel is the same either way) and imports
`skinning.rules` and `skinning.pipeline`. Then the `classify` / `fall` / `reveal` / `fascia` / `skins` block moves into
`student-house-parameters.yaml` under a `skin:` key, its schema is pasted into that repo's
schema, and the caller passes `topo["skin"]` where `build.py` passes `load_validated()` into
`pipeline.run`. What the host has to supply besides the numbers is what `build.stamped` supplies
here: a `roof_zone` on every roof part and a `facade` material on every wall — one read of the IFC
each, where this rig reads an `o` name. Without them `check_roofs` and `check_cladding` refuse the
substrate, which is the intended failure: a membrane per roof needs the roofs named.
`skinning/skin/parameters.py` is then dead code there and should be deleted rather than ported — the
student-house already owns the read, via `topology_yaml.load` → `parameters.load_merged`.

## Adding a skin

A skin is an entry in `skins:` in `skin-parameters.yaml` plus a rule set in `RULES` in
`skinning/rules.py`, not a new code path. `rules.check_skins()` joins them by `rules:`, and raises if
either side names something the other does not — a skin with no rules cannot be built, and a rule
set no skin names would sit there looking maintained while emitting nothing.

```yaml
# skin-parameters.yaml — the numbers
- name: ...        # what the OBJ and the manifest entry are called
  rules: ...       # the rule set in RULES these numbers are built with
  select: v | '*' | null   # which instance of it: a tag value, one per value
                           # the substrate carries, or none
  distance: m
  drop: m          # a lap that hangs below its arris; 0.0 switches that way off
  out: m           # a lap that rises or runs sideways; 0.0 switches that way off
  base: m | null   # trim: cut here and keep what is above; null for none
  close: m         # widest tear `clean` may gusset; 0.0 switches that off
  display: solid | wire
```

```python
# rules.py RULES — the predicates, keyed by rule-set name
"...": {"keep": fn, "lap": fn | None, "select": METADATA_KEY | None}
```

**One rule set can be several skins**, which is what `select` is for and the one thing here that
is not a knob. A rule set that declares a `select` key is instantiated per *value* of it, and the
parameter file says which: a value binds one instance (`select: brick`), and `'*'` fans the rule
set out over the substrate — one skin per value it carries, named `<name>-<value>`. The membrane
fans out over `roof_zone` and the masonry binds a `facade` material, because those are two
different situations:

* **one system on several roofs** is one entry. Three membranes at 8/62/205 mm would collide in
  `check_seeds` as equal seeds, and rightly — nothing distinguishes them but where they are. So the
  numbers are authored once and the substrate says how many skins that is: `Membrane-Deck9`,
  `-Unit8` and `-Headhouse` on the whole building, `Membrane-Rig` on the rig, and a roof that
  arrives later needs no edit here at all.
* **two systems** are two entries, because they are two allowances: `Masonry-Brick` at 0.150 and
  `Masonry-Firewall` at 0.161. A roof that wanted its own build-up would become an entry the same
  way.

The consequence is that the number of skins is a property of the **substrate**, not of the file,
so `skins()` takes the `Faces` view as well as the numbers and `pipeline.run` calls it after
`prepare`. The parameter-file checks all still run *before* any geometry — that is
`rules.check_skins(params)`, which `run` calls first for the reason it always did: `prepare`
re-stamps `metadata["object"]` on the caller's parts, and a file that fails the join should not
have mutated a substrate on its way to raising.

`drop` and `out` are the two directions a lap can take, and a skin with both zero would stop dead
on every arris it reaches — `check_skins()` raises. Either alone is fine: the cladding has no
upstand and never did. A rule set may instead say **`"lap": None`** — a skin that genuinely stops
where it ends, which is the masonry, abstracted as a surface until its thickness is drawn.
`skins()` then leaves `drop` and `out` unread and both are authored zero, so the raise above
applies only to a skin that laps at all. `base` pairs with no rule — it is a datum rather than a face selection — and `null`
is **not** `0.0`: zero is a real height to cut at, where a zero `drop` or `out` is that direction
switched off. It is also not a seed, so `check_seeds` ignores it. Nor is `close`, which bounds a
cleanup rather than any surface — see **Cleaning a mesh**.

`reveal` is deliberately **not** in this list: it is one top-level number, not a per-skin knob, and
a new skin gets it or not from what it clads rather than from what it authors — see **The reveal**.
The rules take `(Faces, fall)`, plus the `select` value where they declare one; `skins()` binds
`fall` from the file and the value positionally, so what `skinning/skin/` receives still has the
`Faces -> bool[nfaces]` signature it expects. A built spec is *exactly*
`skin_over`'s argument list plus `name`, `display` and `close` — the last two are read by
`build()` and never reach the offset: one says how Blender shows the skin, the other how wide a
tear `skinning/skin/clean.py` may gusset.

**The expensive derivations are memoised on the `Faces` they were read from** — `wall_faces`,
`_rules` and `_opening`, through `rules._derived`, each returned as a copy so a caller writing into
a mask cannot corrupt what the next one reads. It is a performance property and not a semantic one:
every skin's `facade_offsets` evaluates every *other* skin's `keep`, so six skins asked for those
three about thirty times each and the whole-building bake took 2m14s against 41s for the three
skins it replaced. With the memo it is 55.8s, and the printed report and every OBJ are identical
with it and without it on all five substrates. The scope is one `Faces`, which is built after
`group_cornices` and `group_caps` have re-stamped the parts: a caller that re-stamps metadata needs
a new `Faces`, which was already true of `Faces.roles`.

`keep` and `lap` are predicates `Faces -> bool[nfaces]` over the union's faces. `Faces` (in
`skinning/skin/offset.py`) carries `body`, `parts`, `owner`, `normals`, `centres`, plus `roles` (WALL/ROOF
per part), `of_role(role)` and `touching(mask)`. Predicates get the whole thing because rules that
read the substrate need to ask what a face *adjoins*, not just where it sits. Compose `_upward`,
`wall_faces` and `_rules` rather than writing new plane tests. `keep` selects what the surface
**covers**; `lap` selects what it may **continue onto**. Only `keep` takes the `select` value: what
a skin may lap *onto* is a fact about the receiving face rather than about which instance is
lapping, and the membrane's laps came out bit-identical per zone with the candidate set left whole.

A skin whose `keep` selects nothing on the substrate being built is **skipped and named**, not
built — see `pipeline.covered`. So a rule set may legitimately describe a condition only some
substrates pose, which is what lets both masonries live in the one parameter file the rig and every
bake share: the rig has no cornice and skips both, the deck bakes pose the firewall's, and the unit8
bake the brick.

## The lap: one rule, not a skirt and a flange

Duncan, 2026-08-20: *"When membrane meets an exterior vertical surface it never terminates at that
edge. It always flanges onto the vertical face. It can flange up, down, horizontally, or around a
corner."* He was right, and `_hem` / `_turn_out` / `turn_down` / `turn_out` are gone. Where a
covered face meets a face the skin does not cover, the skin turns and laps across the face
beyond, and everything else follows from geometry:

- **Direction** — `_across`: in the receiving face's plane, perpendicular to the arris, pointing
  into that face, read off the receiving triangle's own third vertex. A skirt goes down because
  the wall is below the coping's arris; an upstand goes up because the wall is above the roof's;
  a collar runs sideways because the face it turns onto lies to the side. A centroid will not do
  — a receiving plane very often has surface on *both* sides of an arris.
- **Level, and only level, is snapped.** A lap springing off a *sloped* arris — a cap plate laid
  to fall — comes out perpendicular to it and so tilted by the fall, and a 205 mm upstand means a
  height, measured vertically. So a lap that mostly rises or falls is made exactly vertical and
  one that mostly runs sideways exactly horizontal, the same priority the solver gives level
  planes. Nothing else is snapped: a wall at any plan angle laps along its own direction. This
  replaces `_turn_out`'s dominant-axis snap, which was needed only because it extruded along the
  *departing* panel's normal.
- **Distance** follows the direction. Down is a drip (`drop`); up or sideways is an upstand
  (`out`). There is nothing left to elect.
- **Datum** is the one thing that did **not** unify, and it is deliberate. A drip is measured on
  the **substrate**, from the arris itself mitered onto the offset planes of every skinned
  vertical face at that vertex; an upstand is measured from the **skin's own edge**. That is how a
  drip is set out from the edge of the coping it drips off and an upstand from the finished
  surface it rises out of, and it is why two distances are still authored. Tests pin both.
- **Which faces get one** — `_receivers`: `lap`-allowed, uncovered, and **adjacent to a covered
  face**. That adjacency is what bounds a lap to the faces it actually reaches, and it is what
  now stops the old plane-following bug structurally. A building shares a plane right up a stack —
  a parapet's outer face is the very plane its wall's is, a storey higher — and matching on the
  plane once turned the membrane's parapet skirt out into thin air 1.5 m above the roof. The lift
  above is simply not a candidate. `_meets_region` is retired with the mechanism that needed it.
- **A knife is refused.** Where a candidate is coplanar with and opposed to something the skin
  already claims, the shared vertex has no offset at all. A covered face outranks a lap; between
  two candidates the lap takes the **concave** arris and stops at the convex one, because an
  internal corner is where the surface must be continuous while at an external one the two offset
  surfaces have already parted by twice the distance. The scupper poses both — its drip is exactly
  as wide as its slot.
- **Chained and mitered within each receiving plane.** A run that changes direction along one face
  closes at the turn; the miter is the intersection of the two outer lines. Across planes there is
  nothing to miter — two outer lines on different faces do not meet, and asking anyway gets a
  least-squares answer from out in space, which threw a 400 mm triangle across the scupper's
  mouth. Two drips at a wall corner need no miter: `drip_at` already solves their shared arris on
  both planes at once.

**A lap is cut to the face it lands on** — `_room` marches along the lap direction over the
coplanar triangles and shortens it, or drops it where there is no room. Marching rather than
testing the far end, because a union triangulates a wall and a lap commonly crosses several of its
triangles: a 62 mm drip off a 34 mm cap plate must still run its full depth down the parapet's
coplanar face below. Without it, covering the scupper cheeks sent a 205 mm upstand onto a 34 mm
reveal, 120 mm above the wall and through the cladding's coping.

Each step of that march reads **every** coplanar triangle holding the probe, not the first one
found. A lap starts on an arris, so the probe sits on a shared edge or a shared corner every
single time, and a triangle that merely *corners* on it exits at once and reports no room at all.
Reading the first in index order made the answer depend on how manifold3d happened to triangulate
the face, which is mirrored by nothing: the scupper's two sides are one detail mirrored, and the
march ran the full 205 mm off the cornice's north end and stopped dead at its south end. Do not
put the `next(...)` back.

**A continuation runs only where the whole of it lands on substrate**, and never onto a knife — `_knifed`
is shared by the seam receivers and by the faces a continuation may fold onto, because being a
knife is a property of the face and not of how the lap arrived at it. Filtering only the receivers
put two 205 mm panels across the mouth of the scupper, on the roof taper's end face.

**A lap does not stop where the face it laps onto stops.** At the free end of a run it asks what
the substrate presents there, and there are four answers: *the same plane carries on* (an in-line
butt — the lap runs on), *another face meets it at an arris* (the lap folds round the corner, its
direction the departing face's normal signed by whether that arris is convex or concave), *the
boundary of the face it is lapping onto turns* (the band turns with it and runs on along that
boundary, staying on the face it already laps — the skirt turning down each side of the scupper),
or *nothing* (it ends — Duncan's stop condition).

**A band that turns keeps its own pricing** (Duncan, 2026-08-25, choosing this over authoring the
cladding an `out`). The turn reaches an arris the seam loop declined to lap along, because the
direction that arris leaves in is switched off for this skin; a band already running does not stop
there. So it is priced by the band it continues and measured from that band's datum, not re-priced
by the direction it now runs in — which is why the skirt turns down the scupper's reveal at
`drop`, on a skin whose `out` is `0.0`. It revises Duncan's own *"down is a drip, up or sideways
is an upstand"*: that prices a lap which **starts**, and is the wrong question about one that
merely turns a corner.

**A turn only closes a gap that is open.** The band runs from the skin's own edge to `drop` past
the substrate arris, so it exists only where that arris lies **ahead** of the edge along the turn.
This is what tells the scupper from a wall standing out of the face a drip runs along — locally
the two arrises are indistinguishable, a covered face meeting the receiving plane at right angles
at the free end of a run. At the scupper the lined cheek faces back along the turn, the skin's
edge is 85 mm on the far side of the arris, and the band spans 115 mm. At `Headhouse-E`'s foot the
covered facade faces along it, the skin already stands 85 mm out that way, the outer line falls
behind the edge it would spring from, and no band is placed. Both wall ends of the live bake are
the second case, and the attempt this replaced put a band 30 mm off the substrate at each of them.
Where `drop` is the longer of the two the band is exactly the difference — the part of the drip
the skin does not already cover.

The test is on the **datum**, so it bites on a band measured on the substrate and nowhere else: a
band measured from the skin's own edge has no gap to close and its width is `want` whatever the
arris does. Every turn on all three substrates today is a drip, so what a turning *upstand* should
be refused at is undecided rather than settled — a skin of `drop: 0.0, out: 0.03` turns at both
wall ends with no discrimination at all.

**A turned band runs to the end of the arris**, past the corner where the *receiving* face itself
stops. At the scupper that corner is the knife: the parapet's inner face is buried by the roof
taper's end below `z = 14.5036`, while the cheek the band is flashing carries on 8.6 mm lower to
the sill. The band follows the covered face, because it is that face's flashing — Duncan,
2026-08-26: *"E84, 86 should be 5 mm lower, even with E70, 71."* It is not lapping onto the knife:
it stays on its own receiving plane, and `_knife_side` has already put those vertices on the
covered side of it. The guard is that the seam must lie on the band's own offset plane at both
ends — the test the fold already makes — plus two bounds: **only a band that has itself turned**
(otherwise it reaches for an arris at the free end of every drip), and **the seam must be
crossways to the band** (an arris running along the lap direction is the band's own outer edge).
`_room` is not asked and cannot be: the receiving face is by definition absent past its own
corner, so asking would refuse every continuation this exists for.

**The turn's own room is asked at the end it arrives from**, not at both ends the way a lap that
starts is, and that is a weaker guard rather than a different one. A turned band follows the
boundary of the face it laps onto, so `_room` at its far end answers *"the face corners here"* with
the same zero it uses for *"the face runs out here"*; nothing in the code separates them, so the
far end goes unguarded and a receiving face that genuinely stopped short there would take a band
hanging over nothing. No substrate here does. Measured at the scupper: the far end reads no room,
because the roof falls away under it — 1.29 mm over the 30 mm lap, which is the case this allows.

**A run-on runs `out`.** It runs sideways, along the surface, so it is an upstand and never a
drip — `drop` is for a lap that hangs *below its arris*, which a run-on never does. It used to be
priced by `reach`, which answers "which way does this lap leave its arris" and is the wrong
question about the direction of a *run*: a seam raking down a coping laid to fall then read as a
drip at one end and an upstand at the other, purely because the two ends face opposite ways along
the same fall, and one straight arris ran on 62 mm one way and 205 mm the other. A skin whose
`out` is zero has nowhere to run on.

**The fold's probe starts on the arris.** The seam it springs from lies on the offset of the face
the lap is *leaving* as well as of the face it is turning onto, so it sits `distance` off the
arris along the fold direction — past it at a concave corner, which is harmless, and short of it
at a convex one, where the march starts out over the void beyond the corner and reports no room at
all. Until that was fixed no fold was ever placed at a convex corner, which is why the Unit8
coping's upstand stopped dead at the building corner instead of wrapping onto `Headhouse-N`.

Two guards on all of it, both learned the hard way:

- A run is only free at its end if **nothing else turns the same way there**. Two drips meeting at
  a building corner are one band turning through 90°, and treating either as free folded it onto
  the other and left a hole where the drip had been. An upstand meeting a drip at the same vertex
  is different — they turn opposite ways and the corner between them is genuinely open, which is
  the whole of the north junction.
- A continuation runs **only where the whole of it lands on substrate**. There is no cutting here,
  only whole quads, so a lap that would overhang is not placed at all. The scupper is why: the
  parapet's inner face meets the cheek 8.6 mm above the sill, and a 62 mm drip run on down from
  there goes straight into the parapet.

`_trim_below` (`base`) runs **after** the laps, so it means "no part of this skin goes below the
datum" rather than "the offset stops there". It is a **cut**, not a clamp: triangles straddling
the plane are re-cut against it and everything above keeps the plane the solve gave it. Pushing
the low vertices up instead would look identical in outline while tilting the bottom of every
sloped panel off its offset plane — and the residual is computed before the trim, so nothing
would report it. Crossings are cached per edge so the two triangles sharing one get the same
vertex and the cut does not crack.

**A cornice joins the wall it projects from.** `rules.group_cornices` runs before
`group_caps` — which classifies every element up front and would raise on a lone cornice first.
It cannot ask a part's role and does not need to: **a body is a cornice of one it touches when it
sits within that body's height, is strictly shorter than it, lies wholly outside its plan
footprint, and projects less far than that body is thick.** The last two conditions do the work.
`Cornice-Unit8-E` reads `ROOF` at horizontality 0.704 and the 400 mm scupper drip reads 0.533 —
dead on the halfway mark, where `classify` refuses and the build stops. A cap plate is held off by
resting *on* the top rather than standing proud of the face; a neighbouring parapet butting a
taller wall is inside its height, shorter than it and outside its footprint, and is held off only
by the thickness test — it stands metres proud of a 420 mm wall. Nothing is authored: the wall's
own thickness is the measure, the same move `_next_lift` makes.

**Where several bodies qualify, the one backing most of the cornice's run wins**, height breaking
a tie in that. A band runs along the face it hangs on and past the returns at each end, so at a
building corner it stands proud of three walls at once: `Cornice-Deck9-N` runs 12.4 m across an
11.6 m parapet and over the 380 and 420 mm ends of the two returning at each end. All three are
the same 1856 mm tall, so the height that used to decide could not tell them apart and took
whichever came first in the file — and the union of that 380 mm return with a band four times its
own length classifies `ROOF` at horizontality 0.235, which stopped the build in `group_caps`
before a skin was tried. Overlap says what *hangs on* means, and it is measured across the run —
the plan axis the band is not projecting on — because along the projection axis every candidate is
flush by construction.

The membrane needs nothing further — a cornice joined to a climbed parapet has its exposed top
picked up by "every upward face of a climbed wall", and the lap then hangs a drip down the face
below it, which is the scupper drip exactly. At `Cornice-Unit8-E` neither happens, because its top
is buried under the cap plate and its face is coplanar with the cap's. **The cladding stops below a cornice** rather than wrapping
it (Duncan, 2026-08-19) — `cladding_faces` excludes `tagged(CORNICE, True)`, and since the facade
face below already ends at the cornice, that exclusion is the whole of it. It is about a skin
running *into* a band from the wall face, and not about one already level with it: see **The skirt
over a cornice** below, where the coping's fascia continues down a cornice on its own plane. The coping above is a
separate face and is still claimed by both skins.

**A cornice that *finishes* a wall makes that wall's facade masonry.** `group_cornices` stamps the
**host** with `TOP_CORNICE` when the cornice's top is flush with its own — unconditionally, ahead
of the regrouping, because being a cornice is a fact about the geometry where having an element to
join is a fact about how the substrate was authored (`substrate.polyhedron` stamps no `"object"`
at all) — and `masonry_faces` is
that wall's facades — Duncan, 2026-08-26: *"A vertical exterior wall with a cornice at the top
(excludes scupper cornices) is clad with a separate skin at a seeded offset."* Height carries the
reason: a band flush with the top makes the whole face below one cladding zone, where one partway
up the face is the drip that throws a scupper's outflow clear and *interrupts* a zone rather than
ending one. The live bake poses both — `Cornice-Unit8-E` tops at 13.0766 on a parapet topping at
13.0766, `Cornice-Headhouse-E` at 14.495 on one topping at 14.718. The cornice's **run** separates
them too (full width against 600 of 4270 mm) and would do as the test; height is used because it
says why.

The masonry is the face the cornice **overhangs**, and not the wall's other exterior faces. A
corner grows a wall's end into the exterior set, but that end is the neighbouring elevation and is
clad in whatever clads that elevation — so `TOP_CORNICE` holds the *direction* the band stands
proud in and `masonry_faces` tests the half-space `n · outward > 0`. A half-space rather than an
axis match, so a wall at a plan angle still reads. A wall corniced on **two** faces is two masonry
elevations and one direction cannot name both, so `group_cornices` raises rather than keeping
whichever came last.

That face is then **grown along the surface**, contiguously, the same move `_opening` makes for a
cheek — because a wall is built in lifts and a cornice only touches the topmost one. The host body
alone is the parapet, and the panel below it on the same facade plane would stay rainscreen: not
merely an under-claim, it **breaks the build**, because one plane would then be asked to move
0.085 and 0.150 at the same vertex. Contiguity is the bound, as it is for the cheeks; where a
substrate really does put two systems contiguous and coplanar the growth over-claims, and
`check_cladding` is what notices, the grown set then spanning two `FACADE` materials.

**Where two cladding systems meet, each mitres onto the plane of whichever system dresses the
facade it ends against** — `rules.facade_offsets`, and Duncan demonstrated both halves by moving
two edges on 2026-08-26. One rule covers them:

- **a neighbour no further out than me: mitre onto its surface.** The masonry at 150 mm meets the
  rainscreen at 85 mm, runs through the corner, and its end lands in the rainscreen's plane at
  `y = 2.430 − 0.085`. The brick's end is exposed there, flush with the metal beside it.
- **a neighbour standing further out than me: stop at the substrate.** The rainscreen does not
  mitre onto the masonry's face at all — it dies on the wall behind it at `x = 0`, the back of the
  cavity. That is the offset-**zero** case, and it is what "the outer system owns the corner"
  means in arithmetic.

**Two neighbours cannot both name one plane.** The mitre is collected per plane before anything is
written and raises where two sibling skins disagree about it — the shape `skin_offsets` already had
for the reveal and the flush stop. It assigned as it went until 2026-08-28, so the last skin in the
list won and nothing said so: tolerable while there were two siblings and one of them clad no
facade, and not with five, two of them masonries at 0.150 and 0.161. No substrate here poses it, so
the guard is structural rather than measured. Found on review.

Two things it has to get right, both found by running it. **A skin that clads no facade takes no
facade miter** — the membrane covers roofs, interior faces, copings and cheeks and never an
exterior facade, so every plane it touches still moves by its own 8 mm. And **the decision is per
plane, not per face, over everything the skin does not itself cover**: at the corner the
`y = 2.430` plane carries the parapet's end, the wall beside it and the cornice's own end, and the
cornice is clad by nobody. One plane cannot move two distances at one vertex — `_vertex_planes`
raises on exactly that — and it should not want to. A plane carrying **both** a neighbour's face
and one of this skin's own still splits and still raises: a face a skin covers moves by that
skin's distance by definition, so the two readings are not reconcilable, and two systems finishing
one surface wants a decision rather than a default. The growth above is what keeps the one
substrate that would otherwise pose it — a wall in lifts under one cornice — from doing so.

Per plane means the **whole** plane, not the neighbour's facade faces on it. The neighbour's
facades are what *identify* the plane; every face on it then moves the same way, because a plane
is one surface to the solve. A face that is on the plane and is nobody's facade cannot be left at
`mine` beside one that miters: `Roof_Deck9_CLT`'s end lies in the court elevation at `x = 8.5`
between two rainscreen-clad walls, and leaving it out asked that plane for 0.085 and 0.150 at
once, at the vertex it shares with the parapet above it. Faces this skin covers stay excluded,
which is the split described above and still raises.

So the masonry comes out as one panel, `x = −0.150`, `y 2.345…11.385`, `z 12.200…12.9886` — its
top stopping `reveal` under the cornice soffit at 13.0066 rather than `distance` under it, which
is **The reveal** below and is what moved this figure off 12.8566 on 2026-08-27. The two
systems stand the masonry's own allowance apart at the corner, and that 150 mm is left open on
purpose: masonry is thick where a rainscreen is thin enough to abstract as a surface, and the
brick will be extruded back towards the wall over a cavity, its ends exposed at both corners
(Duncan, 2026-08-26). The thickness gets drawn when window openings are punched.

## The reveal

A cladding skin stands `distance` off the wall it clads and **`reveal`** off a substrate feature
it *dies against* rather than covers. One authored number, top-level beside `fall` rather than
per skin, because it is a property of how a cladding system meets a substrate feature and not of
any one system — and because two skins each authoring it would collide in `check_seeds` as equal
seeds. `rules.reveal_faces` names the faces, `rules.skin_offsets` applies it. Duncan, 2026-08-27:
*"The top of the masonry cladding should be offset by this value under a cornice. The cladding
should be offset from bottom, and sides of the two scuppers by this value."*

Two sets, and they are one thing said of two features:

- **a cornice's soffit and its ends**, where this skin reaches them. The masonry stops 18 mm
  under the band that finishes its wall instead of 150 mm under it, and the hole the rainscreen
  leaves round a scupper holds 18 mm off the drip cornice below and beside it.
- **the cheeks of an opening this skin lines.** These it *covers*, and this is the one place a
  covered face moves by something other than `distance` — see the offset invariant above.

**Never an upward face**, and that exclusion carries the second half of Duncan's sentence —
*"maintain its original offset from the top of the scuppers"*. Read in elevation, the hole a
scupper leaves in the cladding is bounded by the cornice's soffit below, the cornice's ends and
the reveal's cheeks at the sides, and the **sill plane** above; neither slot here has a head at
all, because the cap plate is split in two and the mouth runs open to the coping. The sill is the
roof running out through the outlet: at `v93 [8.5, 4.985, 14.495]` the headhouse taper lands on
the sill plane exactly, so holding the cladding `reveal` off it asks one continuous surface to be
18 mm and 85 mm from the skin at one vertex. Measured by doing it: **68.703 mm** of slope
absorption — a max, so it pinned `slope_deviation` at a floor it could not fall below — and the
turn-down band crossing the membrane over the roof by 0.1 mm. A wall cornice's top is excluded by
the same clause and for the same kind of reason: it is flush with the coping.

**Only a skin that clads a facade takes a reveal**, which is the gate `facade_offsets` already
uses. It is what keeps the **membrane** out: it lines the same cheeks and dies against the same
cornices, at its own 8 mm, and it should — a reveal is where a cladding system stops, not where
the waterproofing does. Measured: the two skins sit exactly `reveal - 0.008` apart at every lined
cheek.

**Applied per plane, and only where the plane carries no face this skin covers that is not itself
a reveal face.** A scupper cornice's ends carry nothing but the cornice, so the whole plane is
reveal. A **wall** cornice's ends are not like that — a band runs past the returns at each end, so
its end lies in the neighbouring elevation, and `Cornice-Deck9-N` puts one on the `x = 8.5` court
plane, which carries 21 faces of which 15 are the cladding's own. Taking it raised at
`v90 [8.5, 4.785, 14.503618]`, rightly; `facade_offsets` keeps those planes, because there the
cornice's end is one face on an elevation this skin clads and the elevation owns the plane. A
cheek passes the test on its own, being covered *and* held at the reveal, so there is no special
case written for it. Where the two rules want one plane, `skin_offsets` **raises** rather than
picking — no substrate here poses it.

`_lap` takes the per-face offsets as of the same day, so every place it reasons about a named face
— `drip_at`'s miter, the fold's receiving level, the fold probe's step back onto the arris, the
turned band's level — reads that face's own rather than the skin's scalar. It moved no geometry
when it landed, bit-identical on all four substrates run both ways; it is the backstop that makes
widening `cladding_laps` a question about what the cladding should do rather than about what the
machinery can express.

What the cornice does **not** say is *which* masonry. Brick on a street front and block on a
firewall are two allowances and therefore two skins, and which one a wall takes is a material —
authored on the part like every other cladding system, never derived. The whole-building bake poses
both, so since 2026-08-28 `masonry_faces` takes a `system` and there are two skins:
`Masonry-Brick` at 0.150 on the street front (`Parapet-Unit8-E`, `Cornice-Unit8-E`) and
`Masonry-Firewall` at 0.161 on the mitoyen elevation (`Parapet-Deck9-N`, `Cornice-Deck9-N`). The
firewall's block is drawn 0.140 + a 20 mm cavity, and 0.160 is exactly 20x `Membrane.distance`,
which `check_seeds` refuses — so the cavity carries the millimetre, the way `reveal` took 0.018
over 0.016 on 2026-08-27 rather than move the membrane off 8 mm (Duncan, 2026-08-28).

**A separately-authored cap plate joins the wall it caps.** `rules.group_caps` runs before
anything reads a role, and re-stamps `metadata["object"]` so the plate and its parapet are one
element. The rule is derived, not a name match: **a lift that classifies `ROOF` while the element
it rests on classifies `WALL` is that wall's cap** — `_next_lift` already computes "rests on and
continues", the same relation `rise` walks. It groups the cap and **not** the parapet under it,
which is why the lift's own classification is the test: a parapet reads `WALL` alone and stays
separate. Do not extend it to merge a whole stack into one element. That would read `WALL` too
and would break something else — the climb-or-flange election is per wall, so a wall merged with
its parapet has the membrane climb its full height instead of stopping at the parapet the roof
runs into. It is inert on a bake whose plates already sit inside their parapet objects, and
idempotent.

**A plate two walls both continue goes to the one backing most of it in plan.** At a building
corner a plate rests on the wall it runs along *and* in a rebate at the head of the return it
crosses, flush with both faces of each, so `_next_lift` accepts it for both and the claim is
genuinely contested: `CapPlate-Deck9-S2` is 380 mm of a 4510 mm run over `Parapet-Deck9-W`, and
1.025 m² against 0.094 m² decides it. Assigning inside the loop kept whichever element came last
in the file, which is not a property of the geometry at all — and the plate it handed to the
return took that wall's element to horizontality 0.204, `ROOF` by the thin-side measure and `WALL`
by area, which `Faces.roles` refuses. Contested on exactly one plate of the substrates here;
everywhere else there is a single claimant and the answer is what it always was.

## The skirt over a cornice

**Where a cornice's face continues a plane the cladding is already on, the skin runs down the band
to its bottom.** Duncan, 2026-08-27: *"In the cladding, the skirt covering a cornice should extend
to the bottom of the cornice. This rule applies only to skirts over cornices."*

It is not a skirt in `_lap`'s sense and no lap places it. `CapPlate-Deck9-N` oversails its wall and
its north face is **flush with the cornice's outer face** at `y = -0.16`, so the cladding covers the
plate's fascia and stopped dead at the arris with the cornice below — which is on that same plane
and excluded as a cornice face. So the fix is a face selection, not a distance: `cladding_faces`
grows along the surface into the cornice, the same move `masonry_faces` and `_opening` make, and the
band runs to the cornice's bottom because that is where the coplanar run ends. Nothing is authored —
Duncan's 0.184719 is `12.920719 - 12.736`, and both numbers come off the geometry. Measured: 6 faces
on each cornice-bearing substrate, the wall cornice's fascia and its two returns, and **nothing on
either scupper cornice**, which project proud of their wall and are coplanar with nothing clad.

**A skin that wraps a cornice stops flush with its underside, not `reveal` short of it** —
`rules.flush_faces`, offset **zero**, the same arithmetic as `facade_offsets`' "the outer system
owns the corner". Once the skin runs down the band it is no longer stopping *against* it, so there
is no joint to hold; a flashing ends at the arris. Without this the band overshot to `12.718`, the
reveal held below a cornice the skin had stopped stopping at. The two rules are disjoint by
**face** — `reveal_faces` excludes what `wrapped` names — and that is *not* the same as disjoint by
plane: two cornices whose soffits sit at one level, one wrapped and one not, put a face of each on
the one plane. So `skin_offsets` collects `{plane: distance}` before writing anything and raises on
a genuine conflict. Writing as it went made the second pass read the first's own value back and
raise the **facade miter** error, naming a cause that was not there. No substrate here poses it —
the three soffits are at 11.4644, 12.736 and 14.425 — so the guard is structural rather than
measured, and a test poses the condition itself. Found on review, 2026-08-27.

**Wrapping is running down the band's *face*, never covering its top**, and it is read per body.
A cornice joined to a climbed parapet has its top picked up by the membrane's "every upward face of
a climbed wall", so on a test that did not say *down* every such cornice read as wrapped and the
**membrane** set its soffit to zero — a waterproofing layer holding a cladding detail. Per body
rather than per face because a band is one thing: per face gives its fascia one answer and the
soffit sharing its bottom arris another, which is one vertex asked two things.

One consequence, and it is the design rather than a collision: the metal and the brick now meet in
the joint. On both cornice-bearing deck bakes `Cladding/Masonry separation` is **exactly `reveal`** —
the cladding's return stops flush with the soffit at `z = 13.0066` and the masonry's top stops
`reveal` under the same soffit at `12.9886`, looking straight up at it. One plane, two skins, two
answers, because they are two systems.

## Cleaning a mesh

`skinning/skin/clean.py` is `clean(mesh) -> mesh`, and that is its whole interface. The lap rule
legitimately emits **whole quads**, so where one band lies inside another on the same plane the
two overlap: the summed triangle area is not the area covered — 0.180% of the membrane on the
live bake — and the four bowtie quads left in it are what that looks like from outside. A miter
between two overlapping bands cannot un-overlap them, and two source-level attempts are measured
and rejected in NOTES, so it is resolved afterwards, plane by plane, with a 2D boolean.

The **cladding** has two bowties of its own again, and they are worth telling apart from the pair
it used to have: those came from a tiling the offset inverted and are fixed at source by
`_tiling`, above, where these are a miter doing exactly what a miter does. Where the drip's skirt
turns down the scupper, the miter between the two bands reaches 112 mm along the turn while the
first link of the turn is only 101 mm long, so the corner it computes falls past that link's far
end and the quad crosses itself. 3304 mm² on the live bake, dissolved by `clean`, after which the
summed area is exactly the area covered. This is the condition the pass exists for, not a defect
in the turn.

**Nothing in `skinning/skin/offset.py` or `RULES` knows it exists**, and it is named for a mesh rather than
for a skin because overlapping itself in a plane is a property of a mesh, not of a skin. It is
testable on a hand-made overlapping pair with no substrate at all, which is most of
`tests/test_clean.py`.

**It is not part of `skin_over`, deliberately.** The union inserts a vertex wherever two bands'
boundaries cross, so a cleaned mesh no longer satisfies *"every vertex that survived is exactly
where the offset put it"* — the `base` trim test's assertion, and the property that makes
`_trim_below` a cut rather than a clamp. `build()` therefore **measures the raw emission and
writes the cleaned mesh**: residual, clearance, folds and the separation are properties of the
offset and stay on what `skin_over` produced, and a printed line says what the clean removed.
That split is not fussiness. `clearance` samples face centroids, so re-triangulating moves the
samples: **measured 2026-08-21**, cleaning alone took the cornices cladding from 63.9999 mm to
84.1503 mm without moving any surface, purely because the centroid that found the low reading no
longer existed. A verdict that changes with the triangulation is not a verdict about the geometry
— and the low reading was real, see the `_tiling` invariant above.

That figure is **dated because it no longer reproduces**, and what replaced it makes the same
point twice over. `_tiling` fixed the inversion at source and the cheeks are now clad, so the
cladding reads the same raw and cleaned — 74.8903 mm both ways on 2026-08-26, and **17.9999 mm
both ways** since the reveal landed on 2026-08-27, the low sample having moved from the
turn-down's bottom-outer corner to the reveal lining itself. `clean` moves it not at all either
time, and the reason is the same: no pass touches the point that finds the low reading. The
**membrane** is where the split still shows: 7.8808 mm raw against 5.8793 mm cleaned, the gusset
being a chord across a fold. Re-measure before quoting any of them — this paragraph has now been
overtaken twice.

The split survives `clearance` being demoted, with one deliberate exception. Everything *printed*
stays a property of the offset and so is measured raw. The **verdict** is taken on both meshes:
it is a statement about what ships, and `clean` invents a gusset — surface that is, by this
module's own words, not the offset of anything — which would otherwise go out unexamined. They
agree on every bake today. **Both** verdicts, and that includes the cross-skin one: the pairwise
loop read the raw meshes alone until 2026-08-26, which left exactly the gap the per-skin double
check had been added to close — the membrane carries 3459 mm² of gusset on the live bake, so a
gusset reaching through another skin is reachable surface and not a hypothesis. The **separation**
stays on the raw pair, because it is a printed number. Found on review.

- **shapely (GEOS) unions, `manifold3d.triangulate` re-triangulates.** Both are declared in
  `pyproject.toml` now, along with yaml and jsonschema — the three of them were an undeclared
  dependency until 2026-08-28, arriving by way of `trimesh[easy]` and discovered by ImportError.
  Both engines were measured against the alternatives. shapely is bit-exact on every point its union preserves
  and it **keeps collinear vertices**, which `skinning/skin/export.py` keeps on purpose so a neighbouring
  facet cornering there leaves no T-junction; `manifold3d.CrossSection` moves preserved points
  ~4.7 nm and drops those vertices. `skinning/skin/clean.py` is the **only** module that imports shapely
  and it is deliberately not re-exported from `skinning/skin/__init__.py`, so `import skinning.skin`
  does not require it — the same containment `skinning/skin/parameters.py` gives yaml and jsonschema,
  and the same reason `skinning/__init__.py` re-exports nothing at all.
- **Planes are grouped either way up** — `min(|rep - row|, |rep + row|)`, and matched against the
  representatives already found rather than by equality of a rounded key, for the reason
  `_plane_ids` is. A bowtie's two halves face opposite ways, so a group keyed on `(n, d)` alone
  puts them in different groups and misses the very overlap the pass exists for.
- **Each way up is unioned separately, and overlap — not adjacency — decides what is one sheet.**
  Two coplanar sheets facing opposite ways are an ordinary condition: a knife, where a roof butts
  a wall on the wall's own plane and both sides of the contact are exposed, or simply two solids
  meeting along an edge. A bowtie's two halves, by contrast, *overlap*, and their opposed winding
  is an artefact of the self-crossing quad rather than two surfaces. So `_sheets` connects faces
  that intersect with positive **area**, gives each component the direction of the greater area in
  it, and the two directions are then unioned apart. Getting this wrong is silent and severe, and
  both wrong answers were measured: a plane-wide vote costs the substrate union its volume
  (84.294 → 104.688 m³), and a vote taken *after* the union — per region — costs two cubes meeting
  along an edge theirs (2.0 → 4.0), because `unary_union` has by then dissolved the boundary
  between the two sheets and no later vote can recover it. **Separate the ways up before the
  union, never orient after it.** Four tests pin it.
- **Every ring is oriented before triangulating** (`orient(poly, 1.0)`, exteriors CCW, holes CW,
  `allow_convex=False`). Fed shapely's raw rings, `manifold3d.triangulate` silently returns
  overlapping triangles and *more* area than it was given.
- **A whole plane is triangulated in one call** — both ways up together — so two sheets meeting
  along a line share the vertices they meet at. Re-triangulating region by region and welding
  afterwards left two non-manifold edges in the membrane. A triangle never spans the two ways up:
  they are disjoint in area, so each triangle lies inside exactly one of them.
- **The weld radius is `WELD_TOL = 1e-9`, not `PLANE_TOL`.** The only points needing a weld at all
  are the ones the union *computed*, where two planes reached one crossing through different 2D
  bases and differ in the last bits (~1e-14 m); a point the union preserved comes back
  bit-identical. At `PLANE_TOL` the radius reaches the **1 µm lattice every substrate coordinate
  is snapped to** — two neighbouring lattice points are 9.9999999925e-07 apart — so a 1 µm strip
  welds away silently and is reported as overlap that never existed.
- **Metadata keyed on an index does not survive**, because the indexing does not: `folds` is a
  list of vertex indices and `plane_ids` one id per face. Both are dropped rather than remapped,
  so a reader gets nothing instead of the wrong vertex. `build.py` prints folds off the raw skin.

`clean(mesh, dissolve=True)` runs a **second, opted-in operation** on top: it drops every vertex
that lies straight between its neighbours on every ring holding it **and that no ring turns at**.
That last clause is the whole of it, and it is asked once over the entire mesh rather than per
plane — `skinning/skin/export.py` keeps collinear vertices precisely because dropping one that a
neighbouring facet corners on leaves a T-junction, and a vertex can be straight through on one
facet and a corner on the one beside it. It is a tidy-up, so it is allowed the authored
`STRAIGHT_TOL` (1e-9 m off the line) where a derivation would not be; it changes no outline, and
the measurements say so — area equals the covered area to 0.000000 mm² on all three substrates,
with no vertex more than 2.5 nm off a plane the offset produced. That is a property it has to be
*held* to rather than one it has for free: see the ring rule below, and the test that states it. `build()` opts in: on the live
bake the membrane goes 145 → 115 triangles and 59 → 29 border edges, the cladding 142 → 86 and
56 → 44, and T-junctions fall (membrane 15 → 0, cladding 6 → 4) because a vertex no ring turns at
**is** the T-junction anchor. Measured 2026-08-26 — the first two pairs are `build.py`'s own
output, which is what opts in; `audit.py` calls `clean` with `dissolve=False` and so prints
145 → 142 and 142 → 128 for the same meshes, and is the source of the T-junction figures only.
Pass `dissolve=False` — the default — to keep every vertex.

**A ring carries no zero-length edge.** GEOS can return two consecutive coordinates a couple of
ulps apart — 1.78e-15 m on the deck bake, where several rectangles meet at one point — and those
weld to a single vertex. The edge between them moves no outline, but it makes each of the pair
read as *straight through itself*: its ring neighbour is the same point, the cross product is
exactly zero, and `dissolve` drops both, cutting the corner off. One L-shaped ring of the cladding
came back as a diagonal and the skin gained **0.910 m²** of surface the offset never placed — on
the one pass whose whole claim is that it changes no outline. So consecutive repeats are dropped
where the ring is built, before anything reads it. A test states the property on every bake.

What it does **not** do: it says nothing about two *different* planes intersecting. Closing a hole
is a wholly separate mechanism, because nothing about a hole falls out of a coplanar union — the
scupper outlet is coplanar with nothing — and it is the third operation below.

`clean(mesh, close=m)` closes a **tear**: a hole the offset could not span, gusseted shut. Off at
zero, authored per skin as `close` in the parameter file, and built 2026-08-22 on Duncan's
decision. Where the substrate has no thickness — a roof knifing into a wall on the wall's own
plane — the two offset surfaces part by twice the distance and the skin opens along the contact,
which is `_reconcile` declining to move one vertex two ways at once. A **gusset** is the one face
in a written skin that is not the offset of anything; `build.py` prints how many and how much,
for the same reason it prints folds. It bridges vertices the offset already placed, so it invents
no point — only the surface between them is new.

Three conditions, and they do different jobs:

- **flat**, to `PLANE_TOL`. A loop that does not lie in a plane offers a *choice* of filling
  surfaces, and choosing is not a cleanup's business. Not a close call: the membrane's tear is
  flat to 1.5e-15 m, and every legitimate free edge in either skin on all three substrates stands
  at least 94 mm off its own best-fit plane, because a skin's perimeter wraps a building.
- **narrow**, to the authored `close`. Deliberately **not** derived as twice the offset: the tear
  is 16 mm across in plan but 18.016 mm along its own plane, because the roof it opens on falls,
  so `2 x distance` would miss the very tear it was reasoned from. Authored at 0.025 against a
  248.268 mm narrowest-free-edge-that-must-stay-open.
- **not already covered**, which is derived and does the load-bearing safety work. The worst case
  is otherwise silent and severe: the perimeter of *any* flat sheet narrower than `close` is a
  flat narrow loop, so a 20 mm cover flashing would have its own outline "closed" and come back
  doubled — two coincident surfaces, reported as a tidy-up. A tear is by construction where the
  surface is **missing**. This is what lets the authored bound stay a bound on size rather than a
  guess about what a loop means.

The border is read as **half-edges**, in their own faces' directions, and split into connected
pieces rather than walked. Both matter. A gusset shares every border edge with the face already
on it, so it must traverse that edge the other way — which orients it off the mesh instead of off
a guess about a normal. And the membrane's tear **pinches to a point**: two triangles meeting at
one vertex of degree four, which no ring walk can turn at without guessing. `shapely.polygonize`
reads the piece as the planar graph it is and returns both regions, which is why one tear reports
as two.

The three run in the order union → dissolve → close, each reading the outline the one before left:
a gusset is fitted to the border of the *finished* surface, and a border edge a bowtie left is an
artefact rather than a tear.

`clearance` is untouched by any of this, and that is the point of where the gusset lives. A gusset
is a chord across a fold, so it does read 7.8808 → 5.8793 mm **on the written mesh** — but
`build()` measures the raw emission and writes the cleaned one, so what is reported stays a
property of the offset. Putting the gusset inside `skin_over` instead, as was costed on
2026-08-21, is what would have made `build.py`'s numbers change with it. The argument survived
`clearance` being demoted on 2026-08-25: what is *printed* is still measured on the raw emission.
The verdict is deliberately taken on **both**, because a gusset is surface the module invented and
a verdict is about what ships — see **Cleaning a mesh**.

## Classifying parts

`substrate.classify(part, margin, aspect)` returns `WALL` or `ROOF` **from geometry alone** — no
IFC, no part indices — so the rules survive a substrate with hundreds of parts. The two thresholds
are authored (`classify` in the parameter file) and **required**; `rules.classifier(params)` binds
them once and the bound callable is what `Faces` and `skin_over` are handed. It is deliberately not
derived from bounds: an axis-aligned box around a wall running diagonally in plan inflates both
horizontal extents until the height is the smallest of the three, and the wall reads as a slab.
Two independent measures must agree instead:

- `horizontality(part)` — area-weighted `|n_z|`; 0 for a pure wall, 1 for a pure slab
- the thinnest side of the **oriented** bounding box: a slab is thin vertically, a wall is thin
  horizontally

Disagreement, a horizontality near the halfway mark, or a block-like part with no clear thin
direction all raise `AmbiguousPart` with the numbers. **Do not add a fallback that picks a
side.** A misclassified part skins silently and wrongly somewhere inside a large model, which is
precisely the failure the loud version exists to prevent.

`Faces.roles` caches the per-part result for the substrate being skinned, so a predicate reads
the classification of the parts actually passed to `skin_over` rather than of a module-level
default. It calls the classifier `Faces` was constructed with, and raises if there is none —
there is deliberately no fallback pair of thresholds.

## The face rules

`skinning/rules.py` holds them; `skinning/skin/` never learns what a wall or a membrane is, and that is what keeps
them out of it rather than any shortage of room. They are derived, not
listed — there are no plane coordinates and no part indices in them:

- **exterior / interior** — a wall's top falls toward its interior, so the face under the high
  edge is the facade and the one under the low edge is the interior (`rise` + `wall_faces`).
  `uphill` takes the **element**, `Faces.elements` — every body of one wall — not a single part.
  A baked wall arrives as an inner leaf, an outer leaf and a cap plate; the leaves are
  flat-topped boxes and only the cap is sloped, so a per-body reading raises on two thirds of a
  wall that plainly has a high side. A flat face contributes `(0, 0)` to the area-weighted sum,
  so hidden leaf tops dilute the magnitude and never the direction — even where, as on a real
  parapet, they match the cap in area. Which faces then get classified is decided per **element**
  too, not per body: role is one value shared by all of an element's bodies, so a wall admits the
  vertical faces of its leaves and its cap together. (This line claimed a per-body decision until
  2026-08-16. It was true when written, and stopped being true the day `Faces.roles` moved to the
  element — the filter it described could no longer discriminate.)
  Summing over the element is deliberately *not* "find the cap part above": it gives the same
  answer whether the leaves are split or merged upstream, without requiring a separate cap body
  to exist. Where the cap is separate *from the element too* — its own object, as in the current
  bake — the element genuinely has no slope of its own, and `rise` looks up the stack for it; see
  the flat-top rule below for what it will and will not accept as the lift above. The two are not
  in tension: the sum is what reads an element that has a slope somewhere in it, and the walk is
  what runs only when that sum comes back flat. A
  vertical face across the fall is an **end** and is neither, which is how section cuts drop out
  without being enumerated. `fall` is the authored direction cosine that separates the two from an
  end (0.707 = 45°); every rule below takes it as an argument and `skins()` binds it. The
  exception is a facade wrapping a corner: an end coplanar with and joined to a neighbour's facade
  is grown into the exterior set — **and an interior wraps a corner the same way**. Four parapets
  round a deck are one enclosure, and the wall that turns the corner presents its return on the
  neighbour's *interior* plane, joined to it: `Parapet-Deck9-W` does it at both ends of the deck.
  That is the inside of the enclosure continuing, and the membrane lining it covers it. The
  exterior is grown first and keeps precedence, so an end that somehow joins both is a facade.
  Until 2026-08-27 the membrane reached those returns only because `_opening` was reading two of
  them as a scupper's cheeks — see the opening rule below for what that cost.
- **a roof is a roof where it has the sky over it.** One slab is both: `Roof_Deck9_CLT` is the
  deck 9 roof where the insulation and the membrane sit on it, and the **headhouse floor** where it
  runs on under the headhouse and the insulation is cut away around it. One part, one role, two
  surfaces — so no test on the part can tell them apart and `rules._under_cover` asks it of the
  face, by casting straight up and reading whether the substrate is hit. Nothing is authored but
  the reading of a hit: one rising less than `TOL` is the face catching its own ray, or a
  neighbour in its own plane clipped at the shared edge. Filtering the *hit* rather than nudging
  the *origin* is what makes it a rule — a 1 µm nudge read 32 sloped faces as covered by
  themselves and a 10 µm nudge read none, and neither figure says anything about the building.
  Measured: 2 faces of the deck 9 bake and none at all on either headhouse bake. Duncan,
  2026-08-26: *"The selected faces in Membrane should not be covered. They are on the inside of
  the headhouse walls."*
- **climb or flange** — whichever face of a wall the roof runs into decides it. Into the interior
  face and the membrane climbs the whole of it and carries over the top; into the exterior face
  and it stops, and the lap turns it up there. Tested per **wall**, not per face: only one
  triangle of a step wall touches the roof, but the membrane climbs the whole face, so touching
  faces elect the wall and the wall carries all of its own faces. Only the *climb* is elected now
  — the upstand where the membrane stops is not, because the lap reads that off the substrate. So
  `_rules` returns `climbed` and no longer computes `flanged`, which existed only to hand those
  faces a turn-out and to keep them from also getting a skirt.
  **A roof runs into a wall through a ledge as well as through a face.** Where a parapet is
  thicker below the roof than above it, the build-up butts into the thick part and what it meets
  at its own level is the *top* of that thickening — an upward face of the wall, coplanar with the
  finished roof surface and continuous with it. `Parapet-Deck9-S` is 420 mm thick to z = 11.5344
  and 248 mm above, so the taper's top shares an edge with a 172 mm ledge and touches no vertical
  face of the parapet at all: on `interior & meets` alone not one of the four deck 9 parapets was
  climbed, the membrane stopped at the roof's edge and their copings went bare. Duncan,
  2026-08-26: *"Horizontal ledges like F11 in Substrate_Parapet-Deck9-S should be covered with
  membrane. Membrane then continues up the parapet wall and covers the cap plates like on the
  headhouse."* Both halves are the one election — the ledge is picked up by "every upward face of
  a climbed wall" and so is the coping, the cap plate being one body of the element. A wall a roof
  merely **bears on** is not caught by it: what is tested is the roof's *upward* face, and a deck
  resting on a wall top touches it with its underside, at another level and sharing no edge.
- **an opening cut through a wall.** `rules._opening` reads a slot's **cheeks** — two vertical
  faces of one *body* looking **at** each other, where a wall's thickness and a wall's two ends
  look away, **and each cut through its wall**: flanked by an opposed pair looking *away*, which
  is the wall's own thickness by the same sign the pairing uses. Both halves are needed and the
  second was missing until 2026-08-27. A wall that turns both inner corners of an enclosure holds
  a return on each of the two planes that face each other across it, and they face toward:
  `Parapet-Deck9-W` read as a 7.1 m cheek pair, the set was then grown along both planes the whole
  way round the building, and the cladding came down the inside of every deck parapet to the ledge
  instead of stopping at its drip. A court's inner face is flanked by an opposed pair too — the
  returns at its two ends — but they look *toward* each other, because what lies between them is
  the court and not a wall. A **rebated** reveal reaches one side only and is refused, which is an
  under-claim no substrate here poses. And its **floor**, an upward face with a cheek pair standing
  *over* it. Per body,
  not per element: a slot cuts through the cap plates too, so per element their two reveals look
  at each other and the coping reads as a cheek pair. And *standing over*, not merely touching:
  the same cheeks meet the wall's own coping where the slot cuts through it, but stop at that
  level. The cladding subtracts the floor — a rainscreen stops at a 400 mm outlet rather than
  lining it, and "every wall top" otherwise claimed the scupper sill and flared the coping's mitre
  out through the mouth. The membrane still lines it, as an upward face of a climbed wall. The
  **cheeks** are a separate decision and go the other way (Duncan, 2026-08-22): the cladding lines
  the reveal and stops at the sill, the way a rainscreen returns into a window opening.
  The cheek set is then **grown along the surface**: a vertical face reached from a cheek by
  walking adjacency **without leaving its plane** is that cheek continuing. A slot cuts through
  the cap plates too, and a plate split by the slot has one reveal rather than a pair, so per-body
  pairing alone left the lining 34 mm below the coping. Growth fixes that without relaxing the
  pairing, which must **stay** per body for the two independent reasons in `_opening`'s docstring.
  **Contiguity is the bound, and it has to be.** Growing on the shared plane alone — even with a
  plan overlap to narrow it — is the `_meets_region` mistake this module made once and retired: a
  building shares a plane right up a stack, and a coincidence a storey away is not this opening.
  It runs **after** the floor because a grown cheek reaches above the coping the slot cuts
  through, and the floor test asks whether a cheek stands over an upward face: grow first and the
  wall's own coping becomes the floor of an opening, which `cladding_faces` then subtracts. The
  lining's remaining defect is its **bottom** edge, which is the scupper knife — see NOTES, *"The
  cheek lining is wrong, and what it is"*, cause 2.
- **a wall top the roof runs into is a ledge, not a coping.** "Every wall top" meant every upward
  face of a wall, so the rainscreen ran out across the 172 mm ledge at the finished roof level,
  under the membrane. It is `_rules`' own sentence read the other way round, and it takes both
  halves: the roof running in is what makes it roof rather than coping — it is the very face that
  elects the wall to be climbed, and the membrane covers it on that election — and the wall
  carrying on above it is what makes it a step rather than a top. The second half is not
  belt-and-braces: a coping shares an edge with the top of a cornice beside it, and an **ungrouped**
  cornice classifies `ROOF`, so on the first half alone every such coping would read as a ledge.
  The seed is grown along the surface through the wall tops, because the union triangulates a ledge
  and only the triangles on the roof's own edge touch it. Duncan, 2026-08-27; measured at 19 faces
  on the deck bake and none at all on the other three.
- **both skins cap a wall, deliberately.** A top the membrane carries over is also claimed by
  `cladding_faces`' "every wall top", so a parapet coping belongs to two skins at once — a
  membrane upstand with a metal coping over it, which is what a parapet is built as. Decided
  2026-08-16 after the alternatives (give the top to one skin or the other) were rejected, and
  reaffirmed 2026-08-19 when a bake that authored its cap plates as **separate objects** reversed
  it by accident: each plate became its own element, a 29 mm plate classifies `ROOF` alone, and
  "every wall top" stopped reaching any coping. `rules.group_caps` restores it — see below. They
  stack rather than collide: the cladding sits outboard by the difference of the two offsets, to
  within what the sloped planes absorbed, and a test pins that ordering. **Do not narrow either
  predicate to make the skins disjoint** — an overlap here is the design, not a bug.
- **which cladding system a facade takes** — read off the part, not derived. `facades_of(faces,
  system, fall)` intersects the geometric facade set with `Faces.tagged(FACADE, system)`. No property
  of a wall's shape implies brick, and neither a compass direction nor a named plane separates a
  brick street front from a rainscreen headhouse facing the same way at a different setback. A
  substrate reader stamps `part.metadata["facade"]`; in the student-house that is one read of the
  IFC material. `check_facades` raises if any facade is claimed by no declared system, so an
  unstamped part cannot silently vanish from every skin.
  **The rainscreen is the exception, and it is the residue**: `cladding_faces` claims every
  exterior facade no masonry skin claims, rather than the parts tagged `rainscreen`. The two
  readings were identical while every part carried one tag, and they part company at the corners
  the moment a material is authored — a wall's **end** is a face on the neighbouring elevation,
  clad in whatever clads that elevation, and a per-part tag cannot say so. Stamping the street
  front `brick` took its 20 return-ends out of `facades_of(RAINSCREEN)` and left 7.795 m² of facade
  claimed by nobody. Measured both ways 2026-08-28: with the residue the cladding is exactly what
  it was, 591.5588 m² and 138 triangles on the whole-building bake.
  What the residue cannot then notice is a wall stamped `brick` that no cornice reaches — the
  cladding would take it and say nothing — so `check_cladding` reads the tag back against the
  skins: a wall carrying a masonry material with no face in that masonry's skin raises.
- **one membrane per roof** — `membrane_faces(faces, fall, zone)`, the zone being `ROOF_ZONE` on the
  roof parts, and nothing else authored. The walls follow from it: each zone elects the walls *its*
  roof runs into (`_climbed`), and their tops and cheeks come with them. It is a partition, not a
  narrowing, and that is measured rather than assumed — on the whole-building bake the three zones
  select between them exactly the 156 faces the one skin selected, no face twice, and the surfaces
  sum to 237.3814 m², the single membrane's area to the last figure it printed. Duncan, 2026-08-28.
  The zone is stamped on the **roof parts alone**. The connected components of the roof face set do
  come out as the three roofs here (7, 7 and 5 faces, each electing only its own four parapets), so
  the derivation exists — but a component has no name to author a skin against, and a roof that
  arrived in two pieces would silently become two zones. `check_roofs` refuses a roof face whose
  part carries no zone, because the fan-out enumerates the zones it *finds*: a missing stamp
  subtracts a membrane from the build rather than failing it.
- **a wall the substrate cannot yet place takes no skin at all** — `UNSURVEYED`, stamped on the
  part, and the stronger version of the same argument as `FACADE`: where a material is a design
  decision no shape implies, this is a fact about a *neighbouring building that is not in the
  model*. Duncan, 2026-08-28, of the student-house's internal join panels: *"must be left
  uncovered until a full student-house site model is surveyed."* Three consequences, and they are
  one rule in three places. `wall_faces` gives such a wall neither an exterior nor an interior,
  so `rise` is never asked — which matters, because those panels are a stack of their own with no
  cap and no slope anywhere in it, and `rise` **raises** on exactly that. It is not a growth
  candidate either, so a neighbour's elevation coplanar with it stops at it instead of carrying a
  facade across, and the returns beyond it stay ends: that is *"and their adjacent panel ends on
  that plane"*, derived rather than listed, and measured at 0 faces claimed on `y = 10.3` by any
  skin. And `skins()` subtracts it from every `keep` and `lap` at the bind, because a wall is
  claimed by **role** as well as by side — the cladding takes every wall top, and the top of an
  internal join panel is a slab bearing rather than a coping.
  Do **not** turn `rise`'s raise into a silent skip instead. A wall someone forgot to cap is the
  same shape from inside the geometry and would lose its cladding without a word; the raise is
  the geometry saying it does not know, and the stamp is the authored answer to it.
- **a masonry facade is carved out of the rainscreen set by the cornice.** `masonry_faces` claims
  the face a top cornice overhangs, and `cladding_faces` subtracts that same mask, so the
  two partition the facade set rather than overlapping — the opposite of the coping, where the
  overlap is the design. Because that set is **derived** and not tagged, `check_facades` passes
  whatever the carve-out does, and **`check_cladding`** exists for what it cannot see: no facade
  in both skins, and none in neither. The one exterior thing no cladding skin claims is a
  cornice's own faces, which is the 2026-08-19 decision and not an omission. Since 2026-08-27 that
  is only the cornices that stand **proud** of their wall, since nothing clad is then coplanar with
  them — the scupper drips, 4 faces on the live deck bake and 2 on each of the others, and nothing
  else on any of them. A wall cornice's exterior faces are all claimed now: see **The skirt over a
  cornice**.
  `check_cladding` used to raise where the corniced walls of one substrate carried **more than one**
  `FACADE` value — the exact moment the cornice stops being enough to select a masonry skin. The
  whole-building bake reached that moment on 2026-08-28, and the raise became the selector:
  `masonry_faces(faces, fall, system)` takes the material off the **corniced host**, and there are
  two masonry skins. What it checks now is the three things one skin cannot see — every corniced
  wall carries a material some skin is built for, no face is claimed by two masonries, and between
  them they claim exactly what the cornice rule claims. Measured: 13 faces brick, 33 block, of the
  46 the unfiltered rule claims.
  It is the **host's** material that selects, not each face's, and that is the growth's own
  argument read again: 20 of the firewall's 33 faces are ends of `L*-alleyback-W`,
  `L*-courtfacing-E` and `Lobby-*`, every one stamped `rainscreen`, because a return at a corner is
  a face on the elevation it lands in. Filtering per face would drop exactly those.
- **A flat-topped wall takes its direction from the lift above it.** `uphill` reads one
  element's own top and raises where it is flat; `rise` walks the stack to the element that
  carries the fall, and is what `wall_faces` calls. A wall built in lifts is flat-topped all the
  way up — panel, parapet, and only the cap plate laid to fall — so the walk is recursive, not
  one step. `_next_lift` decides what counts as the next lift, and takes three conditions: it
  rests on this element's top, it overlaps it in plan, and it is **flush on both faces across
  this element's thickness**. *Across its thickness*, and the code says so rather than only the
  docstring since 2026-08-28: a wall's two **ends** are an opposed vertical pair as well, looking
  away from each other exactly as its faces do, and a **floor slab** running out to both of them
  was taken for the wall's next lift. `group_caps` then joined it as that wall's cap plate, the
  merged element classified `roof` on the slab's area, `wall_faces` skipped a wall that was no
  longer a wall, and 16.087 m² of court elevation went unclad — not misclassified, never
  classified. The pairs kept are the ones across the direction the element is **thin in**, which
  is derived and needs no bounds: `classify` defines a wall as the thing that is thin
  horizontally. It is **not** the smallest separation, which was tried and broke every headhouse
  wall — a rebate is an opposed pair too, and `Parapet-Headhouse-S` carries 248 mm rebates at both
  *ends* as well as along its face, so the smallest picked a lengthways pair and the cap plate was
  refused. The widest pair in each direction is what that direction measures, and the thin
  direction is the one whose widest is smallest; every pair in it is then kept, rebates included,
  because `CapPlate-Deck9-S2` sits in exactly such a rebate.
  Both faces, not one: a roof deck bears on every wall it lands on
  and is flush with none, while a neighbour's cap plate runs over a wall's *end* and is flush
  with the building's outer plane there — one face of two. Requiring the opposed pair separates
  them exactly, with no threshold to author. Do not relax it to a single plane and weight the
  strays down by area: that leaves the answer tilted a few degrees and dependent on how long the
  walls happen to be. Where the stack ends with no slope anywhere it still raises, naming the
  element. Do not add a fallback that guesses a side.
  **Where a wall has several lifts, each is weighted by how much of it bears on *this* wall** —
  `_plan_overlap`, the same measure `group_caps` settles a contested plate with — and **not** by
  the lift's own underside area, which is what this did until 2026-08-28. The difference is a
  lift that mostly bears on somebody else. At a building corner a wall runs under its own parapet
  *and* under the two returns at its ends, and a return is a whole elevation long:
  `L7-alleyback-W` bears 2.865 m² on `Parapet-Deck9-W`, which is its actual next lift, and
  0.137 m² on `Parapet-Deck9-N` — but the north parapet's underside is 10.397 m² against the
  west's 4.406, so the returns outvoted the lift and `rise` returned `(0.604, -0.797)`, a diagonal
  that is no wall's direction. Per overlap it is `(1.0, 0.008)`, the alley elevation. What the
  diagonal cost was a facade: the `*-alleyback-W` panels inherit it up their stack, so `facing` on
  their `y = 7.54` end read −0.797 and classified **interior** rather than as the end it is — an
  end is grown into the neighbouring elevation and clad, an interior is not, and the cladding left
  a four-storey slot down the whole south end of that wall (Duncan, 2026-08-28). It also removes
  the spurious 87 × 250 mm panel on that wall's corner return that NOTES had left open since
  2026-08-27. The two headhouse bakes are bit-identical across the change; the two deck bakes gain
  1.021 m² each, and nothing anywhere loses a face.

## Substrate changes

Duncan models in Blender and asks for it to be skinned. The routine: read the scene out, snap
coordinates to 1 µm, transcribe into `build.py` as `PART_N` vertex/face lists, rebuild. Faces may
be given in any winding — `polyhedron()` fan-triangulates and calls `fix_normals()`.

**Transcription is for small substrates only.** Four parts as literals is reviewable; the
student-house's exterior walls, parapets and roof layers run to roughly eighty. Those arrive
through `substrate.from_obj(path, metadata=...)` instead — one OBJ export out of Blender, one part
per `o` group, snapped to 1 µm on the way in. Blender cannot be the reader: a `.blend` needs
`bpy`, and geometry here is headless. The `PART_N` parts stay regardless — they are the synthetic
worst case the tests run on, not a stand-in for a real substrate.

**The whole student-house arrived 2026-08-28** —
`whole-building-walls-parapets-caps-cornices-clt-insulation.obj`, 79 objects in 92 bodies: nine
wall lifts in two wings, three roofs, both scuppers, three corniced walls and the headhouse. It
is the fifth substrate and the one the repo publishes on. **Its floor slabs are absent**, which
is not cosmetic: every lift has a 250 mm rebate at its foot where a slab would bear, so a slab's
absence leaves that rebate ring exposed as an upward face at every lift boundary. At `z = 6.75`
alone that ring meets a soffit — the L6 lift oversails where the building steps off the internal
join line at `y = 10.3` onto the court line at `y = 11.3` — and the two sheets pinch at two
points. See the torn-edge invariant above for what that cost.

**And with its floor slabs, 2026-08-28** —
`whole-building-walls-parapets-caps-cornices-clt-insulation-floors.obj`, the same 79 objects plus
`L0.Floor` … `L8.Floor` in 101 bodies. It is the substrate the two conditions above are *absent*
from, and so the one that says they were the slabs: the seven bearing ledges are buried and their
40.768 m² of false coping with them, and the `z = 6.75` pinch has no exposed upward sheet left to
make. It posed one thing of its own — a slab taken for a cap plate — which is the `_next_lift`
thickness rule above.

`build.stamped` is where a bake gets the authored facts an OBJ cannot carry. An OBJ names its
objects and says nothing else, so `from_obj`'s `metadata` gives every part one `FACADE` and there
is nothing to separate a wall that is skinned from one that is not; `metadata["name"]` is the
only authored handle there is. It lives in the **rig** and not in `skinning.rules` because it is
not a fact about geometry at all — in the student-house it is one read of the IFC instead of a
list of names.

Three facts now, and they are all read off the `o` name. `UNSURVEYED_OBJECTS` names the walls that
take no skin. `ROOF_OBJECT` matches `Roof_<zone>_<layer>` and stamps the zone, which is what the
membrane's `select: '*'` fans out over — a pattern rather than a table, so a bake with a new roof
in it needs no edit. `MASONRY_OBJECTS` stamps the two materials: `-streetfront-` and
`Parapet-Unit8-E` are brick, `-mitoyen-` and `Parapet-Deck9-N` are block. The material goes on the
whole elevation and not only on the corniced parapet, because it is the wall's material and
`check_facades` reads it — what *selects* the masonry skin is the host's value. Every bake here
names its objects the same way, so the one table stamps all five substrates, and the two checks
that read them (`check_roofs`, `check_cladding`) refuse a roof with no zone and a corniced wall
with no masonry rather than quietly dropping either from the build.

`from_obj` parses the OBJ itself rather than calling `trimesh.load`, which in trimesh 5.0.0
silently merges every `o` group into one mesh named after the first. It raises, naming the object,
on a group with no faces, a loop it cannot triangulate, and a part that is not a closed solid.
That last one matters because `skin_over` unions the parts: a union over an open shell produces
nonsense rather than an error.

**A loop the fan cannot tile is ear-clipped, not refused.** `polyhedron`'s fan is faithful only
for a loop star-shaped from its first vertex, and a bake is full of loops that are not: a wall
with a rebate, a parapet with a scupper slot cut through the middle of an edge. Rotating the loop
to start elsewhere does not save it — a slot leaves a face star-shaped from no vertex at all, and
6 of the 14 notched faces in the current bake are that shape. So `from_obj` ear-clips them in the
loop's own plane and hands `polyhedron` triangles, which fan to themselves. It is written here
because nothing installed will do it: `mapbox_earcut` and `triangle` are both absent, and
trimesh's remaining engine routes through manifold3d, whose float32 is what `substrate.union`
already shifts to the origin to work around. The clip runs on the snapped float64 coordinates.
What it still refuses is a loop that is **not simple** — the tiled area is checked against the
loop's own and disagreement raises, because ear clipping a self-crossing loop returns well-formed
triangles covering the wrong region. A corner with no area is clipped away contributing nothing,
which settles the old asymmetry where `_fan_is_valid` read a collinear vertex as concavity only
when it sat next to vertex 0: either way no zero-area triangle now reaches the mesh.

**Hand-modelled objects survive `reload()`.** `clear()` removes only objects carrying the
`skin_generated` key, so anything Duncan models is untouched — that is the same safety property
that protects lights, cameras and live Bonsai IFC parts, and it is why `build.py`'s docstring
notes that `Cube` has to be *hidden* to see `Substrate_4`. (This paragraph replaces a line
claiming the opposite, which was wrong and had Duncan saving `skin-test.blend` defensively.)

**The substrate cannot be lost, and the `.blend` is not what protects it.** It lives in `build.py`
as the `PART_N` literals, in git. `python3 build.py` opts into `emit_substrate=True`, so
`build/Substrate_*.obj` are always current; `reload(substrate=True)` brings them back into the
scene. To add a part: `reload(substrate=True)` for reference, model the new part as **its own new
object**, then transcribe. Never model into an imported `Substrate_N` — those *are* tagged, so the
next `reload()` deletes them.

Snapping is not optional. Blender meshes are float32 and modelled faces miss each other by tens
to hundreds of nanometres, which become sliver faces in a union and near-parallel plane pairs in
the solve.

## Tolerances

manifold3d computes in **float32**, so a union's faces sit up to ~5e-7 m off their true planes at
metre-scale coordinates. That is half a `PLANE_TOL` lattice cell, so **plane identity must never be
exact equality of a rounded key** — two faces of one plane land either side of a boundary often
enough to matter, and the headhouse taper's top already does in the shipping bake. `_plane_ids`
matches each face against the representatives already found instead, and `_lap`, `_knives` and the
run chaining all key on its id. A run that silently fails to chain is a lap that silently does not
happen. That is the accuracy floor for everything downstream: `TOL = 1e-6`
(`skinning/rules.py`), `PLANE_TOL = 1e-6` (`skinning/skin/offset.py`) and `SURFACE_TOL = 1e-6` (`skinning/skin/measure.py`,
how near a part's surface a sample has to be to count as *on* it) exist for it. Do not tighten
them — an
earlier 1 nm threshold produced a bogus self-intersection warning, and a 1e-12 test for *parallel*
planes produced three more in 2026-08-25's verdict, off a sliver whose normal was 1.4e-11 out.
`RIDGE = 1e-9` keeps the KKT system non-singular where the soft equations leave a vertex free; it
is not a tolerance to tune.

**`PLANE_TOL` is a plane-identity tolerance and never a weld radius.** It *is* the 1 µm lattice
every substrate coordinate is snapped to — two neighbouring lattice points are 9.9999999925e-07
apart — so welding at that radius merges points the substrate deliberately keeps distinct.
`skinning/skin/clean.py` says this about its own `WELD_TOL = 1e-9`; `offset._cut` was using `PLANE_TOL` to
drop duplicate loop corners until 2026-08-25 and now declares its own `WELD_TOL` of the same
value. It is declared rather than imported, because `skinning/skin/clean.py` is the only module that needs
shapely and nothing in the core may reach into it.

**Three tolerance rules that are easy to get wrong, all found by review:**

- **`np.isclose` and `np.allclose` keep `rtol=1e-5` unless you say otherwise.** At this model's
  ~15 m coordinates that is a 0.15 mm tolerance, not the nanometre the `atol` names. Pass
  `rtol=0.0` at every call that means an absolute distance. Two calls were wrong this way.
- **A zero-length normal is not a plane, and every reader of one has to say so.** A degenerate
  face's normal is `[0, 0, 0]`, and `abs(n_z) < tol` reads that as *level* — so it reached the
  solve as the hard equation `0 · t = distance`, which nothing satisfies and which pins
  `offset_residual` at `distance` for ever. The surface is placed correctly; the readout is
  destroyed, and being a max it then masks a real violation elsewhere in the body. `_opposed`
  drops these and `_vertex_planes` now drops them too. Measured on a cube with one degenerate
  face: residual 2.26e-17 against 0.01.
- **Never decide coplanarity from the angle between two normals.** A sliver's normal is noisy
  where its vertices are not: `clean` leaves a 0.13 × 275 mm triangle in the membrane whose normal
  is 1.4e-11 off its plane's. `measure._cross` tests the corners' **distance** to the other plane
  instead.
