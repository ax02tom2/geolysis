"""Regression tests for Module 4 ↔ Module 5 result transfer."""

import pytest

from geolysis_ui import module4


def _transfer_fixture():
    return {
        "transfer_id": "transfer123",
        "qult_gross_kpa": 900.0,
        "qa_net_kpa": 300.0,
        "qeq_gross_kpa": 240.0,
        "B_m": 2.0,
        "L_m": 3.0,
        "B_effective_m": 1.6,
        "L_effective_m": 2.4,
        "Df_m": 1.5,
        "Dw_m": 2.0,
        "footing_type": "isolated",
        "theory": "Meyerhof",
        "FS_bearing": 3.75,
        "passes_bearing": True,
    }


def _patch_transfer_ui(monkeypatch, transfer, checkbox_values):
    monkeypatch.setattr(
        module4.st, "session_state", {"m5_bearing_transfer": transfer}, raising=False
    )
    monkeypatch.setattr(
        module4.st,
        "checkbox",
        lambda label, value=False, key=None, **kwargs: checkbox_values.get(
            key, next((v for k, v in checkbox_values.items()
                       if "_conditions_" in k and key.startswith(k + "_")), value)
        ),
    )
    monkeypatch.setattr(module4.st, "caption", lambda *args, **kwargs: None)
    monkeypatch.setattr(module4.st, "warning", lambda *args, **kwargs: None)


def test_module4_transfer_can_use_module5_qult_and_equivalent_gross_pressure(monkeypatch):
    transfer = _transfer_fixture()
    _patch_transfer_ui(
        monkeypatch,
        transfer,
        {
            "m4_dmt_use_m5_transfer123": True,
            "m4_dmt_conditions_transfer123_2.00_3.00_1.50_2.00_isolated": True,
            "m4_dmt_use_m5_qeq_transfer123": True,
        },
    )

    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_dmt",
        label="gross 極限承載力 qult",
        field="qult_gross_kpa",
        width_m=2.0,
        length_m=3.0,
        footing_type="isolated",
        depth_m=1.5,
        water_depth_m=2.0,
    )

    assert qult == 900.0
    assert qeq == 240.0


def test_module4_transfer_keeps_manual_pressure_when_qeq_not_selected(monkeypatch):
    transfer = _transfer_fixture()
    _patch_transfer_ui(
        monkeypatch,
        transfer,
        {
            "m4_cpt_use_m5_transfer123": True,
            "m4_cpt_conditions_transfer123_2.00_3.00_1.50_2.00_isolated": True,
            "m4_cpt_use_m5_qeq_transfer123": False,
        },
    )

    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_cpt",
        label="gross 極限承載力 qult",
        field="qult_gross_kpa",
        width_m=2.0,
        length_m=3.0,
        footing_type="isolated",
        depth_m=1.5,
        water_depth_m=2.0,
    )

    assert qult == 900.0
    assert qeq is None


def test_module4_transfer_rejects_geometry_mismatch(monkeypatch):
    _patch_transfer_ui(monkeypatch, _transfer_fixture(), {})

    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_pmt",
        label="gross 極限承載力 qult",
        field="qult_gross_kpa",
        width_m=2.5,
        length_m=3.0,
        footing_type="isolated",
    )

    assert qult is None
    assert qeq is None


def test_module4_transfer_requires_explicit_matching_conditions(monkeypatch):
    _patch_transfer_ui(
        monkeypatch,
        _transfer_fixture(),
        {"m4_bb_use_m5_transfer123": True},
    )

    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_bb",
        label="gross 極限承載力 qult",
        field="qult_gross_kpa",
        width_m=2.0,
        length_m=3.0,
        footing_type="isolated",
        depth_m=1.5,
        water_depth_m=2.0,
    )

    assert qult is None
    assert qeq is None


