import math
import numpy as np
from typing import List, Dict, Any, Tuple, Optional
from scipy import stats

def compute_pass_at_k(trials_per_task: List[List[bool]], k: int) -> float:
    """
    Compute pass@k: the unbiased estimator of the probability that at least 1 of k trials succeeds.
    For each task with n total trials and c correct trials:
    P(pass@k) = 1 - binom(n - c, k) / binom(n, k) if n - c >= k else 1.0
    """
    if not trials_per_task:
        return 0.0

    task_probs = []
    for trials in trials_per_task:
        n = len(trials)
        if n == 0:
            continue
        c = sum(1 for t in trials if t)
        if n < k:
            # If fewer trials than k, use empirical success or fraction
            task_probs.append(1.0 if c > 0 else 0.0)
            continue
        if n - c < k:
            task_probs.append(1.0)
        else:
            prob_all_fail = math.comb(n - c, k) / math.comb(n, k)
            task_probs.append(1.0 - prob_all_fail)

    return float(np.mean(task_probs)) if task_probs else 0.0

def compute_pass_all_k(trials_per_task: List[List[bool]], k: int) -> float:
    """
    Compute pass^k: probability that all k sampled trials succeed.
    P(pass^k) = binom(c, k) / binom(n, k)
    """
    if not trials_per_task:
        return 0.0

    task_probs = []
    for trials in trials_per_task:
        n = len(trials)
        if n == 0:
            continue
        c = sum(1 for t in trials if t)
        if c < k or n < k:
            task_probs.append(0.0)
        else:
            prob_all_pass = math.comb(c, k) / math.comb(n, k)
            task_probs.append(prob_all_pass)

    return float(np.mean(task_probs)) if task_probs else 0.0

def compute_bootstrap_confidence_interval(
    task_scores: List[float],
    n_bootstraps: int = 1000,
    confidence_level: float = 0.95
) -> Tuple[float, float, float]:
    """
    Bootstrap over tasks to compute mean and percentile confidence intervals.
    Returns: (mean, lower_bound, upper_bound)
    """
    if not task_scores:
        return 0.0, 0.0, 0.0

    arr = np.array(task_scores)
    mean_val = float(np.mean(arr))
    if len(arr) < 2:
        return mean_val, mean_val, mean_val

    boot_means = []
    rng = np.random.default_rng(42)
    for _ in range(n_bootstraps):
        sample = rng.choice(arr, size=len(arr), replace=True)
        boot_means.append(np.mean(sample))

    alpha = 1.0 - confidence_level
    lower = float(np.percentile(boot_means, (alpha / 2.0) * 100))
    upper = float(np.percentile(boot_means, (1.0 - alpha / 2.0) * 100))

    return round(mean_val, 4), round(lower, 4), round(upper, 4)

def compute_mcnemar_test(
    outcomes_v1: List[bool],
    outcomes_v2: List[bool]
) -> Dict[str, Any]:
    """
    Performs McNemar's exact or continuity-corrected test for paired binary classification.
    Table:
              V2 Pass   V2 Fail
    V1 Pass      a         b (V1 won, V2 failed)
    V1 Fail      c         d (V2 won, V1 failed)
    """
    if len(outcomes_v1) != len(outcomes_v2):
        raise ValueError("Paired outcomes must have identical length.")

    b = sum(1 for v1, v2 in zip(outcomes_v1, outcomes_v2) if v1 and not v2)
    c = sum(1 for v1, v2 in zip(outcomes_v1, outcomes_v2) if not v1 and v2)
    a = sum(1 for v1, v2 in zip(outcomes_v1, outcomes_v2) if v1 and v2)
    d = sum(1 for v1, v2 in zip(outcomes_v1, outcomes_v2) if not v1 and not v2)

    total_discordant = b + c
    if total_discordant == 0:
        p_value = 1.0
        statistic = 0.0
    else:
        # Edwards continuity correction
        statistic = ((abs(b - c) - 1.0) ** 2) / total_discordant
        p_value = float(1.0 - stats.chi2.cdf(statistic, df=1))

    return {
        "contingency_table": {"both_passed": a, "v1_only": b, "v2_only": c, "both_failed": d},
        "v1_success_rate": round(sum(outcomes_v1) / max(len(outcomes_v1), 1), 4),
        "v2_success_rate": round(sum(outcomes_v2) / max(len(outcomes_v2), 1), 4),
        "difference": round((sum(outcomes_v2) - sum(outcomes_v1)) / max(len(outcomes_v1), 1), 4),
        "statistic": round(statistic, 4),
        "p_value": round(p_value, 5),
        "is_statistically_significant": p_value < 0.05
    }

def compute_judge_validation_metrics(
    human_labels: List[bool],
    judge_predictions: List[bool]
) -> Dict[str, Any]:
    """
    Evaluates LLM Judge against Ground-Truth Human Annotations.
    Computes: Confusion matrix, TPR (Sensitivity), TNR (Specificity), Accuracy, Cohen's Kappa.
    """
    if len(human_labels) != len(judge_predictions):
        raise ValueError("Labels and predictions must have equal length.")

    n = len(human_labels)
    if n == 0:
        return {"status": "insufficient_data", "sample_size": 0}

    # Confusion matrix elements: True Positive, False Positive, True Negative, False Negative
    tp = sum(1 for h, j in zip(human_labels, judge_predictions) if h and j)
    tn = sum(1 for h, j in zip(human_labels, judge_predictions) if not h and not j)
    fp = sum(1 for h, j in zip(human_labels, judge_predictions) if not h and j)
    fn = sum(1 for h, j in zip(human_labels, judge_predictions) if h and not j)

    accuracy = round((tp + tn) / n, 4)
    tpr = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
    tnr = round(tn / (tn + fp), 4) if (tn + fp) > 0 else 0.0

    # Cohen's Kappa
    po = (tp + tn) / n
    p_yes = ((tp + fn) / n) * ((tp + fp) / n)
    p_no = ((tn + fp) / n) * ((tn + fn) / n)
    pe = p_yes + p_no
    kappa = round((po - pe) / (1.0 - pe), 4) if (1.0 - pe) > 0 else 1.0

    return {
        "status": "valid" if n >= 15 else "warning_small_sample",
        "sample_size": n,
        "confusion_matrix": {
            "true_positive": tp,
            "false_positive": fp,
            "true_negative": tn,
            "false_negative": fn
        },
        "accuracy": accuracy,
        "true_positive_rate": tpr,
        "true_negative_rate": tnr,
        "cohens_kappa": kappa,
        "interpretation": (
            "Almost Perfect Agreement" if kappa >= 0.81
            else "Substantial Agreement" if kappa >= 0.61
            else "Moderate Agreement" if kappa >= 0.41
            else "Fair Agreement" if kappa >= 0.21
            else "Poor Agreement"
        )
    }

def compute_run_flip_rate(run1_task_outcomes: Dict[str, bool], run2_task_outcomes: Dict[str, bool]) -> float:
    """Compute outcome flip rate between two identical runs across shared tasks."""
    shared_tasks = set(run1_task_outcomes.keys()).intersection(run2_task_outcomes.keys())
    if not shared_tasks:
        return 0.0
    flips = sum(1 for tid in shared_tasks if run1_task_outcomes[tid] != run2_task_outcomes[tid])
    return round(flips / len(shared_tasks), 4)
