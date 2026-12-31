"""Tests for the three-valued DN incorporation bridge TSV columns in CASCADE output.

Verifies the cross-repo TSV contract with CumBurSum (`adapters/ai_adapter.py`):
  - `incorporation_status` is ALWAYS explicit on every row (never blank),
    defaulting conservatively to `unknown_stability`.
  - `stability_impact` (predicted destabilization) is NEVER conflated with
    measured folding/assembly survival (`folding_stability_known=True`).
  - NMD / translation-vetoed variants (nonsense, frameshift, start_loss) emit
    `does_not_incorporate` automatically via `nova_dn.dn_incorporation_bridge`.
  - Confirmed `INCORPORATES` and negative-control `DOES_NOT_INCORPORATE` (PAH)
    emit exact machine-readable values.
  - `analyzers/cascade_batch_processor.py` declares both columns and delegates
    to `extract_dn_bridge_columns`.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nova_dn.dn_incorporation_bridge import (  # noqa: E402
    evaluate_dn_incorporation_amplification,
    extract_dn_bridge_columns,
)


def test_missense_defaults_explicitly_to_unknown_stability_never_blank():
    order, status = extract_dn_bridge_columns({
        "gene": "SYN1",
        "variant": "p.Arg100Trp",
        "variant_type": "missense",
        "final_score": 0.85,
        "lof_details": {"stability_impact": 0.95},
    })
    assert status == "unknown_stability"
    assert order == ""


def test_stability_impact_never_promotes_unknown_stability_to_incorporates():
    """Negative control: predicted stability_impact=1.0 is NOT folding_stability_known."""
    order, status = extract_dn_bridge_columns({
        "gene": "SYN2",
        "variant": "p.Gly200Asp",
        "variant_type": "missense",
        "final_score": 0.90,
        "oligomer_order": 4,
        "lof_details": {"stability_impact": 1.0},
    })
    assert status == "unknown_stability"
    assert order == "4"


def test_nmd_null_variants_emit_does_not_incorporate():
    _, s_interior_ptc = extract_dn_bridge_columns({
        "gene": "SYN3",
        "variant": "p.Gln200Ter",
        "variant_type": "nonsense",
        "protein_length": 500,
        "final_score": 1.0,
        "oligomer_order": 4,
    })
    _, s_start_loss = extract_dn_bridge_columns({
        "gene": "SYN4",
        "variant": "p.Met1?",
        "variant_type": "start_loss",
        "final_score": 1.0,
        "oligomer_order": 4,
    })
    # Without protein_length / exon_structure, a PTC could sit in the NMD-escape zone,
    # so the bridge refuses to guess and emits explicit unknown_stability.
    _, s_ptc_no_len = extract_dn_bridge_columns({
        "gene": "SYN5",
        "variant": "p.Gln50Ter",
        "variant_type": "nonsense",
        "final_score": 1.0,
        "oligomer_order": 4,
    })
    assert s_interior_ptc == "does_not_incorporate"
    assert s_start_loss == "does_not_incorporate"
    assert s_ptc_no_len == "unknown_stability"


def test_confirmed_incorporates_and_pah_negative_control():
    order_k, status_k = extract_dn_bridge_columns({
        "gene": "KCNQ1",
        "variant": "p.Arg243Cys",
        "variant_type": "missense",
        "final_score": 0.85,
        "oligomer_order": 4,
        "folding_stability_known": True,
        "subunit_survives_folding": True,
    })
    order_p, status_p = extract_dn_bridge_columns({
        "gene": "PAH",
        "variant": "p.Arg408Trp",
        "variant_type": "missense",
        "final_score": 0.95,
        "oligomer_order": 4,
        "folding_stability_known": True,
        "subunit_survives_folding": False,
    })
    assert (order_k, status_k) == ("4", "incorporates")
    assert (order_p, status_p) == ("4", "does_not_incorporate")


def test_precomputed_dn_incorporation_result_is_emitted_verbatim():
    bridge_res = evaluate_dn_incorporation_amplification(
        damage=0.8,
        variant="p.Gly100Arg",
        variant_type="missense",
        oligomer_order=3,
        folding_stability_known=True,
        subunit_survives_folding=True,
    )
    assert extract_dn_bridge_columns({"dn_incorporation": bridge_res}) == ("3", "incorporates")
    assert extract_dn_bridge_columns({"dn_incorporation": bridge_res.to_dict()}) == ("3", "incorporates")


def test_cascade_batch_processor_wires_both_tsv_columns():
    src = (ROOT / "analyzers" / "cascade_batch_processor.py").read_text(encoding="utf-8")
    assert "'oligomer_order', 'incorporation_status'" in src
    assert "_extract_dn_bridge_columns" in src
    assert "extract_dn_bridge_columns" in src
