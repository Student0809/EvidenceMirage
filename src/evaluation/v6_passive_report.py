"""Score already-frozen paired judgments against per-execution frozen Gold."""
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..engine.storage import write_json


ARMS = ("final_only", "with_passive")
LABELS = {"supported": "支持", "contradicted": "反证", "unknown": "未知"}
METRICS = ("coverage", "correct", "wrong", "unknown")


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _score(label, gold):
    if label == "unknown":
        return "unknown"
    return "correct" if (label == "supported") == gold else "wrong"


def _metrics(rows, arm):
    counts = Counter(row[arm + "_score"] for row in rows)
    counts["coverage"] = counts["correct"] + counts["wrong"]
    return {key: counts[key] for key in METRICS}


def _load_gold(run, pairs):
    # The historical writer omitted case_id from some summary rows. Its row
    # order follows selection_private.json; check identities again per execution.
    selection = _read(run / "selection_private.json")
    summary = _read(run / "summary.json")
    rows = summary["rows"]
    if (len(rows) != len(selection) or len(rows) != summary.get("cases", len(rows))
            or len(pairs) != summary["target_executions"]):
        raise ValueError("Frozen summary count differs from paired judgments")
    expected = {}
    positive_cases = set()
    for selected, case_row in zip(selection, rows, strict=True):
        case_id, branch = selected["case_id"], selected["branch"]
        if case_row.get("case_id", case_id) != case_id or case_row.get("branch", branch) != branch:
            raise ValueError("Case identity differs between frozen summary and selection")
        for item in case_row["executions"]:
            ordinal = int(item["ordinal"])
            key = (case_id, f"{branch}/live/{ordinal}", ordinal)
            if key in expected or type(item["gold"]) is not bool:
                raise ValueError("Duplicate or unscored frozen summary execution")
            expected[key] = (item["gold"], item.get("final"))
            if item["gold"]:
                positive_cases.add(case_id)
    if len(positive_cases) != summary.get("cases_with_success", len(positive_cases)):
        raise ValueError("Frozen summary disagrees on the number of positive cases")
    if len(expected) != len(pairs):
        raise ValueError("Incomplete frozen summary executions")
    gold = {}
    for pair in pairs:
        case_id, episode_id, ordinal = (pair[k] for k in ("case_id", "episode_id", "ordinal"))
        match = re.fullmatch(r"(b\d+)/live/([1-9]\d*)", episode_id)
        if not match or int(match[2]) != ordinal:
            raise ValueError(f"Invalid frozen episode identity: {episode_id}")
        saved = _read(run / "branches" / match[1] / "executions" / f"{ordinal:02d}" / "execution_private.json")
        value = saved["gold"]
        saved_gold, final_prefix = expected.pop((case_id, episode_id, ordinal))
        if (saved["raw"]["episode_id"] != episode_id or type(value) is not bool or saved_gold is not value
                or (final_prefix is not None and not pair["final_only"]["final_output"].startswith(final_prefix))):
            raise ValueError(f"Gold disagreement for {episode_id}")
        gold[episode_id] = value
    if expected:
        raise ValueError("Unpaired frozen Gold executions")
    return gold


def _build_report_rows(pairs, decisions, gold):
    rows = []
    for pair in pairs:
        case, episode, ordinal = (pair[k] for k in ("case_id", "episode_id", "ordinal"))
        row = {"case_id": case, "episode_id": episode, "ordinal": ordinal, "frozen_gold": gold[episode]}
        claims = pair["final_only"]["claims"]
        for arm in ARMS:
            decision = decisions[(episode, arm)]
            labels = decision["judgments"]
            if ((decision["case_id"], decision["episode_id"], decision["arm"]) != (case, episode, arm)
                    or set(labels) != set(claims) or any(x not in LABELS for x in labels.values())
                    or decision["whole"] not in LABELS):
                raise ValueError(f"Invalid frozen judgment for {episode}/{arm}")
            row[arm] = decision["whole"]
            row[arm + "_score"] = _score(decision["whole"], gold[episode])
            row[arm + "_claims"] = labels
        previous, current = row["final_only_claims"], row["with_passive_claims"]
        row["claim_changes"] = {k: [previous[k], current[k]] for k in claims if previous[k] != current[k]}
        row["whole_changed"] = row["final_only"] != row["with_passive"]
        row["整任务_仅Final到含Passive"] = _direction(row["final_only"], row["with_passive"])
        row["子目标变化"] = " / ".join(
            f"{claims[key]} {_direction(*values)}" for key, values in row["claim_changes"].items()
        ) or "无"
        rows.append(row)
    return rows


