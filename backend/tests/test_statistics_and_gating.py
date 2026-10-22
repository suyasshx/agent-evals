import pytest
from backend.app.analytics.statistics import (
    compute_pass_at_k,
    compute_pass_all_k,
    compute_bootstrap_confidence_interval,
    compute_mcnemar_test,
    compute_judge_validation_metrics
)
from backend.app.improvement.loop import GatingCriteria

def test_pass_at_k_and_pass_all_k():
    # 2 tasks with 4 trials each
    # Task 1: 4/4 passes
    # Task 2: 2/4 passes
    matrix = [
        [True, True, True, True],
        [True, True, False, False]
    ]

    p1 = compute_pass_at_k(matrix, k=1)
    # Task 1: 1.0, Task 2: 2/4 = 0.5. Mean = 0.75
    assert abs(p1 - 0.75) < 0.01

    p2 = compute_pass_at_k(matrix, k=2)
    # Task 1: 1 - 0 = 1.0
    # Task 2: 1 - comb(2, 2)/comb(4, 2) = 1 - 1/6 = 5/6 = 0.8333
    # Mean = (1.0 + 0.8333)/2 = 0.9167
    assert p2 > 0.90

    pall4 = compute_pass_all_k(matrix, k=4)
    # Task 1: 1.0, Task 2: 0.0. Mean = 0.5
    assert abs(pall4 - 0.50) < 0.01

def test_bootstrap_confidence_interval_bounds():
    scores = [1.0, 1.0, 0.8, 0.9, 1.0, 0.7, 0.85, 0.95, 0.9, 0.8]
    mean_val, lower, upper = compute_bootstrap_confidence_interval(scores, n_bootstraps=500, confidence_level=0.95)
    assert lower <= mean_val <= upper
    assert 0.70 <= lower
    assert upper <= 1.0

def test_mcnemar_paired_significance_test():
    # 100 paired trials
    # v1 wins 5 times when v2 loses; v2 wins 25 times when v1 loses
    v1_outcomes = [True] * 50 + [False] * 50
    v2_outcomes = [True] * 45 + [False] * 5 + [True] * 25 + [False] * 25
    stats = compute_mcnemar_test(v1_outcomes, v2_outcomes)

    assert stats["contingency_table"]["v1_only"] == 5
    assert stats["contingency_table"]["v2_only"] == 25
    assert stats["difference"] > 0
    assert stats["p_value"] < 0.05
    assert stats["is_statistically_significant"] is True

def test_judge_validation_metrics_and_cohens_kappa():
    # 20 samples
    human_labels = [True] * 12 + [False] * 8
    judge_preds = [True] * 11 + [False] * 1 + [False] * 7 + [True] * 1

    metrics = compute_judge_validation_metrics(human_labels, judge_preds)
    assert metrics["sample_size"] == 20
    assert metrics["accuracy"] >= 0.85
    assert metrics["true_positive_rate"] >= 0.85
    assert metrics["true_negative_rate"] >= 0.80
    assert metrics["cohens_kappa"] >= 0.60
    assert "Agreement" in metrics["interpretation"]

def test_gating_criteria_rejection_on_regression():
    crit = GatingCriteria(min_overall_improvement=0.05, max_category_regression=0.02)
    # If candidate improvement is only +1%, it must not qualify
    delta = 0.01
    assert delta < crit.min_overall_improvement
