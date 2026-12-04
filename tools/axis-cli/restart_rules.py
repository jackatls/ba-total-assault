"""Fit and check a restart rule with disjoint completed attempts."""

import math


METRICS = {"hp": ("hp",), "hp-bars": ("bars",), "both": ("bars", "hp")}
RECOVERABLE = ["late_cast", "unconfirmed_target_screen", "result_below_goal"]


def calibrate_rule(fit, holdout, window, min_fitness, margin, confirms, confidence,
                   metric="both", hp_margin=0, scan_width=90):
    if (metric not in METRICS or not math.isfinite(min_fitness)
            or (window is not None and not 0 <= window[0] <= window[1])
            or margin < 0 or hp_margin < 0 or scan_width < confirms or
            not 2 <= confirms <= 20 or not 0 <= confidence <= 1):
        raise ValueError("Invalid restart rule calibration parameters")
    axis = fit.get("axisSha256")
    if not axis or axis != holdout.get("axisSha256"):
        raise ValueError("Calibration and holdout need the same frozen axis")
    if fit.get("summary", {}).get("objective") != holdout.get("summary", {}).get("objective"):
        raise ValueError("Fit and holdout scores need the same objective")
    def trial_keys(report):
        return {("seed", t["seed"]) if "seed" in t else ("attempt", t["trialId"]) for t in report["trials"]}

    if trial_keys(fit) & trial_keys(holdout):
        raise ValueError("Use disjoint fit and holdout seeds or client attempts")

    keys = METRICS[metric]

    def samples(report):
        output = []
        for trial in report["trials"]:
            if not trial.get("valid") or not isinstance(trial.get("fitness"), (int, float)):
                continue
            rows = {}
            for key, name in (("bars", "bossBarTrace"), ("hp", "bossTrace")):
                if key not in keys:
                    continue
                trace = trial.get(name, ())
                if len({s["frame"] for s in trace}) != len(trace):
                    raise ValueError("Use independent samples in the calibration window")
                for sample in trace:
                    value = sample[key]
                    if type(value) is not int or value < 0:
                        raise ValueError(f"Invalid {metric} reading")
                    rows.setdefault(sample["frame"], {})[key] = value
            output.append((trial["fitness"] >= min_fitness, sorted(rows.items())))
        if not any(good for good, _ in output) or all(good for good, _ in output):
            raise ValueError("Each split requires completed attempts above and below the fitness goal")
        return output

    def inside(split, bounds):
        first, last = bounds
        return [(good, [value for frame, value in trace if first <= frame <= last]) for good, trace in split]

    def complete(split):
        return all(sum(all(key in row for key in keys) for row in rows) >= confirms for _, rows in split)

    extra = {"hp": hp_margin if metric == "both" else margin, "bars": margin}

    def evaluate(split, limits):
        missed_good, rejected_bad = 0, 0
        for good, values in split:
            consecutive = 0
            for value in values:
                beyond = all(key in value and value[key] - extra[key] > limits[key] for key in keys)
                consecutive = consecutive + 1 if beyond else 0
                if consecutive == confirms:
                    missed_good += good
                    rejected_bad += not good
                    break
        return {"wouldRestartGood": missed_good, "wouldRestartBad": rejected_bad,
                "good": sum(good for good, _ in split), "bad": sum(not good for good, _ in split)}

    fit_samples = samples(fit)
    holdout_samples = samples(holdout)
    last_frame = max((tick for _, trace in fit_samples for tick, _ in trace), default=0)
    windows = [window] if window else [(n, n + scan_width) for n in range(0, last_frame + 1, 15)]
    best = None
    for bounds in windows:
        data = inside(fit_samples, bounds)
        if not complete(data):
            continue
        good_values = [row for good, rows in data if good for row in rows if all(key in row for key in keys)]
        limits = {key: max(row[key] for row in good_values) for key in keys}
        metrics = evaluate(data, limits)
        if metrics["wouldRestartBad"] > 0 and (best is None or
                metrics["wouldRestartBad"] > best[2]["wouldRestartBad"]):
            best = bounds, limits, metrics
    if best is None:
        return {"schemaVersion": 1, "axisSha256": axis, "rules": [], "status": "no-fit-checkpoint",
                "recoverable": RECOVERABLE}
    bounds, limits, training = best
    unknown = inside(holdout_samples, bounds)
    test = evaluate(unknown, limits)
    passed = complete(unknown) and test["wouldRestartBad"] > 0 and test["wouldRestartGood"] == 0
    rule = {"id": f"{metric}-{bounds[0]}-{bounds[1]}", "metric": metric,
            "fromFrame": bounds[0], "toFrame": bounds[1], "maxReading": limits[keys[0]],
            "margin": margin, "confirmSamples": confirms, "minConfidence": confidence}
    if metric == "both":
        rule.update(maxHp=limits["hp"], hpMargin=hp_margin)
    return {"schemaVersion": 1, "axisSha256": axis, "rules": [rule] if passed else [],
            "fit": training, "holdout": test, "candidate": rule, "minFitness": min_fitness,
            "status": "passed" if passed else "failed", "frameClock": "battle-countdown-30hz",
            "recoverable": RECOVERABLE}
