"""CLI for chunk-independent source-span benchmark. See README.md (Vietnamese)."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import difflib
import io
import json
import logging
import os
import platform
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import content_core as core

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "project-reranking"))
MODES = ("bm25", "dense", "hybrid")


def sources_at(root=ROOT):
    result = {}
    for path in (root / "sources").glob("*.json"):
        source = core.load(path)
        n = core.normalize(source["raw"])
        core.require(
            source["raw_sha256"] == n["raw_sha256"]
            and source["normalized_sha256"] == n["sha256"]
            and source["text"] == n["text"]
            and source["raw_map"] == n["raw_map"],
            "Source artifact changed",
        )
        result[source["source_key"]] = source
    return result


def build_dataset():
    core.require(not (ROOT / "dataset.json").exists(), "Dataset already exists; refusing overwrite")
    pilot = ROOT / "pilot_original"
    manifest = core.load(pilot / "manifest.json")
    sources = {}
    for entry in manifest:
        key = entry["document_key"]
        raw = (pilot / "sources" / (key + ".md")).read_bytes().decode("utf-8")
        n = core.normalize(raw)
        core.require(n["raw_sha256"] == entry["sha256"], "Original pilot source hash mismatch")
        source = {
            "source_key": "pilot-" + key,
            "document_key": key,
            "raw": raw,
            **n,
            "normalized_sha256": n["sha256"],
            "origin": entry,
            "identity_status": "PILOT_BYTES_HASH_VERIFIED_LEGAL_STATUS_NOT_INDEPENDENTLY_VERIFIED",
        }
        sources[source["source_key"]] = source
        core.save(ROOT / "sources" / (key + ".json"), source)
    questions = core.lines(pilot / "questions.jsonl")
    gold = {g["question_id"]: g for g in core.lines(pilot / "gold.jsonl")}
    core.require(len(questions) == len(gold) == 30, "Expected 30 pilot questions")
    dataset = {
        "schema_version": "content-span-v1",
        "normalization_version": core.NORMALIZATION_VERSION,
        "offset_unit": "Unicode codepoints in sources/*.json text; half-open [start,end)",
        "split": "pilot_dev",
        "questions": [],
    }
    for q in questions:
        groups = []
        for g in gold[q["question_id"]]["required_evidence_groups"]:
            key = "pilot-" + g["document_key"]
            normalized_gold = core.normalize(g["gold_passage"])["text"]
            found = core.occurrences(sources[key]["text"], normalized_gold)
            groups.append(
                {
                    "group_id": g["group_id"],
                    "document_key": g["document_key"],
                    "locator": g["locator"],
                    "gold_passage": g["gold_passage"],
                    "alternatives": [
                        {
                            "alternative_id": "pilot-original",
                            "segments": [
                                {
                                    "source_key": key,
                                    "source": core.source_ref(sources[key]),
                                    "text": g["gold_passage"],
                                    "span": found[0] if len(found) == 1 else None,
                                    "candidate_spans": found,
                                    "alignment_status": "EXACT_UNIQUE"
                                    if len(found) == 1
                                    else "AMBIGUOUS"
                                    if found
                                    else "NO_EXACT_MATCH",
                                    "locator": g["locator"],
                                }
                            ],
                        }
                    ],
                    "review": {"status": "pending", "rationale": "Machine exact anchoring is not human approval"},
                }
            )
        dataset["questions"].append({**q, "required_evidence_groups": groups})
    core.validate_dataset(dataset, sources)
    core.save(ROOT / "dataset.json", dataset)
    return dataset


def prepare_alignment(snapshot_path, out):
    import legacy_support as legacy

    snapshot = core.load(snapshot_path)
    legacy.verify_snapshot(snapshot)
    sources = sources_at()
    bindings = core.bind_sources(sources, snapshot)
    aligned = {
        c["id"]: core.align_chunk(c, sources, bindings, snapshot["tables"]["document_blocks"])
        for c in snapshot["tables"]["retrieval_chunks"]
    }
    result = {
        "schema_version": "alignment-v1",
        "normalization_version": core.NORMALIZATION_VERSION,
        "snapshot_sha256": snapshot["sha256"],
        "bindings": bindings,
        "chunks": aligned,
        "sources": {k: core.source_ref(s) for k, s in sources.items()},
    }
    core.save(out, result)
    return result


def dataset():
    d = core.load(ROOT / "dataset.json")
    core.validate_dataset(d, sources_at())
    original = {q["question_id"]: q for q in core.lines(ROOT / "pilot_original/questions.jsonl")}
    core.require(
        len(d["questions"]) == 30 and {q["question_id"] for q in d["questions"]} == set(original),
        "Expected exact 30 pilot question IDs",
    )
    for q in d["questions"]:
        core.require(all(q[k] == v for k, v in original[q["question_id"]].items()), "Original question input changed")
    return d


def set_span(args):
    """Explicit human disambiguation; never marks a gold group approved by itself."""
    d = dataset()
    q = next(q for q in d["questions"] if q["question_id"] == args.question_id)
    g = next(g for g in q["required_evidence_groups"] if g["group_id"] == args.group_id)
    a = next(a for a in g["alternatives"] if a["alternative_id"] == args.alternative_id)
    seg = a["segments"][args.segment_index]
    s = sources_at()[seg["source_key"]]
    core.require(0 <= args.start < args.end <= len(s["text"]), "Invalid span")
    core.require(
        s["text"][args.start : args.end] == core.normalize(seg["text"])["text"],
        "Chosen span must contain exact normalized evidence; no fuzzy acceptance",
    )
    core.require(args.reviewer.strip() and args.reason.strip(), "Reviewer/reason required")
    seg.update(
        span=[args.start, args.end],
        alignment_status="HUMAN_VERIFIED",
        alignment_review={
            "reviewer": args.reviewer,
            "rationale": args.reason,
            "reviewed_at": datetime.now(UTC).isoformat(),
        },
    )
    g["review"] = {"status": "pending", "rationale": "Span changed; explicit content approval required"}
    backup = ROOT / "reviews" / ("dataset-before-" + core.digest(core.load(ROOT / "dataset.json")) + ".json")
    if not backup.exists():
        core.save(backup, core.load(ROOT / "dataset.json"))
    core.validate_dataset(d, sources_at())
    core.save(ROOT / "dataset.json", d)


def approve(args):
    d = dataset()
    q = next((q for q in d["questions"] if q["question_id"] == args.question_id), None)
    core.require(q is not None, "Unknown question")
    core.require(args.reviewer.strip() and args.reason.strip(), "Reviewer and reason required")
    for g in q["required_evidence_groups"]:
        for option in g["alternatives"]:
            for segment in option["segments"]:
                core.require(
                    segment.get("span") is not None
                    and segment["alignment_status"] in ("EXACT_UNIQUE", "HUMAN_VERIFIED"),
                    "Resolve gold span before approval",
                )
        g["review"] = {
            "status": "approved",
            "reviewer": args.reviewer,
            "rationale": args.reason,
            "reviewed_at": datetime.now(UTC).isoformat(),
            "payload_sha256": core.digest(core.review_payload(g)),
        }
    core.validate_dataset(d, sources_at())
    before = (ROOT / "dataset.json").read_bytes()
    backup = ROOT / "reviews" / ("dataset-before-" + core.sha(before.decode("utf-8")) + ".json")
    if not backup.exists():
        core.save(backup, json.loads(before))
    core.save(ROOT / "dataset.json", d)


def review_question(args):
    """Candidate output never changes gold or grants approval."""
    d, sources = dataset(), sources_at()
    q = next((q for q in d["questions"] if q["question_id"] == args.question_id), None)
    core.require(q, "Unknown question")
    snap = core.load(args.snapshot)
    bindings = core.bind_sources(sources, snap)
    pooled = {}
    if args.run_dir:
        for mode in MODES:
            for r in core.lines(Path(args.run_dir) / (mode + ".jsonl")):
                if r["question_id"] == q["question_id"]:
                    for e in (r.get("response") or {}).get("evidence", []):
                        pooled.setdefault(e["retrieval_chunk_id"], []).append({"mode": mode, "rank": e["rank"]})
    output = {"question": q, "status": "SUGGESTED_NOT_APPROVED", "snapshot_sha256": snap["sha256"], "groups": []}
    for g in q["required_evidence_groups"]:
        candidates = []
        keys = {s["source_key"] for a in g["alternatives"] for s in a["segments"]}
        for c in snap["tables"]["retrieval_chunks"]:
            binding = bindings.get(c["document_structure_id"], {})
            if binding.get("source_key") not in keys and c["id"] not in pooled:
                continue
            a = core.align_chunk(c, sources, bindings, snap["tables"]["document_blocks"])
            similarity = difflib.SequenceMatcher(
                None, core.normalize(g["gold_passage"])["text"], core.normalize(c["content"])["text"]
            ).ratio()
            candidates.append(
                {
                    "chunk_id": c["id"],
                    "content": c["content"],
                    "alignment": a,
                    "source_binding": binding,
                    "retrieved_by": pooled.get(c["id"], []),
                    "similarity_suggestion_only": similarity,
                }
            )
        candidates.sort(key=lambda c: c["similarity_suggestion_only"], reverse=True)
        output["groups"].append(
            {
                "group_id": g["group_id"],
                "candidates": candidates[:10] + [c for c in candidates[10:] if c["retrieved_by"]],
            }
        )
    core.save(args.out, output)


def validate_records(records, questions, mode, config, snapshot):
    import legacy_support as legacy

    legacy.validate_run(
        [{**r, "mode": "hybrid"} for r in records] if mode == "hybrid_reranked" else records,
        questions,
        "hybrid" if mode == "hybrid_reranked" else mode,
        config,
    )
    if mode == "hybrid_reranked":
        from src.applications.tillegal.retrieval.reranking_models import RerankedHybridRetrievalResponse

        for record in records:
            if record.get("response") is not None:
                RerankedHybridRetrievalResponse.model_validate(record["response"])
    chunks = legacy.verify_snapshot(snapshot)
    for r in records:
        for e in (r.get("response") or {}).get("evidence", []):
            c = chunks.get(e["retrieval_chunk_id"])
            core.require(
                c
                and e["content"] == c["content"]
                and e["source_document_id"] == c["source_document_id"]
                and e["document_structure_id"] == c["document_structure_id"]
                and e["content_sha256"] == core.sha(c["content"]),
                "Evidence/snapshot identity mismatch",
            )


def report_run(run_dir, out, official=False):
    import legacy_support as legacy

    run_dir = Path(run_dir)
    d, sources = dataset(), sources_at()
    meta = core.load(run_dir / "manifest.json")
    config = meta["config"]
    modes = tuple(meta.get("benchmark_variants", MODES))
    core.require(
        config["top_k"] == 20 and config["as_of_date"] == "2026-12-18" and config["allowed_usage_policies"],
        "Wrong comparison config",
    )
    snapshot = core.load(run_dir / "snapshot.before.json")
    legacy.verify_snapshot(snapshot)
    # Regenerate from actual snapshot each score; no stale trusted alignment cache.
    bindings = core.bind_sources(sources, snapshot)
    alignment = {
        c["id"]: core.align_chunk(c, sources, bindings, snapshot["tables"]["document_blocks"])
        for c in snapshot["tables"]["retrieval_chunks"]
    }
    questions = d["questions"]
    corpus_audit = legacy.audit(snapshot, config)
    eligible_source_keys = set()
    for binding in bindings.values():
        if binding.get("status") != "VERIFIED":
            continue
        src = next(s for s in snapshot["tables"]["source_documents"] if s["id"] == binding["source_document_id"])
        if (
            src.get("usage_policy") in config["allowed_usage_policies"]
            and (not src.get("effective_from") or src["effective_from"] <= config["as_of_date"])
            and (not src.get("effective_to") or src["effective_to"] >= config["as_of_date"])
        ):
            eligible_source_keys.add(binding["source_key"])
    runs = {m: core.lines(run_dir / (m + ".jsonl")) for m in modes}
    for m, records in runs.items():
        validate_records(records, questions, m, config, snapshot)
    verified_run = bool(meta.get("complete"))
    if verified_run:
        after = core.load(run_dir / "snapshot.after.json")
        legacy.verify_snapshot(after)
        verified_run = (
            snapshot["sha256"] == after["sha256"] == meta.get("snapshot_before") == meta.get("snapshot_after")
        )
    result = {
        "label": "PROVISIONAL_CONTENT_SPAN_PILOT_DEV",
        "report_schema_version": "per-metric-v2",
        "aggregation_note": (
            "Use metric_summary: separate known/unknown states and paired sample for each metric. "
            "Legacy provisional_paired_mean is retained only for compatibility. "
            "Full-scope bounds include all questions; FAILED never becomes a ranking zero."
        ),
        "split": "pilot_dev",
        "question_count": len(questions),
        "dataset_sha256": core.digest(d),
        "normalization_version": core.NORMALIZATION_VERSION,
        "snapshot_sha256": snapshot["sha256"],
        "snapshot_pre_post_equal": verified_run,
        "reproducibility_limit": (
            "Paginated REST, RLS-visible rows; equal endpoints do not prove absence of intermediate writes"
        ),
        "metric_note": (
            "Evidence-group coverage of this gold, not exhaustive recall; reciprocal group rank is not chunk MRR"
        ),
        "latency_scope": (
            "Measured search + contract validation/serialization; excludes disk writes and snapshot export. "
            "See warmup metadata."
        ),
        "alignment_status_counts": {
            s: sum(a["status"] == s for a in alignment.values()) for s in ("VERIFIED", "UNKNOWN")
        },
        "modes": {},
        "corpus_audit": corpus_audit,
        "source_bindings": bindings,
        "warmup": meta.get("warmup"),
        "model_preload_ms": meta.get("model_preload_ms"),
        "imported_old_startup_and_warmup_ms": meta.get("startup_and_warmup_ms"),
        "imported_old_warmup_all_successful": meta.get("warmup_all_successful"),
    }
    for m, records in runs.items():
        byid = {r["question_id"]: r for r in records}
        per_question = []
        for q in questions:
            r = byid[q["question_id"]]
            evaluated_question = q
            if not corpus_audit["same_eligible_index_membership"] or any(
                not any(all(s["source_key"] in eligible_source_keys for s in a["segments"]) for a in g["alternatives"])
                for g in q["required_evidence_groups"]
            ):
                # Preserve unresolved corpus/filter problems as unknown, not a ranking zero.
                import copy

                evaluated_question = copy.deepcopy(q)
                for g in evaluated_question["required_evidence_groups"]:
                    g["review"] = {"status": "pending"}
            per_question.append(
                {
                    "question_id": q["question_id"],
                    "source_keys": sorted(
                        {
                            seg["source_key"]
                            for g in q["required_evidence_groups"]
                            for a in g["alternatives"]
                            for seg in a["segments"]
                        }
                    ),
                    "operational_status": r["status"],
                    "error": r["error"],
                    "warnings": (r.get("response") or {}).get("warnings", []),
                    "at_k": {
                        str(k): core.score_question(evaluated_question, r, alignment, sources, k) for k in (5, 10, 20)
                    },
                    "corpus_eligibility_verified": evaluated_question is q,
                }
            )
        latencies = [r["latency_ms"] for r in records]
        success = [r["latency_ms"] for r in records if r["status"] != "FAILED"]
        counts = {s: sum(r["status"] == s for r in records) for s in ("OK", "NO_MATCH", "FAILED")}
        result["modes"][m] = {
            "counts": counts,
            "reranking_counts": {
                state: sum((r.get("response") or {}).get("reranking", {}).get("status") == state for r in records)
                for state in ("APPLIED", "FALLBACK", "SKIPPED_EMPTY", "FAILED")
            },
            "success_count": counts["OK"] + counts["NO_MATCH"],
            "success_rate": (counts["OK"] + counts["NO_MATCH"]) / len(questions),
            "error_rate": counts["FAILED"] / len(questions),
            "no_match_rate": counts["NO_MATCH"] / len(questions),
            "latency_all_ms": {"p50": legacy.percentile(latencies, 0.5), "p95": legacy.percentile(latencies, 0.95)},
            "latency_success_ms": {"p50": legacy.percentile(success, 0.5), "p95": legacy.percentile(success, 0.95)},
            "per_question": per_question,
            "at_k": {},
        }
    all_official = verified_run and all(core.approved(g) for q in questions for g in q["required_evidence_groups"])
    if "hybrid_reranked" in runs:
        all_official &= all(
            (r.get("response") or {}).get("reranking", {}).get("status") in ("APPLIED", "SKIPPED_EMPTY")
            for r in runs["hybrid_reranked"]
        )
    for k in (5, 10, 20):
        # Intersection of fully determined questions, shown explicitly alongside full denominator.
        paired = set.intersection(
            *(
                {
                    r["question_id"]
                    for r in result["modes"][m]["per_question"]
                    if r["at_k"][str(k)]["metrics"] is not None
                }
                for m in modes
            )
        )
        all_official &= len(paired) == len(questions)
        for m in modes:
            rows = result["modes"][m]["per_question"]

            def aggregate(selected):
                resolved = [r["at_k"][str(k)]["metrics"] for r in selected if r["question_id"] in paired]
                return {
                    "scope_count": len(selected),
                    "scored_count": len(resolved),
                    "unknown_count": sum(r["at_k"][str(k)]["status"] == "UNKNOWN" for r in selected),
                    "failed_count": sum(r["operational_status"] == "FAILED" for r in selected),
                    "paired_resolved_question_ids": [r["question_id"] for r in selected if r["question_id"] in paired],
                    "provisional_paired_mean": {
                        key: sum(v[key] for v in resolved) / len(resolved) for key in resolved[0]
                    }
                    if resolved
                    else None,
                    "full_scope_mean": None,
                }

            agg = aggregate(rows)
            agg["per_source"] = {key: aggregate([r for r in rows if key in r["source_keys"]]) for key in sources}
            result["modes"][m]["at_k"][str(k)] = agg
    result["official_eligible"] = bool(all_official)
    for k in ("5", "10", "20"):
        for m, mode in result["modes"].items():

            def per_metric_summary(selected):
                summary = {}
                for name in core.METRIC_NAMES:
                    paired_ids = set.intersection(
                        *(
                            {
                                q["question_id"]
                                for q in result["modes"][backend]["per_question"]
                                if q["at_k"][k]["metric_results"][name]["status"] == "KNOWN"
                            }
                            for backend in modes
                        )
                    )
                    fixed_ids = set.intersection(
                        *(
                            {
                                q["question_id"]
                                for q in result["modes"][backend]["per_question"]
                                if q["at_k"][kk]["metric_results"][name]["status"] == "KNOWN"
                            }
                            for backend in modes
                            for kk in ("5", "10", "20")
                        )
                    )
                    selected_paired = [q for q in selected if q["question_id"] in paired_ids]
                    selected_fixed = [q for q in selected if q["question_id"] in fixed_ids]
                    values = [q["at_k"][k]["metric_results"][name] for q in selected]
                    failed = sum(v["status"] == "FAILED" for v in values)
                    known = sum(v["status"] == "KNOWN" for v in values)

                    def mean(items):
                        return (
                            sum(q["at_k"][k]["metric_results"][name]["value"] for q in items) / len(items)
                            if items
                            else None
                        )

                    summary[name] = {
                        "scope_count": len(selected),
                        "known_count": known,
                        "unknown_count": sum(v["status"] == "UNKNOWN" for v in values),
                        "failed_count": failed,
                        "paired_count": len(selected_paired),
                        "paired_mean": mean(selected_paired),
                        "paired_question_ids": [q["question_id"] for q in selected_paired],
                        "fixed_across_k_paired_count": len(selected_fixed),
                        "fixed_across_k_paired_mean": mean(selected_fixed),
                        "fixed_across_k_question_ids": [q["question_id"] for q in selected_fixed],
                        "full_scope_bounds": [sum(v["bounds"][i] for v in values) / len(values) for i in (0, 1)]
                        if values and not failed
                        else None,
                        "full_scope_mean": sum(v["value"] for v in values) / len(values)
                        if values and known == len(values)
                        else None,
                    }
                return summary

            rows = mode["per_question"]
            item = mode["at_k"][k]
            item["metric_summary"] = per_metric_summary(rows)
            for key, source_report in item["per_source"].items():
                source_report["metric_summary"] = per_metric_summary([q for q in rows if key in q["source_keys"]])
    if official:
        core.require(
            all_official, "Official refused: all 30 questions/modes/k must be determined, approved, and corpus stable"
        )
        result["label"] = "OFFICIAL_CONTENT_SPAN_PILOT_DEV"
        for mode in result["modes"].values():
            for item in mode["at_k"].values():
                item["full_scope_mean"] = item["provisional_paired_mean"]
                for src in item["per_source"].values():
                    src["full_scope_mean"] = src["provisional_paired_mean"]
    core.save(out, result)
    header = [
        result["label"],
        "",
        "pilot_dev; not independent test. Unknown/FAILED are never scored as NO_MATCH.",
        "",
        "Per-metric v2. Bounds are uncertainty intervals, NOT statistical confidence intervals.",
        "",
        "| Mode | k | Metric | Known/full | Unknown | Paired n | Paired mean | Full 30 bounds |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for m, mode in result["modes"].items():
        for k, item in mode["at_k"].items():
            for name, value in item["metric_summary"].items():
                header.append(
                    "|"
                    + "|".join(
                        map(
                            str,
                            [
                                m,
                                k,
                                name,
                                f"{value['known_count']}/{value['scope_count']}",
                                value["unknown_count"],
                                value["paired_count"],
                                value["paired_mean"],
                                value["full_scope_bounds"],
                            ],
                        )
                    )
                    + "|"
                )
    header += ["", "Mean trên mẫu thiếu vẫn provisional. Xem fixed_across_k_paired_mean khi so k trên cùng mẫu."]
    if "hybrid_reranked" in result["modes"]:
        header += [
            "",
            "Reranking operational states: " + json.dumps(result["modes"]["hybrid_reranked"]["reranking_counts"]),
            "FALLBACK means original RRF order retained; never claim it is an APPLIED Cross-Encoder ranking.",
        ]
    Path(out).with_suffix(".md").write_text("\n".join(header), encoding="utf-8")
    return result


async def run_live(args):
    """Reuse branch service and old snapshot/validation helpers, not ID scorer."""
    import importlib.metadata

    from src.applications.tillegal.retrieval.contracts import RetrievalRequest, RetrievalResponse
    from src.applications.tillegal.retrieval.hybrid_models import HybridConfig, HybridRetrievalResponse
    from src.applications.tillegal.retrieval.reranking_models import RerankConfig, RerankedHybridRetrievalResponse
    from src.core.config import load_settings
    from src.integrations.embeddings.e5_query_encoder import E5QueryEncoder
    from src.retrieval_bootstrap import create_retrieval_service

    import legacy_support as legacy

    d = dataset()
    variants = MODES + (("hybrid_reranked",) if getattr(args, "rerank_model", None) else ())
    c = legacy.config(args.config)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)
    meta = {
        "complete": False,
        "benchmark_variants": list(variants),
        "retrieval_commit": "641cbbc5c89c28513f3359de00a33662e58a11a1",
        "config": c,
        "normalization_version": core.NORMALIZATION_VERSION,
        "dataset_sha256": core.digest(d),
        "provenance": core.load(ROOT / "provenance.json"),
        "python": platform.python_version(),
        "packages": {v.metadata["Name"]: v.version for v in importlib.metadata.distributions()},
        "started_at": datetime.now(UTC).isoformat(),
        "runner_sha256": legacy.file_hash(__file__),
        "source_core_sha256": legacy.file_hash(ROOT / "content_core.py"),
    }
    legacy.write(out / "manifest.json", meta)
    snapshot = legacy.export_snapshot(legacy.client())
    legacy.verify_snapshot(snapshot)
    audit = legacy.audit(snapshot, c)
    legacy.write(out / "snapshot.before.json", snapshot)
    legacy.write(out / "corpus-audit.json", audit)
    core.require(
        audit["same_eligible_index_membership"] and audit["eligible_chunk_count"] > 0, "Corpus/index membership differs"
    )
    meta["snapshot_before"] = snapshot["sha256"]
    meta["chunking_versions"] = snapshot["tables"]["document_structures"]
    path = Path(args.model)
    core.require(path.is_dir(), "Local checkpoint not found")
    meta["model_files"] = {p.relative_to(path).as_posix(): legacy.file_hash(p) for p in path.rglob("*") if p.is_file()}
    # Load the SAME encoder outside RetrievalService's 30s search deadline.
    # Do not launch timed-out model jobs then continue into MODEL_BUSY calls.
    start = time.perf_counter()
    encoder = E5QueryEncoder(path)
    encoder._get_model()  # pinned branch has no public preload; local-only loader, no encode/gold input.
    meta["model_preload_ms"] = (time.perf_counter() - start) * 1000
    service = create_retrieval_service(
        load_settings(environ=os.environ).supabase, dense_model_path=path, hybrid_config=HybridConfig(**c["hybrid"])
    )
    service._query_embedder = encoder  # branch-pinned injection; reuse one warmed model instance.
    services = {m: service for m in MODES}
    if "hybrid_reranked" in variants:
        rc = RerankConfig(
            enabled=True,
            model_path=Path(args.rerank_model),
            candidate_pool=20,
            inference_timeout_seconds=args.rerank_timeout,
            total_timeout_seconds=args.rerank_total_timeout,
        )
        reranked = create_retrieval_service(
            load_settings(environ=os.environ).supabase,
            dense_model_path=path,
            hybrid_config=HybridConfig(**c["hybrid"]),
            rerank_config=rc,
        )
        reranked._query_embedder = encoder
        started = time.perf_counter()
        reranked._pair_scorer._load()
        meta["reranker_preload_ms"] = (time.perf_counter() - started) * 1000
        meta["rerank_config"] = rc.model_dump(mode="json")
        meta["rerank_model_files"] = {
            p.relative_to(rc.model_path).as_posix(): legacy.file_hash(p)
            for p in rc.model_path.rglob("*")
            if p.is_file()
        }
        services["hybrid_reranked"] = reranked
    meta["warmup"] = []
    for m in variants:
        req = RetrievalRequest(
            query=d["questions"][0]["question"],
            mode="hybrid" if m == "hybrid_reranked" else m,
            top_k=20,
            as_of_date=c["as_of_date"],
            allowed_usage_policies=c["allowed_usage_policies"],
        )
        started = time.perf_counter()
        response = await services[m].search(req)
        meta["warmup"].append(
            {
                "mode": m,
                "latency_ms": (time.perf_counter() - started) * 1000,
                "response": response.model_dump(mode="json"),
            }
        )
        legacy.write(out / "manifest.json", meta)
        core.require(response.status != "FAILED", "Warmup failed; run aborted before measured requests")
        if m == "hybrid_reranked":
            core.require(
                response.reranking.status == "APPLIED", "Reranking warmup not APPLIED; refusing fallback benchmark"
            )
    for m in variants:
        (out / (m + ".jsonl")).touch()
    for index, q in enumerate(d["questions"]):
        for m in variants[index % len(variants) :] + variants[: index % len(variants)]:
            req = RetrievalRequest(
                query=q["question"],
                mode="hybrid" if m == "hybrid_reranked" else m,
                top_k=20,
                as_of_date=c["as_of_date"],
                allowed_usage_policies=c["allowed_usage_policies"],
            )
            started = time.perf_counter()
            try:
                response = await services[m].search(req)
                model = (
                    RerankedHybridRetrievalResponse
                    if m == "hybrid_reranked"
                    else HybridRetrievalResponse
                    if m == "hybrid"
                    else RetrievalResponse
                )
                data = model.model_validate(response.model_dump()).model_dump(mode="json")
                state, error = data["status"], data["error"]
            except Exception:
                data, state, error = (
                    None,
                    "FAILED",
                    {"code": "BOUNDARY_FAILURE", "message": "Details suppressed to protect credentials"},
                )
            record = {
                "question_id": q["question_id"],
                "mode": m,
                "request": req.model_dump(mode="json"),
                "response": data,
                "status": state,
                "error": error,
                "ranked_chunk_ids": [e["retrieval_chunk_id"] for e in data["evidence"]] if data else [],
                "latency_ms": (time.perf_counter() - started) * 1000,
            }
            with (out / (m + ".jsonl")).open("a", encoding="utf-8") as stream:
                stream.write(legacy.canonical(legacy.safe(record)) + "\n")
    after = legacy.export_snapshot(legacy.client())
    legacy.write(out / "snapshot.after.json", after)
    meta.update(complete=True, snapshot_after=after["sha256"])
    legacy.write(out / "manifest.json", meta)
    report_run(out, out / "report.provisional.json")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("build")
    sub.add_parser("check")
    a = sub.add_parser("align")
    a.add_argument("--snapshot", required=True)
    a.add_argument("--out", required=True)
    a = sub.add_parser("review")
    a.add_argument("--snapshot", required=True)
    a.add_argument("--question-id", required=True)
    a.add_argument("--run-dir")
    a.add_argument("--out", required=True)
    a = sub.add_parser("approve")
    a.add_argument("--question-id", required=True)
    a.add_argument("--reviewer", required=True)
    a.add_argument("--reason", required=True)
    a.add_argument("--confirm-reviewed", action="store_true", required=True)
    a = sub.add_parser("set-span")
    a.add_argument("--question-id", required=True)
    a.add_argument("--group-id", required=True)
    a.add_argument("--alternative-id", default="pilot-original")
    a.add_argument("--segment-index", type=int, default=0)
    a.add_argument("--start", type=int, required=True)
    a.add_argument("--end", type=int, required=True)
    a.add_argument("--reviewer", required=True)
    a.add_argument("--reason", required=True)
    a = sub.add_parser("score")
    a.add_argument("--run-dir", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--official", action="store_true")
    a = sub.add_parser("run")
    a.add_argument("--config", default=str(ROOT / "config.json"))
    a.add_argument("--model", required=True)
    a.add_argument("--rerank-model")
    a.add_argument("--rerank-timeout", type=float, default=10)
    a.add_argument("--rerank-total-timeout", type=float, default=40)
    a.add_argument("--out", required=True)
    a = sub.add_parser("export")
    a.add_argument("--out", required=True)
    args = p.parse_args()
    if args.command == "build":
        build_dataset()
    elif args.command == "check":
        d = dataset()
        print(
            json.dumps(
                {
                    "questions": len(d["questions"]),
                    "groups": sum(len(q["required_evidence_groups"]) for q in d["questions"]),
                    "approved_groups": sum(
                        core.approved(g) for q in d["questions"] for g in q["required_evidence_groups"]
                    ),
                }
            )
        )
    elif args.command == "align":
        prepare_alignment(args.snapshot, args.out)
    elif args.command == "review":
        review_question(args)
    elif args.command == "approve":
        approve(args)
    elif args.command == "set-span":
        set_span(args)
    elif args.command == "score":
        print(report_run(args.run_dir, args.out, args.official)["label"])
    elif args.command == "run":
        asyncio.run(run_live(args))
    elif args.command == "export":
        import legacy_support as legacy

        core.require(not Path(args.out).exists(), "Destination exists")
        legacy.write(args.out, legacy.export_snapshot(legacy.client()))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    logging.disable(logging.CRITICAL)
    live = len(sys.argv) > 1 and sys.argv[1] in ("run", "export")
    try:
        if live:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                main()
            print("Operation completed; inspect output files")
        else:
            main()
    except Exception as exc:
        if live:
            if "--out" in sys.argv:
                dest = Path(sys.argv[sys.argv.index("--out") + 1])
                target = dest / "failure.json" if dest.is_dir() else dest.with_suffix(".failure.json")
                if target.parent.exists() and not target.exists():
                    core.save(
                        target,
                        {
                            "status": "FAILED",
                            "code": "LIVE_OPERATION_FAILED",
                            "error_type": type(exc).__name__,
                            "message": "Secret-safe boundary: check config, read permissions, model and warmup",
                        },
                    )
            print("FAILED: see failure.json; no fabricated results or official score", file=sys.stderr)
        else:
            print("FAILED: " + str(exc), file=sys.stderr)
        raise SystemExit(2)
