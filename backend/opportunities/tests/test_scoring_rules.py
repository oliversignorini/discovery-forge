from opportunities.services.scoring import apply_rules


def test_r0_fires_and_short_circuits_when_any_component_none():
    matched = apply_rules(value=4, feasibility=3, risk=1, data_readiness=None)

    assert [r.id for r in matched] == ["R0_insufficient"]
    assert matched[0].recommendation == "gather_evidence"


def test_r0_fires_regardless_of_which_component_is_none():
    for kwargs in [
        dict(value=None, feasibility=3, risk=1, data_readiness=3),
        dict(value=4, feasibility=None, risk=1, data_readiness=3),
        dict(value=4, feasibility=3, risk=None, data_readiness=3),
    ]:
        matched = apply_rules(**kwargs)
        assert [r.id for r in matched] == ["R0_insufficient"]


def test_r2_data_first_when_value_high_readiness_low():
    matched = apply_rules(value=4, feasibility=3, risk=1, data_readiness=2)

    ids = [r.id for r in matched]
    assert "R2_data_first" in ids


def test_r3_narrow_when_value_high_risk_high():
    matched = apply_rules(value=4, feasibility=3, risk=4, data_readiness=5)

    ids = [r.id for r in matched]
    assert "R3_narrow" in ids


def test_r4_spike_when_value_ok_feasibility_low():
    matched = apply_rules(value=3, feasibility=2, risk=1, data_readiness=5)

    ids = [r.id for r in matched]
    assert "R4_spike" in ids


def test_r1_build_when_all_thresholds_met():
    matched = apply_rules(value=4, feasibility=3, risk=2, data_readiness=3)

    ids = [r.id for r in matched]
    assert ids == ["R1_build"]


def test_r5_park_when_value_low():
    matched = apply_rules(value=2, feasibility=3, risk=1, data_readiness=3)

    ids = [r.id for r in matched]
    assert ids == ["R5_park"]


def test_r6_default_only_when_nothing_else_matches():
    matched = apply_rules(value=3, feasibility=4, risk=3, data_readiness=3)

    ids = [r.id for r in matched]
    assert ids == ["R6_default"]


def test_overlapping_rules_all_fire_ordered_by_priority():
    # value=4 (>=4), risk=4 (>=4), data_readiness=2 (<=2) -> both R2 and R3 fire
    matched = apply_rules(value=4, feasibility=3, risk=4, data_readiness=2)

    ids = [r.id for r in matched]
    assert ids == ["R2_data_first", "R3_narrow"]


def test_primary_recommendation_is_first_matched_rule():
    matched = apply_rules(value=4, feasibility=3, risk=4, data_readiness=2)

    assert matched[0].id == "R2_data_first"
    assert matched[0].recommendation == "data_remediation_first"


def test_r1_and_r5_mutually_exclusive_by_construction():
    # value>=4 required for R1, value<=2 required for R5 -> cannot both fire
    build_matched = apply_rules(value=4, feasibility=5, risk=1, data_readiness=5)
    park_matched = apply_rules(value=2, feasibility=5, risk=1, data_readiness=5)

    assert [r.id for r in build_matched] == ["R1_build"]
    assert [r.id for r in park_matched] == ["R5_park"]