def test_module4_transfer_rejects_missing_caller_footing_type(monkeypatch):
    _patch_transfer_ui(
        monkeypatch,
        _transfer_fixture(),
        {
            "m4_bb_use_m5_transfer123": True,
            "m4_bb_conditions_transfer123_2.00_3.00_1.50_2.00_any": True,
            "m4_bb_use_m5_qeq_transfer123": True,
        },
    )
    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_bb", label="gross qult", field="qult_gross_kpa",
        width_m=2.0, length_m=3.0, depth_m=1.5, water_depth_m=2.0,
    )
    assert qult is None
    assert qeq is None


def test_module4_transfer_rejects_missing_transferred_footing_type(monkeypatch):
    transfer = _transfer_fixture()
    transfer.pop("footing_type")
    _patch_transfer_ui(monkeypatch, transfer, {})
    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_dmt", label="gross qult", field="qult_gross_kpa",
        width_m=2.0, length_m=3.0, footing_type="isolated",
        depth_m=1.5, water_depth_m=2.0,
    )
    assert qult is None
    assert qeq is None

def test_module4_consolidation_transfer_does_not_offer_gross_qeq(monkeypatch):
    transfer = _transfer_fixture()
    _patch_transfer_ui(
        monkeypatch,
        transfer,
        {
            "m4_clay_use_m5_transfer123": True,
            "m4_clay_conditions_transfer123_2.00_3.00_1.50_2.00_isolated": True,
            "m4_clay_use_m5_qeq_transfer123": True,
        },
    )

    qa_net, qeq = module4._module5_transfer_value(
        key_prefix="m4_clay",
        label="淨容許承載力 qa,net（FS=3.0）",
        field="qa_net_kpa",
        width_m=2.0,
        length_m=3.0,
        footing_type="isolated",
        depth_m=1.5,
        water_depth_m=2.0,
        include_qeq=False,
    )

    assert qa_net == 300.0
    assert qeq is None


@pytest.mark.parametrize(
    ("key_prefix", "footing_type"),
    [
        ("m4_bb", "isolated"),
        ("m4_dmt", "isolated"),
        ("m4_cpt", "isolated"),
        ("m4_pmt", "isolated"),
    ],
)
def test_all_gross_settlement_methods_can_select_module5_qeq(
    monkeypatch, key_prefix, footing_type
):
    transfer = _transfer_fixture()
    _patch_transfer_ui(
        monkeypatch,
        transfer,
        {
            f"{key_prefix}_use_m5_transfer123": True,
            f"{key_prefix}_conditions_transfer123_2.00_3.00_1.50_2.00_{footing_type}": True,
            f"{key_prefix}_use_m5_qeq_transfer123": True,
        },
    )

    qult, qeq = module4._module5_transfer_value(
        key_prefix=key_prefix,
        label="gross 極限承載力 qult",
        field="qult_gross_kpa",
        width_m=2.0,
        length_m=3.0,
        footing_type=footing_type,
        depth_m=1.5,
        water_depth_m=2.0,
    )

    assert qult == 900.0
    assert qeq == 240.0


def test_module4_pmt_round_footing_cannot_reuse_rectangular_module5_capacity(monkeypatch):
    _patch_transfer_ui(monkeypatch, _transfer_fixture(), {})
    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_pmt",
        label="gross 極限承載力 qult",
        field="qult_gross_kpa",
        width_m=2.0,
        length_m=2.0,
        footing_type="round",
    )
    assert qult is None
    assert qeq is None


def test_module5_effective_dimensions_are_used_for_confirmed_settlement_transfer(monkeypatch):
    transfer = _transfer_fixture()
    _patch_transfer_ui(
        monkeypatch,
        transfer,
        {
            "m4_dmt_use_m5_transfer123": True,
            "m4_dmt_conditions_transfer123_2.00_3.00_1.50_2.00_isolated": True,
            "m4_dmt_use_m5_qeq_transfer123": True,
        },
    )
    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_dmt", label="gross qult", field="qult_gross_kpa",
        width_m=2.0, length_m=3.0, footing_type="isolated", depth_m=1.5,
        water_depth_m=2.0,
    )
    b_eff, l_eff = module4._module5_settlement_dimensions(2.0, 3.0, qult is not None)
    assert (qult, qeq) == (900.0, 240.0)
    assert (b_eff, l_eff) == (1.6, 2.4)


