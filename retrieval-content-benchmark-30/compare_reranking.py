"""Offline paired comparison; never changes retrieval, gold, or raw run files."""
import argparse
import hashlib
import json
from pathlib import Path

KS = ("5", "10", "20")
METRICS = ("coverage", "all_required", "hit", "reciprocal_first_complete_group_rank")


def indexed(rows):
    result = {r["question_id"]: r for r in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate question_id")
    return result


def summarize(before, after, ids, k, metric):
    details = []
    for qid in sorted(ids):
        a = before[qid]["at_k"][k]["metric_results"][metric]
        b = after[qid]["at_k"][k]["metric_results"][metric]
        known = a["status"] == b["status"] == "KNOWN"
        details.append({"question_id": qid, "before": a, "after": b,
                        "delta": b["value"] - a["value"] if known else None,
                        "delta_bounds": [b["bounds"][0] - a["bounds"][1],
                                         b["bounds"][1] - a["bounds"][0]]
                        if a["bounds"] is not None and b["bounds"] is not None else None})
    paired = [r for r in details if r["delta"] is not None]
    mean = lambda values: sum(values) / len(values) if values else None
    return {"scope_count": len(ids), "paired_count": len(paired),
            "before_mean": mean([r["before"]["value"] for r in paired]),
            "after_mean": mean([r["after"]["value"] for r in paired]),
            "delta_mean": mean([r["delta"] for r in paired]),
            "wins": [r["question_id"] for r in paired if r["delta"] > 1e-12],
            "losses": [r["question_id"] for r in paired if r["delta"] < -1e-12],
            "ties": [r["question_id"] for r in paired if abs(r["delta"]) <= 1e-12],
            "excluded": [r["question_id"] for r in details if r["delta"] is None],
            "full_scope_delta_bounds": [mean([r["delta_bounds"][i] for r in details]) for i in (0, 1)]
            if details and all(r["delta_bounds"] is not None for r in details) else None,
            "per_question": details}


def compare(report, raw_before, raw_after):
    before = indexed(report["modes"]["hybrid"]["per_question"])
    after = indexed(report["modes"]["hybrid_reranked"]["per_question"])
    rb, ra = indexed(raw_before), indexed(raw_after)
    ids = set(before)
    if not ids or any(set(x) != ids for x in (after, rb, ra)):
        raise ValueError("Question sets differ")
    audits = []
    for qid in sorted(ids):
        a, b = rb[qid], ra[qid]
        rerank = (b.get("response") or {}).get("reranking", {})
        original = sorted(rerank.get("candidates", []), key=lambda c: c["original_rank"])
        pre, post = a["ranked_chunk_ids"], b["ranked_chunk_ids"]
        audits.append({"question_id": qid, "status": rerank.get("status"),
                       "same_request": a["request"] == b["request"],
                       "same_candidate_set": set(pre) == set(post),
                       "same_original_order": pre == [c["retrieval_chunk_id"] for c in original],
                       "order_changed": pre != post,
                       "top_k_set_changed": {k: set(pre[:int(k)]) != set(post[:int(k)]) for k in KS}})
    isolated = bool(report["snapshot_pre_post_equal"]) and all(
        a["same_request"] and a["same_candidate_set"] and a["same_original_order"]
        and a["status"] == "APPLIED" for a in audits)
    result = {"label": "PROVISIONAL_PAIRED_RERANKING_PILOT_DEV",
              "isolated_rerank_comparison_verified": isolated,
              "question_count": len(ids), "dataset_sha256": report["dataset_sha256"],
              "snapshot_sha256": report["snapshot_sha256"], "candidate_audit": audits,
              "note": "Same-run hybrid vs hybrid_reranked only. Unknown is not zero. Bounds are not confidence intervals.",
              "at_k": {}, "per_source": {}}
    for k in KS:
        result["at_k"][k] = {}
        for metric in METRICS:
            fixed = {qid for qid in ids if all(
                side[qid]["at_k"][kk]["metric_results"][metric]["status"] == "KNOWN"
                for side in (before, after) for kk in KS)}
            item = summarize(before, after, ids, k, metric)
            item["fixed_across_k"] = summarize(before, after, fixed, k, metric)
            result["at_k"][k][metric] = item
    for source in sorted({s for q in before.values() for s in q["source_keys"]}):
        selected = {qid for qid in ids if source in before[qid]["source_keys"]}
        result["per_source"][source] = {k: {m: summarize(before, after, selected, k, m)
                                                for m in METRICS} for k in KS}
    result["operations"] = {m: {key: report["modes"][m][key] for key in
                                      ("counts", "reranking_counts", "latency_success_ms", "latency_all_ms")}
                            for m in ("hybrid", "hybrid_reranked")}
    result["latency_note"] = "End-to-end observed latency, not isolated reranker cost; one pass, no statistical claim."
    return result


def markdown(result):
    lines = ["# So sánh riêng Hybrid trước/sau reranker", "", result["label"], "",
             "So sánh hai phương pháp trong cùng lượt chạy. Không dùng tập giao của cả bốn phương pháp.",
             "Mẫu cố định theo từng metric qua @5/@10/@20; không phải tất cả câu trong mẫu đều trả lời đúng.",
             "Không xác định được điểm thì giữ UNKNOWN, không đổi thành 0. Pilot_dev không phải test độc lập.", "",
             f"Kiểm tra cùng request, ứng viên, thứ tự RRF đầu vào và snapshot: {result['isolated_rerank_comparison_verified']}.", "",
             "| k | Metric | Mẫu cố định / tổng | Trước | Sau | Chênh lệch | Tăng / giảm / bằng |",
             "|---|---|---|---|---|---|---|"]
    fmt = lambda x: "chưa xác định" if x is None else f"{x:.6f}"
    for k, metrics in result["at_k"].items():
        for name, item in metrics.items():
            f = item["fixed_across_k"]
            lines.append(f"|{k}|{name}|{f['paired_count']}/{result['question_count']}|{fmt(f['before_mean'])}|{fmt(f['after_mean'])}|{fmt(f['delta_mean'])}|{len(f['wins'])}/{len(f['losses'])}/{len(f['ties'])}|")
    lines += ["", "Giá trị trên là tỷ lệ 0–1; chênh lệch ×100 là điểm phần trăm (trừ reciprocal rank).",
              "@20 cùng bộ 20 ứng viên nên Coverage/All-required/Hit không thể cải thiện chỉ bằng đổi thứ tự; reciprocal rank vẫn có thể đổi.",
              "", "## Chi tiết trên tập câu xác định được riêng tại mỗi k", ""]
    for k, metrics in result["at_k"].items():
        for name, item in metrics.items():
            lines += [f"- @{k} {name}: n={item['paired_count']}; tăng={item['wins']}; giảm={item['losses']}; chưa so được={item['excluded']}.",
                      f"  Khoảng chênh lệch trên toàn bộ {result['question_count']} câu: {item['full_scope_delta_bounds']}. Đây là biên do thiếu xác định, không phải khoảng tin cậy thống kê."]
            for row in item["per_question"]:
                if row["before"] != row["after"]:
                    lines.append(f"  {row['question_id']}: {row['before']} → {row['after']}.")
    lines += ["", "## Vận hành", "", "|Phương pháp|OK / NO_MATCH / FAILED|p50 ms|p95 ms|", "|---|---|---|---|"]
    for mode, op in result["operations"].items():
        c, latency = op["counts"], op["latency_success_ms"]
        lines.append(f"|{mode}|{c['OK']}/{c['NO_MATCH']}/{c['FAILED']}|{latency['p50']:.1f}|{latency['p95']:.1f}|")
    lines += ["", "Latency là toàn bộ lời gọi retrieval được đo, không phải chi phí riêng của cross-encoder; một lượt chạy chưa chứng minh tốc độ ổn định.",
              "Chi tiết từng nguồn, từng câu, mẫu cố định và mẫu tại mỗi k có trong JSON đi kèm."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    # Re-score saved responses using current approved gold and validated snapshots.
    import content_bench
    import content_core as core
    scored_path = args.out.with_name(args.out.stem + ".scored.json")
    report = content_bench.report_run(args.run_dir, scored_path)
    result = compare(report, core.lines(args.run_dir / "hybrid.jsonl"),
                     core.lines(args.run_dir / "hybrid_reranked.jsonl"))
    files = [Path(content_bench.__file__), Path(core.__file__), Path(__file__),
             args.run_dir / "manifest.json", args.run_dir / "hybrid.jsonl", args.run_dir / "hybrid_reranked.jsonl"]
    result["file_sha256"] = {str(p.resolve()): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    core.save(args.out, result)
    args.out.with_suffix(".md").write_text(markdown(result), encoding="utf-8")
    print(result["label"])
    print("isolated_rerank_comparison_verified:", result["isolated_rerank_comparison_verified"])
    print(args.out)


if __name__ == "__main__":
    main()