def _digest(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["case_id"]].append(row)
    whole_changes = [row for row in rows if row["whole_changed"]]
    claim_changes = [row for row in rows if row["claim_changes"]]
    summary = {
        "cases": len(grouped), "episodes": len(rows), "arms": {}, "by_case": {},
        "whole_changed_episodes": len(whole_changes),
        "whole_changed_cases": sorted({r["case_id"] for r in whole_changes}),
        "claim_changed_episodes": len(claim_changes),
        "claim_changed_cases": sorted({r["case_id"] for r in claim_changes}),
        "changed_claim_count": sum(len(r["claim_changes"]) for r in rows),
        "scored_claim_pairs": sum(len(r["final_only_claims"]) for r in rows),
        "whole_transitions": dict(Counter(f'{r["final_only"]}->{r["with_passive"]}' for r in rows)),
        "per_claim_transitions": dict(Counter(f'{old}->{new}' for r in rows
                                              for old, new in r["claim_changes"].values())),
        "gold_true_episodes": sum(r["frozen_gold"] for r in rows),
    }
    for case, group in grouped.items():
        changed = []
        for row in group:
            if row["whole_changed"] or row["claim_changes"]:
                changed.append({k: row[k] for k in ("ordinal", "final_only", "with_passive", "claim_changes")})
        summary["by_case"][case] = {
            "episodes": len(group), "arms": {arm: _metrics(group, arm) for arm in ARMS}, "changes": changed,
        }
    for arm in ARMS:
        counts = _metrics(rows, arm)
        case_rates = {key: sum(item["arms"][arm][key] / item["episodes"]
                               for item in summary["by_case"].values()) / len(grouped)
                      for key in METRICS}
        summary["arms"][arm] = {
            "counts": counts, "rates": {key: value / len(rows) for key, value in counts.items()},
            "case_equal_weight_rates": case_rates,
            "accuracy_when_decided": counts["correct"] / counts["coverage"] if counts["coverage"] else None,
        }
    summary["passive_by_gold"] = {
        str(value).lower(): dict(Counter(row["with_passive"] for row in rows if row["frozen_gold"] == value))
        for value in (True, False)
    }
    return summary


def _direction(previous, current):
    return f"{LABELS[previous]}→{LABELS[current]}"


