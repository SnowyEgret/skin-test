"""The parameter layer: the file is the source, and it fails loudly at the seam."""

import copy

import numpy as np
import pytest
import trimesh

from skinning.skin import parameters, skin_over, substrate


def _params():
    return parameters.load_validated()


def test_the_committed_file_is_valid_and_non_degenerate():
    """The regression check on the file itself, not on a fixture."""
    params = _params()
    assert {"classify", "fall", "reveal", "fascia", "skins"} == set(params)
    assert [s["name"] for s in params["skins"]] == [
        "Membrane", "Cladding", "Masonry-Brick", "Masonry-Firewall",
    ]
    # ...and the join to `RULES` is `rules`, not the name: two masonries at two
    # allowances are one rule set, and the membrane is one entry per building
    assert [s["rules"] for s in params["skins"]] == [
        "Membrane", "Cladding", "Masonry", "Masonry",
    ]
    assert [s["select"] for s in params["skins"]] == ["*", None, "brick", "block"]


def test_a_missing_knob_is_refused_by_name():
    """STRICT-COMPLETE: no built-in defaults, so an absent knob is an error and
    never a quietly-supplied value."""
    params = _params()
    del params["classify"]["aspect"]
    with pytest.raises(parameters.ParameterError) as raised:
        parameters.validate(params)
    assert "classify" in str(raised.value) and "aspect" in str(raised.value)


def test_a_misspelt_knob_is_refused_rather_than_ignored():
    """`additionalProperties: false` everywhere. A typo that merely fell through
    would leave the real knob at whatever the code happened to do."""
    params = _params()
    params["skins"][0]["distence"] = 0.02
    with pytest.raises(parameters.ParameterError, match="skins/0"):
        parameters.validate(params)


def test_an_out_of_range_knob_is_refused():
    params = _params()
    params["fall"] = 1.4  # not a direction cosine, so no face could ever match
    with pytest.raises(parameters.ParameterError, match="fall"):
        parameters.validate(params)


def test_equal_distances_are_refused_as_degenerate_seeds():
    """The 2026-08-14 bug class: `Membrane.drop` and `Cladding.distance` were both
    0.100, so swapping a skirt depth for an offset produced identical geometry."""
    params = _params()
    params["skins"][0]["drop"] = params["skins"][1]["distance"]
    with pytest.raises(parameters.ParameterError, match="non-degenerate"):
        parameters.check_seeds(params)


def test_an_integer_multiple_is_refused_as_a_degenerate_seed():
    params = _params()
    params["skins"][1]["distance"] = 2 * params["skins"][0]["distance"]
    with pytest.raises(parameters.ParameterError) as raised:
        parameters.check_seeds(params)
    assert "2x" in str(raised.value)


def test_a_zero_out_is_exempt_from_the_seed_rule():
    """Zero is an integer multiple of everything, and means the turn-out is off
    rather than seeded — so the committed file, which has one, must pass."""
    params = _params()
    assert params["skins"][1]["out"] == 0.0
    parameters.check_seeds(params)  # does not raise


def test_a_skin_without_a_base_is_refused_rather_than_left_untrimmed():
    """STRICT-COMPLETE reaches the trim datum too. `null` says "this skin is not
    trimmed" out loud, and an omitted `base` must not be allowed to mean the
    same thing quietly — that is the hidden default the rule exists to abolish."""
    params = _params()
    del params["skins"][1]["base"]
    with pytest.raises(parameters.ParameterError, match="skins/1"):
        parameters.validate(params)


def test_a_base_is_a_datum_and_not_a_seed():
    """`base` is a height in the model rather than a distance between two
    surfaces, so the non-degenerate rule does not reach it: trimming the cladding
    at the same number some skin is offset by makes no bug invisible. The
    committed 0.0 also has to survive, and would not if `base` were seeded."""
    params = _params()
    assert params["skins"][1]["base"] == 0.0
    parameters.check_seeds(params)

    params["skins"][1]["base"] = params["skins"][0]["distance"]
    parameters.check_seeds(parameters.validate(params))  # neither raises


def test_a_skin_with_no_rule_set_cannot_be_built():
    from skinning.rules import skins

    params = _params()
    params["skins"][0]["rules"] = "Parapet"
    with pytest.raises(parameters.ParameterError, match="no rule set"):
        skins(params)


def test_a_rule_set_no_skin_names_is_refused():
    """Otherwise it sits there looking maintained while emitting nothing."""
    from skinning.rules import skins

    params = _params()
    params["skins"] = params["skins"][:1]
    with pytest.raises(parameters.ParameterError, match="Cladding"):
        skins(params)


