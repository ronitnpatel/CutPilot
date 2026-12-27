"""Score predictions after inference. All timestamps are seconds from media start."""

from collections import defaultdict
from statistics import mean


def tiou(a, b):
    overlap = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    return overlap / (max(a[1], b[1]) - min(a[0], b[0]))


def score(case, method, prediction):
    if not case["valid"]:
        return {"no_match": not prediction["cuts"]}

    ranges = case["ranges"]
    if method == "clip":
        hits = [any(a <= time < b for a, b in ranges) for time in prediction["times"]]
    else:
        cuts = prediction["cuts"]
        hits = [
            any(start - 1 <= (a + b) / 2 <= end + 1 for a, b in ranges)
            for start, end in cuts
        ]

    metrics = {"hit1": any(hits[:1])}
    if method in ("clip", "minilm"):
        metrics["hit3"] = any(hits[:3])
    if method != "clip":
        metrics["inclusion"] = any(
            start <= a and b <= end for start, end in cuts[:1] for a, b in ranges
        )
        if "clip" in case:
            metrics["tiou"] = tiou(cuts[0], case["clip"]) if cuts else 0.0
        if method == "agents":
            metrics["completion"] = prediction["outcome"] == "approved"
    return metrics


def aggregate(rows):
    columns = defaultdict(list)
    for metrics in rows:
        for key, value in metrics.items():
            columns[key].append(value)
    return {
        key: {
            "n": len(values),
            "mean": round(mean(values), 5),
            **({"count": sum(values)} if isinstance(values[0], bool) else {}),
        }
        for key, values in columns.items()
    }


def summarize(cases, run):
    by_id = {case["id"]: case for case in cases}
    groups = defaultdict(list)
    for timings in run["preparation"].values():
        if "transcription_s" in timings:
            groups["speech_cache"].append(timings)
    for case_id, row in run["results"].items():
        case = by_id[case_id]
        for method in ("minilm", "agents", "clip"):
            if method not in row:
                continue
            pred = row[method]
            metrics = score(case, method, pred)
            pred["metrics"] = metrics
            groups[method].append({**metrics, "seconds": pred["seconds"]})
            if "cold_s" in pred:
                groups["visual_cache"].append(
                    {"cold_s": pred["cold_s"], "repeat_s": pred["seconds"]}
                )
        # Compare only matched positive cases with both an initial draft and an approved cut.
        if case["valid"] and "draft" in row and row["agents"]["outcome"] == "approved":
            for stage in ("draft", "agents"):
                pred = row[stage]
                pred["metrics"] = score(case, stage, pred)
                groups["paired_" + stage].append(
                    {**pred["metrics"], "seconds": pred["seconds"]}
                )
    return {name: aggregate(rows) for name, rows in groups.items()}
