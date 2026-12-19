import importlib.util
from pathlib import Path

import numpy as np
import pytest

from mmrl.forecasting import Forecasts, fit_model


def diagnostic():
    path = Path(__file__).resolve().parents[1] / "scripts/check_numerical_consistency.py"
    spec = importlib.util.spec_from_file_location("numerical_diagnostic", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("mode", ["batch", "batch_repeat", "scalar", "reversed"])
def test_layout_adapter_preserves_row_order_and_frozen_weights(mode):
    module = diagnostic()
    x = np.array([[0, 1], [1, 1], [2, 1], [3, 1]], float)
    times = np.arange(4)
    fill = fit_model(x, [0, 0, 1, 1], times, times + 1, 100, logistic=True)
    price = fit_model(x, [3, 5, 7, 9], times, times + 1, 100)
    models = Forecasts(fill, price)
    before = models.record()
    adapter = module.InferenceLayout(models, mode)
    np.testing.assert_allclose(adapter.predict_actions(x), models.predict_actions(x), atol=1e-12)
    np.testing.assert_array_equal(adapter.auxiliary_errors(x), models.auxiliary_errors(x))
    assert adapter.fill is models.fill and models.record() == before


def test_decision_flip_denominator_and_missing_decisions_are_explicit():
    module = diagnostic()
    baseline = {(0, "A"): (99, 101, 1, 1), (10, "A"): (None, None, 0, 0)}
    candidate = {(0, "A"): (99, 101, 1, 1), (10, "A"): (99, None, 1, 0)}
    result = module.compare_decisions(baseline, candidate)
    assert result["decisions"] == 2 and result["changed"] == 1 and result["flip_rate"] == 0.5
    assert result["differences"][0]["time"] == 10
    missing = module.compare_decisions(baseline, {(0, "A"): baseline[(0, "A")]})
    assert missing["changed"] == 1 and missing["differences"][0]["candidate"] is None