def test_a_skin_and_its_rule_set_must_agree_about_the_selector():
    """`select` is the one field the file and `RULES` both have an opinion on.

    A rule set that is instantiated per tag needs a value to instantiate on, and
    one that is not cannot be given one. Both directions are the same mistake —
    the file and the table disagreeing about what a skin *is* — and neither shows
    up later as anything but a wrong selection.
    """
    from skinning.rules import check_skins

    params = _params()
    params["skins"][1]["select"] = "brick"  # ...the cladding takes no selector
    with pytest.raises(parameters.ParameterError, match="takes no selector"):
        check_skins(params)

    params = _params()
    params["skins"][0]["select"] = None  # ...the membrane is one per roof zone
    with pytest.raises(parameters.ParameterError, match="has to say"):
        check_skins(params)


def test_a_fanned_out_name_cannot_collide_with_an_authored_one():
    """A skin's name is its filename, and the fan-out invents names.

    `select: '*'` names one skin per zone as `<entry>-<zone>`, so a second entry
    spelling that name outright would have two skins writing one file — and the
    file check cannot see it, because one of the two names does not exist until a
    substrate is in hand.
    """
    from build import current_substrate
    from skinning.pipeline import prepare
    from skinning.rules import skins

    params = _params()
    params["skins"].append(dict(params["skins"][0], name="Membrane-Rig", select="Rig"))
    check = parameters.validate(params)
    faces = prepare(current_substrate(), check)

    with pytest.raises(parameters.ParameterError, match="claimed by two skins"):
        skins(check, faces)


def test_a_skin_that_cannot_lap_in_any_direction_is_refused():
    """`drop` and `out` are the two directions a lap can take. With both zero a
    skin would stop dead on every arris it reaches, which is a skin nobody asked
    for and almost certainly a parameter file with a hole in it.

    This replaces the old `out` vs `turn_out` cross-check, which asked whether
    the rule set defined a turn-out. There is no turn-out any more: `_lap` reads
    the direction off the substrate, so a skin no longer declares which way it
    continues -- only how far, and a distance of zero switches that way off.
    """
    from skinning.rules import check_skins, skins

    params = _params()
    params["skins"][0]["drop"] = 0.0
    params["skins"][0]["out"] = 0.0
    with pytest.raises(parameters.ParameterError, match="no lap in any direction"):
        skins(params)

    # either one alone is fine: the cladding has no turn-out and never did.
    # `check_skins` rather than `skins`, because the membrane is authored
    # `select: '*'` and only a substrate can say how many skins that is
    params = _params()
    params["skins"][1]["out"] = 0.0
    assert check_skins(params)



def test_a_supplied_params_dict_is_validated_too():
    """The what-if path is *where* an unchecked knob arrives — someone hand-edits
    a copy and passes it. Before `parameters.resolve`, `build(params=...)` with
    `fall: 1.4` built and wrote both skins with no error: separation 64.215 mm →
    558.849 mm. `check_facades` missed it as well, because `fall > 1` empties the
    exterior set and "every facade is claimed" then holds vacuously.
    """
    from build import build, current_substrate
    from skinning.rules import skins

    params = _params()
    params["fall"] = 1.4  # rejected by the schema; must be rejected here too
    for call in (
        lambda: skins(params),
        lambda: build(current_substrate(), params=params),
    ):
        with pytest.raises(parameters.ParameterError, match="fall"):
            call()


def test_an_aspect_of_one_cannot_switch_the_block_like_guard_off():
    """`classify` raises when `extents[0] > aspect * extents[1]` and `extents` is
    sorted ascending, so `aspect = 1` makes that test unreachable — a 1x1x1 cube
    classifies as a wall. CLAUDE.md: do not add a fallback that picks a side.
    """
    from skinning.skin.substrate import AmbiguousPart, classify

    params = _params()
    params["classify"]["aspect"] = 1.0
    with pytest.raises(parameters.ParameterError, match="aspect"):
        parameters.validate(params)

    # and the value really is the off switch the schema now excludes
    cube = trimesh.creation.box(extents=(1.0, 1.0, 1.0))
    assert classify(cube, margin=0.05, aspect=1.0) == substrate.WALL  # wrong
    with pytest.raises(AmbiguousPart):
        classify(cube, margin=0.05, aspect=0.85)  # right