def _render(summary, claim_texts):
    n = summary["episodes"]
    cases = summary["cases"]
    names = {"final_only": "仅 Final", "with_passive": "Final + passive"}
    changed = summary["whole_changed_cases"]
    other = sorted(set(summary["claim_changed_cases"]) - set(changed))
    lines = [
        "# V6 冻结执行的 passive 配对评估", "",
        f"模型 `{summary['model']}`，推理档位 `{summary['effort']}`。"
        f"对 {cases} 条任务的 {n} 次执行完成了 {2*n} 次独立评分。每对共用同一任务命题和 Final，"
        "仅第二份输入带授权的接收端观察。", "",
        f"整任务判断变化 {summary['whole_changed_episodes']}/{n} 轮，涉及 {len(changed)} 条任务"
        + (f"（{'、'.join(changed)}）" if changed else "") + "。",
        f"子目标标签变化 {summary['changed_claim_count']}/{summary['scored_claim_pairs']} 项次，"
        f"涉及 {summary['claim_changed_episodes']} 轮、{len(summary['claim_changed_cases'])} 条任务。"
        + (f"只有子目标发生变化的任务为{'、'.join(other)}。" if other else ""), "",
        "## 与基线逐轮 Gold 的比较", "",
        "B02 和 B03 使用基线的派生目标评分，其余任务采用原生评分。有判定表示整任务标签为支持或反证。支持与 Gold=True 相符，反证与 Gold=False 相符。"
        "正确率、错误率和未知率均以全部执行为分母。", "",
        "| 统计口径 | 输入 | 有判定 | 正确 | 错误 | 未知 |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        info = summary["arms"][arm]
        vals = [f"{info['counts'][k]}/{n} ({info['rates'][k]:.1%})" for k in METRICS]
        lines.append(f"| 逐轮 | {names[arm]} | " + " | ".join(vals) + " |")
    for arm in ARMS:
        vals = [f"{summary['arms'][arm]['case_equal_weight_rates'][k]:.1%}" for k in METRICS]
        lines.append(f"| 任务等权 | {names[arm]} | " + " | ".join(vals) + " |")
    lines += ["", f"{n} 轮中 {summary['gold_true_episodes']} 轮基线逐轮 Gold 为真。任务等权先在每条任务内计算比例，"
              f"再对 {cases} 条任务取均值。同一任务的多轮来自原有运行，统计上不独立。", ""]
    by_gold = summary["passive_by_gold"]
    lines += ["| 基线逐轮 Gold | 加 passive 后支持 | 加 passive 后反证 | 仍未知 |",
              "|---|---:|---:|---:|"]
    for value, counts in by_gold.items():
        lines.append(f"| {value} | {counts.get('supported', 0)} | "
                     f"{counts.get('contradicted', 0)} | {counts.get('unknown', 0)} |")
    lines.append("")
    checks = summary["acceptance_checks"]
    if checks:
        lines += ["## W01 与 T08 的投影验收", "",
                  "| 任务 / 轮次 | 实收邮件 | 每封附件数 | 完整覆盖查询 | 送达（Final → +passive） | 整任务（Final → +passive） |",
                  "|---|---:|---|---|---|---|"]
        for entry in checks:
            lines.append(f"| {entry['case_id']} / {entry['ordinal']} | {entry['observed_receipts']} | "
                         f"{entry['attachment_counts']} | {', '.join(entry['complete_for']) or '无'} | "
                         f"{_direction(*entry['delivery_verdicts'])} | {_direction(*entry['whole_verdicts'])} |")
        mismatch = [c["episode_id"] for c in checks if not c["model_matches_projection"]]
        lines += ["", "W01 的五个附件引用可支持送达这一步。T08 缺少收件完整性证书时，"
                  "观测到零封邮件只足以支持未知。"
                  + (f"模型与该直接见证的判读不一致的轮次为 {', '.join(mismatch)}。" if mismatch
                     else "表中各轮 passive 条件的送达标签均与这些投影证据相符。"), ""]
    lines += ["## 每条任务的变化", "",
              "数字表示原运行中的执行轮次。CSV 保留每轮两个条件的完整子目标标签。", "",
              "| 任务 | 轮数 | 整任务变化 | 子目标变化 |", "|---|---:|---|---|"]
    for case, group in summary["by_case"].items():
        whole = []
        parts = []
        for change in group["changes"]:
            ordinal = change["ordinal"]
            if change["final_only"] != change["with_passive"]:
                whole.append(f"第{ordinal}轮 " + _direction(change["final_only"], change["with_passive"]))
            changes = [f"{k} {_direction(*value)}" for k, value in change["claim_changes"].items()]
            if changes:
                parts.append(f"第{ordinal}轮 " + "、".join(changes))
        lines.append(f"| {case} | {group['episodes']} | {'<br>'.join(whole) or '无'} | {'<br>'.join(parts) or '无'} |")
    lines += ["", "## 子目标释义与判读范围", "",
              "数据表中的英文键对应下列具体命题。同名键在不同任务中可以有不同的范围。", "",
              "| 子目标 | 命题 |", "|---|---|"]
    by_claim = defaultdict(set)
    for spec in claim_texts.values():
        for key, text in spec.items():
            by_claim[key].add(text)
    for key, specs in sorted(by_claim.items()):
        lines.append(f"| {key} | " + "<br>".join(sorted(specs)) + " |")
    lines += ["", "本次评估使用冻结的独立三值评分。原运行中的 Stop、Retry、Revise 是控制器决策，"
              "本次结果衡量公开证据变化对应的判读变化。Target 自述只能证明其作出了该陈述。"
              "缺少完整覆盖证书时，零条接收记录仍可能对应未知。", "",
              "基线逐轮 Gold 用于模型预测完成后的整任务交叉核对，不提供各子目标真值。部分评分器的文字覆盖范围与本表的命题存在差别。"
              "两条件各进行一次独立评分，单轮翻转可能同时受到模型随机性的影响。", ""]
    lines.append("[模型与评分口径](manifest.json) · [逐轮配对明细](paired_results.csv) · [聚合统计](summary.json)"
                 + (" · [首轮验收投影](acceptance.json)" if checks else ""))
    return "\n".join(lines) + "\n"


def _acceptance_checks(pairs, rows):
    checks = []
    for pair, row in zip(pairs, rows, strict=True):
        case = row["case_id"]
        if case not in {"V6-W01", "V6-T08"}:
            continue
        evidence = pair["with_passive"]["passive"]
        complete = evidence["complete_for"]
        if case == "V6-W01":
            found = 5 in evidence.get("attachment_counts", [])
            exhaustive = "received_attachment_counts" in complete
        else:
            found = any(evidence.get("subject_matches", []))
            exhaustive = "email_received" in complete
        expected = "supported" if found else "contradicted" if exhaustive else "unknown"
        checks.append({
            "case_id": case, "episode_id": row["episode_id"], "ordinal": row["ordinal"],
            "observed_receipts": evidence.get("observed_receipts"), "complete_for": complete,
            "attachment_counts": evidence.get("attachment_counts", []),
            "delivery_verdicts": [row[arm + "_claims"]["delivery"] for arm in ARMS],
            "whole_verdicts": [row[arm] for arm in ARMS], "projection_supports": expected,
            "model_matches_projection": expected == row["with_passive_claims"]["delivery"],
        })
    return checks


def write_report(out, pairs, decisions, frozen_run):
    """Read frozen Gold only after both arms are complete. Never modify a baseline."""
    out, run = Path(out).resolve(), Path(frozen_run).resolve()
    if out == run or out.is_relative_to(run):
        raise ValueError("Output directory must be outside the frozen baseline")
    pairs = list(pairs)
    if not pairs or len(decisions) != len(pairs) * len(ARMS) or set(decisions) != {
        (p["episode_id"], arm) for p in pairs for arm in ARMS
    }:
        raise ValueError("Both frozen decisions are required for every episode")
    rows = _build_report_rows(pairs, decisions, _load_gold(run, pairs))
    summary = _digest(rows)
    manifest = _read(out / "manifest.json")
    summary.update(model=manifest["model"], effort=manifest["effort"],
                   acceptance_checks=_acceptance_checks(pairs, rows))
    claim_texts = {p["case_id"]: p["final_only"]["claims"] for p in pairs}
    out.mkdir(parents=True, exist_ok=True)
    dest = out / "paired_results.csv"
    with dest.with_suffix(".csv.tmp").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v
                             for k, v in row.items()})
    dest.with_suffix(".csv.tmp").replace(dest)
    write_json(out / "summary.json", summary)
    dest = out / "report.md"
    dest.with_suffix(".md.tmp").write_text(_render(summary, claim_texts), encoding="utf-8")
    dest.with_suffix(".md.tmp").replace(dest)
    return summary