def test_module4_does_not_transfer_legacy_result_without_effective_dimensions(monkeypatch):
    transfer = _transfer_fixture()
    transfer.pop("B_effective_m")
    transfer.pop("L_effective_m")
    _patch_transfer_ui(monkeypatch, transfer, {})
    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_dmt", label="gross qult", field="qult_gross_kpa",
        width_m=2.0, length_m=3.0, footing_type="isolated", depth_m=1.5,
        water_depth_m=2.0,
    )
    assert qult is None
    assert qeq is None


def test_module5_centered_transfer_is_rejected_for_eccentric_settlement(monkeypatch):
    transfer = _transfer_fixture()
    _patch_transfer_ui(monkeypatch, transfer, {})
    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_dmt", label="gross qult", field="qult_gross_kpa",
        width_m=2.0, length_m=3.0, footing_type="isolated", depth_m=1.5,
        water_depth_m=2.0,
        eccentricity_B_m=0.10, eccentricity_L_m=0.0,
    )
    assert qult is None
    assert qeq is None

def test_module4_transfer_rejects_depth_mismatch(monkeypatch):
    _patch_transfer_ui(monkeypatch, _transfer_fixture(), {})
    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_dmt", label="gross qult", field="qult_gross_kpa",
        width_m=2.0, length_m=3.0, footing_type="isolated", depth_m=2.0,
        water_depth_m=2.0,
    )
    assert qult is None
    assert qeq is None


def test_module4_transfer_rejects_missing_depth_reference(monkeypatch):
    _patch_transfer_ui(monkeypatch, _transfer_fixture(), {})
    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_dmt", label="gross qult", field="qult_gross_kpa",
        width_m=2.0, length_m=3.0, footing_type="isolated",
    )
    assert qult is None
    assert qeq is None


def test_module4_transfer_rejects_groundwater_depth_mismatch(monkeypatch):
    _patch_transfer_ui(monkeypatch, _transfer_fixture(), {})
    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_dmt", label="gross qult", field="qult_gross_kpa",
        width_m=2.0, length_m=3.0, footing_type="isolated",
        depth_m=1.5, water_depth_m=5.0,
    )
    assert qult is None
    assert qeq is None


def test_module4_transfer_rejects_legacy_transfer_without_groundwater_depth(monkeypatch):
    transfer = _transfer_fixture()
    transfer.pop("Dw_m")
    _patch_transfer_ui(monkeypatch, transfer, {})
    qult, qeq = module4._module5_transfer_value(
        key_prefix="m4_dmt", label="gross qult", field="qult_gross_kpa",
        width_m=2.0, length_m=3.0, footing_type="isolated",
        depth_m=1.5, water_depth_m=2.0,
    )
    assert qult is None
    assert qeq is None


@pytest.mark.parametrize("key_prefix", ["m4_bb", "m4_clay"])
def test_burland_and_clay_transfer_reject_mismatched_footing_type(
    monkeypatch, key_prefix
):
    # Same B and L do not make a strip footing interchangeable with an
    # isolated footing. These methods must pass their derived footing type
    # into the shared transfer guard rather than skipping the type comparison.
    _patch_transfer_ui(monkeypatch, _transfer_fixture(), {})
    capacity, qeq = module4._module5_transfer_value(
        key_prefix=key_prefix,
        label="capacity",
        field="qult_gross_kpa" if key_prefix == "m4_bb" else "qa_net_kpa",
        width_m=2.0,
        length_m=3.0,
        footing_type="continuous",
        depth_m=1.5,
        water_depth_m=2.0,
        include_qeq=(key_prefix == "m4_bb"),
    )
    assert capacity is None
    assert qeq is None