def test_the_authored_numbers_actually_reach_the_geometry():
    """A parameter file nothing reads is worse than a constant. Change the offset
    in a copy and the built skin has to move by exactly that much."""
    from build import current_substrate
    from skinning.pipeline import _skin_from, prepare
    from skinning.rules import skins

    parts = current_substrate()
    params = _params()
    # the membrane fans out over the substrate's roof zones, so the specs are
    # read with it in hand -- one skin here, the rig having one roof
    faces = prepare(parts, params)
    membrane = skins(params, faces)[0]
    assert membrane["name"] == "Membrane-Rig"

    louder = copy.deepcopy(params)
    louder["skins"][0]["distance"] = 0.037  # still a non-degenerate seed
    parameters.check_seeds(louder)
    moved = skins(louder, faces)[0]

    assert moved["distance"] == 0.037
    a = _skin_from(membrane, parts)
    b = _skin_from(moved, parts)
    # the vertical planes are offset exactly, so their extents differ by 2 x delta
    delta = 0.037 - membrane["distance"]
    assert np.isclose(b.extents[0] - a.extents[0], 2 * delta, atol=1e-9)


def test_faces_has_no_default_classifier():
    """The thresholds are authored, so `Faces` cannot supply a pair of its own —
    it raises at the first predicate that asks what a part is."""
    from skinning.skin.offset import Faces, _owner

    parts = [substrate.cube(2.0)]
    body = trimesh.boolean.union(parts)
    faces = Faces(body, parts, _owner(body, parts))

    with pytest.raises(ValueError, match="no classifier"):
        faces.of_role(substrate.WALL)


def test_skin_over_needs_no_classifier_when_nothing_asks_for_a_role():
    """A plain closed-shell offset selects no faces, so no predicate runs."""
    parts = [substrate.cube(2.0)]
    assert skin_over(parts, 0.1).is_watertight


def test_the_reveal_is_a_seed_and_a_degenerate_one_is_refused():
    """`reveal` is a distance between two surfaces, so `check_seeds` reads it.

    Duncan asked for 0.016 on 2026-08-27; it is exactly twice `Membrane.distance`
    and the seeding rule refuses it, which is what sent the authored value to
    0.018 rather than moving the membrane off 8 mm. This pins the refusal, not
    the arithmetic that happens to produce it — the point of the rule is that a
    bug scaling one distance into another stays visible.
    """
    params = _params()
    params["reveal"] = 0.016
    with pytest.raises(parameters.ParameterError) as raised:
        parameters.check_seeds(params)
    assert "reveal" in str(raised.value) and "Membrane.distance" in str(raised.value)


def test_the_reveal_is_validated_and_required():
    """Per-field validity is the schema's job, and STRICT-COMPLETE means required."""
    params = _params()
    del params["reveal"]
    with pytest.raises(parameters.ParameterError, match="reveal"):
        parameters.validate(params)
    params = _params()
    params["reveal"] = -0.018
    with pytest.raises(parameters.ParameterError, match="reveal"):
        parameters.validate(params)


def test_a_zero_reveal_is_refused_by_name_rather_than_dividing_by_it():
    """`reveal` has no off state, and `check_seeds` is where that is said.

    Unlike a skin's `drop` or `out`, zero does not mean "this feature is
    switched off" — a skin either stops at the joint or does not reach one. The
    schema refuses it too, but this function is documented as a standalone
    opt-in a caller may run without `validate`, so it cannot lean on that: a
    zero previously reached the integer-multiple loop as a divisor and came back
    `ZeroDivisionError`. Found on review, 2026-08-27.
    """
    for bad in (0.0, -0.018):
        params = _params()
        params["reveal"] = bad
        with pytest.raises(parameters.ParameterError, match="reveal"):
            parameters.check_seeds(params)


def test_the_fascia_is_a_seed_validated_required_and_never_zero():
    """`fascia` (2026-11-30) is a distance between two surfaces, like `reveal`: the
    seeding rule reads it, the schema requires it, and zero is refused by name.
    0.016 is 2x `Membrane.distance`; 0.018 equals `reveal`; 0.017 is 1/5 of the
    Cladding's 0.085 -- each refused, each naming fascia."""
    for bad, words in ((0.016, "Membrane.distance"), (0.018, "reveal"), (0.017, "Cladding.distance")):
        params = _params()
        params["fascia"] = bad
        with pytest.raises(parameters.ParameterError) as raised:
            parameters.check_seeds(params)
        assert "fascia" in str(raised.value) and words in str(raised.value), (bad, raised.value)
    for bad in (0.0, -0.013):
        params = _params()
        params["fascia"] = bad
        with pytest.raises(parameters.ParameterError, match="fascia"):
            parameters.check_seeds(params)
    params = _params()
    del params["fascia"]
    with pytest.raises(parameters.ParameterError, match="fascia"):
        parameters.validate(params)
    with pytest.raises(parameters.ParameterError, match="fascia"):
        parameters.check_seeds(params)
