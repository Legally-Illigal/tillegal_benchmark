"""Read-only pilot_dev benchmark; offline validation and scoring use stdlib only."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import importlib.metadata
import io
import json
import logging
import math
import os
import platform
import sys
import time
from datetime import UTC, datetime
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODES = ("bm25", "dense", "hybrid")
TABLES = (
    "source_documents",
    "document_structures",
    "document_nodes",
    "document_blocks",
    "retrieval_chunks",
    "sparse_indexes",
    "sparse_chunk_documents",
    "sparse_postings",
    "dense_indexes",
    "dense_chunk_embeddings",
)
sys.path.insert(0, str(ROOT / "project-reranking"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def safe(value):
    """Redact known process secrets and credential-like metadata keys before persistence."""
    if isinstance(value, dict):
        return {
            k: "[REDACTED]"
            if any(
                s in k.lower()
                for s in ("password", "secret", "authorization", "api_key", "service_role_key", "access_token")
            )
            else safe(v)
            for k, v in value.items()
        }
    if isinstance(value, (tuple, list)):
        return [safe(v) for v in value]
    if isinstance(value, str):
        for key, secret in os.environ.items():
            if len(secret) >= 8 and any(
                s in key.upper() for s in ("KEY", "TOKEN", "SECRET", "PASSWORD", "DATABASE_URL")
            ):
                value = value.replace(secret, "[REDACTED]")
    return value


def write(path, value):
    Path(path).write_text(
        json.dumps(safe(value), ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def write_rows(path, values):
    Path(path).write_text("".join(canonical(safe(v)) + "\n" for v in values), encoding="utf-8")


def dataset(gold_path=None):
    provenance = read(ROOT / "provenance.json")
    for name in ("questions.jsonl", "gold.jsonl", "evaluate.py", "manifest.json"):
        require(
            file_hash(ROOT / "pilot_original" / name) == provenance["pilot_files"][name], "Original pilot file changed"
        )
    questions = rows(ROOT / "pilot_original/questions.jsonl")
    gold = rows(gold_path or ROOT / "gold.reviewed.jsonl")
    qids = [q["question_id"] for q in questions]
    gids = [g["question_id"] for g in gold]
    require(len(qids) == 30 and len(set(qids)) == 30, "Expected exactly 30 unique pilot questions")
    require(len(gids) == 30 and set(gids) == set(qids), "Gold question IDs mismatch/duplicates")
    group_ids = []
    for q in questions:
        require(set(q) == {"question_id", "question", "as_of_date", "split"}, "Unexpected question fields")
        require(q["question"].strip() and q["split"] == "pilot_dev", "Invalid pilot question")
        require(q["as_of_date"] == "2026-12-18", "Unexpected simulated date")
    original = {g["question_id"]: g for g in rows(ROOT / "pilot_original/gold.jsonl")}
    for g in gold:
        groups = g["required_evidence_groups"]
        expected = original[g["question_id"]]["required_evidence_groups"]
        require(len(groups) == len(expected) > 0, "Evidence groups changed")
        for e, old in zip(groups, expected):
            for field in ("group_id", "document_key", "locator", "gold_passage"):
                require(e[field] == old[field], "Original evidence changed; create a versioned dataset instead")
            group_ids.append(e["group_id"])
            sets = e["acceptable_chunk_sets"]
            require(isinstance(sets, list), "Chunk sets must be a list")
            for alternative in sets:
                require(
                    isinstance(alternative, list)
                    and alternative
                    and all(isinstance(c, str) and c.strip() for c in alternative)
                    and len(set(alternative)) == len(alternative),
                    "Invalid AND chunk set",
                )
    require(len(group_ids) == len(set(group_ids)), "Duplicate group IDs")
    for entry in read(ROOT / "pilot_original/manifest.json"):
        require(
            file_hash(ROOT / "pilot_original/sources" / (entry["document_key"] + ".md")) == entry["sha256"],
            "Pilot source hash mismatch",
        )
    return questions, gold


def config(path):
    c = read(path)
    require(c["top_k"] == 20 and c["as_of_date"] == "2026-12-18", "Invalid benchmark top_k/date")
    require(c["hybrid"] == {"bm25_candidates": 20, "dense_candidates": 20, "rrf_k": 60}, "Unexpected hybrid config")
    policies = c["allowed_usage_policies"]
    require(
        isinstance(policies, list)
        and policies
        and all(isinstance(p, str) and p.strip() for p in policies)
        and len(set(policies)) == len(policies),
        "Fill allowed_usage_policies from actual source metadata",
    )
    return c


def client():
    from src.core.config import load_settings
    from supabase import ClientOptions, create_client

    settings = load_settings(environ=os.environ).supabase
    require(settings.is_configured, "Missing process Supabase configuration")
    return create_client(
        str(settings.url),
        settings.api_key.get_secret_value(),
        options=ClientOptions(persist_session=False, auto_refresh_token=False, postgrest_client_timeout=30),
    )


def export_snapshot(db):
    """All visible rows, including distractors/index membership/vectors. Never changes DB.

    Paginated REST reads are not transactionally atomic; equality of endpoint exports
    cannot rule out intervening changes. RLS visibility is another explicit limitation.
    """
    tables = {}
    for table in TABLES:
        result, offset = [], 0
        while True:
            page = db.table(table).select("*").order("id").range(offset, offset + 499).execute().data
            require(isinstance(page, list), "Snapshot returned invalid rows")
            result.extend(page)
            if not page:
                break
            offset += len(page)
        ids = [r["id"] for r in result]
        require(len(ids) == len(set(ids)), "Duplicate snapshot rows")
        tables[table] = sorted(result, key=lambda r: r["id"])
    return {
        "tables": tables,
        "sha256": digest(tables),
        "captured_at": datetime.now(UTC).isoformat(),
        "consistency": "BEST_EFFORT_PAGINATED_NOT_TRANSACTION_SNAPSHOT",
        "limitation": "RLS-visible rows only; pre/post equality does not prove no intermediate writes.",
    }


def verify_snapshot(snap):
    require(digest(snap["tables"]) == snap["sha256"], "Snapshot hash mismatch")
    chunks = snap["tables"]["retrieval_chunks"]
    require(len({c["id"] for c in chunks}) == len(chunks), "Duplicate snapshot chunk")
    for c in chunks:
        require(hashlib.sha256(c["content"].encode()).hexdigest() == c["content_sha256"], "Chunk content hash mismatch")
    return {c["id"]: c for c in chunks}


def audit(snapshot, c):
    """Separate observed corpus/parse/index/filter problems from ranking judgments."""
    chunks = verify_snapshot(snapshot)
    tables = snapshot["tables"]
    sources = {s["id"]: s for s in tables["source_documents"]}
    eligible = {
        sid
        for sid, s in sources.items()
        if s.get("usage_policy") in c["allowed_usage_policies"]
        and (not s.get("effective_from") or s["effective_from"] <= c["as_of_date"])
        and (not s.get("effective_to") or s["effective_to"] >= c["as_of_date"])
    }
    memberships = {}
    for kind, name, table in (
        ("sparse", "vbpl-bm25-unicode-v1", "sparse_chunk_documents"),
        ("dense", "vbpl-multilingual-e5-small-v1", "dense_chunk_embeddings"),
    ):
        indexes = [i for i in tables[kind + "_indexes"] if i["index_name"] == name]
        require(len(indexes) == 1 and indexes[0]["status"] == "READY", "Expected READY benchmark index missing")
        memberships[kind] = {
            r["retrieval_chunk_id"]
            for r in tables[table]
            if r[kind + "_index_id"] == indexes[0]["id"]
            and r["status"] == "INDEXED"
            and r["retrieval_chunk_id"] in chunks
            and chunks[r["retrieval_chunk_id"]]["source_document_id"] in eligible
        }
    details = []
    for entry in read(ROOT / "pilot_original/manifest.json"):
        matches = [
            s for s in sources.values() if entry["sha256"] in (s.get("raw_content_sha256"), s.get("raw_file_sha256"))
        ]
        details.append(
            {
                "document_key": entry["document_key"],
                "matching_source_ids": [s["id"] for s in matches],
                "diagnosis": "corpus_or_version_unresolved" if not matches else "inspect_metadata_and_parse",
                "sources": [
                    {
                        "id": s["id"],
                        "eligible": s["id"] in eligible,
                        "effective_from": s.get("effective_from"),
                        "effective_to": s.get("effective_to"),
                        "usage_policy": s.get("usage_policy"),
                        "null_dates_not_legal_verification": not s.get("effective_from"),
                        "chunk_count": sum(ch["source_document_id"] == s["id"] for ch in chunks.values()),
                    }
                    for s in matches
                ],
            }
        )
    return {
        "sources": details,
        "same_eligible_index_membership": memberships["sparse"] == memberships["dense"],
        "sparse_only": sorted(memberships["sparse"] - memberships["dense"]),
        "dense_only": sorted(memberships["dense"] - memberships["sparse"]),
        "eligible_chunk_count": len(memberships["sparse"]),
        "note": "Hash match is a candidate identity check; human source/version/locator review still required.",
    }


def suggest(snapshot, question_id=None, run_dir=None):
    chunks = verify_snapshot(snapshot)
    sources = {s["id"]: s for s in snapshot["tables"]["source_documents"]}
    manifest = {s["document_key"]: s for s in read(ROOT / "pilot_original/manifest.json")}
    _, gold = dataset()
    pooled = {}
    if run_dir:
        for mode in MODES:
            for r in rows(Path(run_dir) / (mode + ".jsonl")):
                for cid in r["ranked_chunk_ids"]:
                    pooled.setdefault((r["question_id"], cid), []).append(mode)
    output = []
    for g in gold:
        if question_id and g["question_id"] != question_id:
            continue
        for e in g["required_evidence_groups"]:
            candidates = []
            for cid, chunk in chunks.items():
                source = sources[chunk["source_document_id"]]
                sha_match = manifest[e["document_key"]]["sha256"] in (
                    source.get("raw_content_sha256"),
                    source.get("raw_file_sha256"),
                )
                similarity = SequenceMatcher(None, e["gold_passage"].casefold(), chunk["content"].casefold()).ratio()
                candidates.append(
                    {
                        "chunk_id": cid,
                        "content": chunk["content"],
                        "chunk_metadata": chunk.get("metadata"),
                        "node_id": chunk.get("node_id"),
                        "block_id": chunk.get("block_id"),
                        "document_structure_id": chunk["document_structure_id"],
                        "source": source,
                        "source_hash_matches_pilot": sha_match,
                        "text_similarity": similarity,
                        "retrieved_by": pooled.get((g["question_id"], cid), []),
                    }
                )
            candidates.sort(key=lambda r: (r["source_hash_matches_pilot"], r["text_similarity"]), reverse=True)
            selected = candidates[:10]
            selected_ids = {r["chunk_id"] for r in selected}
            selected += [r for r in candidates if r["retrieved_by"] and r["chunk_id"] not in selected_ids]
            output.append(
                {
                    "question_id": g["question_id"],
                    **e,
                    "status": "SUGGESTED_NOT_APPROVED",
                    "snapshot_sha256": snapshot["sha256"],
                    "candidates": selected,
                    "instruction": (
                        "Verify source/version, attached document scope, locator and full support. "
                        "Similarity is not approval."
                    ),
                }
            )
    require(output, "Unknown question ID")
    return output


def validate_approval(gold, snapshot, question_id=None):
    chunks = verify_snapshot(snapshot)
    for g in gold:
        if question_id and g["question_id"] != question_id:
            continue
        require(g.get("review_status") == "approved", "Question not approved: " + g["question_id"])
        for e in g["required_evidence_groups"]:
            require(e["acceptable_chunk_sets"], "Unmapped group: " + e["group_id"])
            review = e.get("review", {})
            require(
                review.get("status") == "approved"
                and review.get("reviewer")
                and review.get("reviewed_at")
                and review.get("rationale")
                and review.get("snapshot_sha256") == snapshot["sha256"],
                "Missing approval or snapshot mismatch: " + e["group_id"],
            )
            require(
                review.get("approved_sets_sha256") == digest(e["acceptable_chunk_sets"]),
                "Mapping changed since approval",
            )
            for alternative in e["acceptable_chunk_sets"]:
                require(all(cid in chunks for cid in alternative), "Approved ID absent from snapshot")


def metrics(ids, groups, k):
    """Same definitions as pilot evaluate.py: outside OR, inside AND."""

    def covered(group, n):
        return any(set(s) <= set(ids[:n]) for s in group["acceptable_chunk_sets"])

    count = sum(covered(e, k) for e in groups)
    first = next((n for n in range(1, min(k, len(ids)) + 1) if any(covered(e, n) for e in groups)), None)
    return {
        "coverage": count / len(groups),
        "all_required": int(count == len(groups)),
        "hit": int(count > 0),
        "reciprocal_first_complete_group_rank": 1 / first if first else 0,
    }


def percentile(values, p):
    if not values:
        return None
    values = sorted(values)
    position = (len(values) - 1) * p
    lo, hi = math.floor(position), math.ceil(position)
    return values[lo] + (values[hi] - values[lo]) * (position - lo)


def validate_run(records, questions, mode, c):
    by_id = {q["question_id"]: q for q in questions}
    require(
        len(records) == len(by_id) and {r["question_id"] for r in records} == set(by_id), "Run question IDs mismatch"
    )
    for r in records:
        ids = r["ranked_chunk_ids"]
        require(
            isinstance(ids, list)
            and len(ids) <= 20
            and len(ids) == len(set(ids))
            and all(isinstance(cid, str) and cid for cid in ids),
            "Invalid ranked chunk IDs",
        )
        require(r["mode"] == mode and r["status"] in ("OK", "NO_MATCH", "FAILED"), "Invalid mode/status")
        require(
            isinstance(r["latency_ms"], (int, float)) and math.isfinite(r["latency_ms"]) and r["latency_ms"] >= 0,
            "Invalid latency",
        )
        expected = {
            "query": by_id[r["question_id"]]["question"],
            "mode": mode,
            "top_k": 20,
            "as_of_date": c["as_of_date"],
            "allowed_usage_policies": c["allowed_usage_policies"],
        }
        require(r["request"] == expected, "Query/filter mismatch or leakage")
        require((r["status"] == "OK") == bool(ids), "Outcome/evidence mismatch")
        require((r["status"] == "FAILED") == bool(r.get("error")), "Outcome/error mismatch")
        response = r.get("response")
        if response is not None:
            require(all(response[key] == value for key, value in expected.items()), "Response context mismatch")
            require(response["status"] == r["status"] and response["error"] == r["error"], "Response status mismatch")
            require([e["retrieval_chunk_id"] for e in response["evidence"]] == ids, "Response ranking mismatch")
            require([e["rank"] for e in response["evidence"]] == list(range(1, len(ids) + 1)), "Non-contiguous ranks")
        else:
            require(r["status"] == "FAILED", "Successful call missing response")


def score(run_dir, gold_path, trial=False):
    questions, gold = dataset(gold_path)
    run_dir = Path(run_dir)
    meta = read(run_dir / "manifest.json")
    c = meta["config"]
    require(c["top_k"] == 20 and c["as_of_date"] == "2026-12-18" and c["allowed_usage_policies"], "Invalid run config")
    require(meta["questions_sha256"] == file_hash(ROOT / "pilot_original/questions.jsonl"), "Question version mismatch")
    snap = read(run_dir / "snapshot.before.json")
    chunks = verify_snapshot(snap)
    if not trial:
        require(meta["complete"] and meta["snapshot_before"] == meta["snapshot_after"], "Incomplete/changed corpus")
        after = read(run_dir / "snapshot.after.json")
        verify_snapshot(after)
        require(snap["sha256"] == after["sha256"] == meta["snapshot_before"], "Snapshot manifest mismatch")
        require(audit(snap, c)["same_eligible_index_membership"], "Index corpus membership differs")
        validate_approval(gold, snap)
    runs = {mode: rows(run_dir / (mode + ".jsonl")) for mode in MODES}
    for mode in MODES:
        validate_run(runs[mode], questions, mode, c)
        for r in runs[mode]:
            for e in (r.get("response") or {}).get("evidence", []):
                chunk = chunks.get(e["retrieval_chunk_id"])
                require(
                    chunk is not None
                    and chunk["content"] == e["content"]
                    and chunk["content_sha256"] == e["content_sha256"]
                    and chunk["source_document_id"] == e["source_document_id"],
                    "Evidence differs from corpus snapshot",
                )
    paired = set.intersection(*({r["question_id"] for r in runs[m] if r["status"] != "FAILED"} for m in MODES))
    if not trial:
        require(paired, "No common successful questions; quality cannot be scored")
    report = {
        "label": "TRIAL_NOT_OFFICIAL" if trial else "OFFICIAL_PILOT_DEV_CONDITIONAL_ON_SUCCESS",
        "split": "pilot_dev",
        "question_count": 30,
        "paired_success_count": len(paired),
        "gold_sha256": file_hash(gold_path),
        "reproducibility": snap["limitation"],
        "latency_scope": (
            "service.search wall time; includes encoding, RPC, hydration, checks and fusion; excludes warmup calls. "
            + (
                "All warmups succeeded, so lazy model load is excluded."
                if meta.get("warmup_all_successful")
                else "Warmup not fully successful: measured attempts may still include lazy model load."
            )
        ),
        "quality_scope": "Same paired successful questions for all modes; FAILED excluded, NO_MATCH scores zero.",
        "metric_note": "Reciprocal first complete evidence-group rank is NOT standard chunk MRR.",
        "modes": {},
    }
    for mode in MODES:
        by_id = {r["question_id"]: r for r in runs[mode]}
        latencies = [r["latency_ms"] for r in runs[mode]]
        successful = [r["latency_ms"] for r in runs[mode] if r["status"] != "FAILED"]
        result = {
            "counts": {s: sum(r["status"] == s for r in runs[mode]) for s in ("OK", "NO_MATCH", "FAILED")},
            "error_rate": sum(r["status"] == "FAILED" for r in runs[mode]) / 30,
            "latency_all_ms": {"p50": percentile(latencies, 0.5), "p95": percentile(latencies, 0.95)},
            "latency_success_ms": {"p50": percentile(successful, 0.5), "p95": percentile(successful, 0.95)},
            "per_question": [],
            "at_k": {},
        }
        for g in gold:
            r = by_id[g["question_id"]]
            ready = bool(
                g.get("review_status") == "approved"
                and all(e["acceptable_chunk_sets"] for e in g["required_evidence_groups"])
            )
            if ready:
                try:
                    validate_approval([g], snap)
                except ValueError:
                    ready = False
            result["per_question"].append(
                {
                    "question_id": g["question_id"],
                    "status": r["status"],
                    "error": r["error"],
                    "warnings": (r.get("response") or {}).get("warnings", []),
                    "diagnosis": "system_failure"
                    if r["status"] == "FAILED"
                    else "mapping_pending"
                    if not ready
                    else "needs_corpus_parse_index_filter_review_before_ranking",
                    "metrics": {
                        str(k): metrics(r["ranked_chunk_ids"], g["required_evidence_groups"], k) for k in (5, 10, 20)
                    }
                    if ready and g["question_id"] in paired
                    else None,
                }
            )
        for k in (5, 10, 20):
            eligible = [r for r in result["per_question"] if r["metrics"] is not None]

            def mean(items):
                return (
                    {
                        key: sum(r["metrics"][str(k)][key] for r in items) / len(items)
                        for key in items[0]["metrics"][str(k)]
                    }
                    if items
                    else None
                )

            source_ids = sorted({e["document_key"] for g in gold for e in g["required_evidence_groups"]})
            source_questions = {
                s: {
                    g["question_id"] for g in gold if any(e["document_key"] == s for e in g["required_evidence_groups"])
                }
                for s in source_ids
            }
            result["at_k"][str(k)] = {
                "n": len(eligible),
                "mean": mean(eligible),
                "per_source": {
                    s: {
                        "n": len([r for r in eligible if r["question_id"] in source_questions[s]]),
                        "mean": mean([r for r in eligible if r["question_id"] in source_questions[s]]),
                    }
                    for s in source_ids
                },
            }
        report["modes"][mode] = result
    write(run_dir / ("report.trial.json" if trial else "report.json"), report)
    lines = [
        report["label"],
        "",
        "pilot_dev: 30 questions; not an independent test. New test required after tuning.",
        "",
        "|mode|k|n paired+approved|Coverage|All-required|Hit|reciprocal first complete group|p50 ms|p95 ms|errors|",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for mode, result in report["modes"].items():
        for k, item in result["at_k"].items():
            values = item["mean"] or dict.fromkeys(
                ("coverage", "all_required", "hit", "reciprocal_first_complete_group_rank")
            )
            lines.append(
                "|"
                + "|".join(
                    map(
                        str,
                        [
                            mode,
                            k,
                            item["n"],
                            *values.values(),
                            result["latency_success_ms"]["p50"],
                            result["latency_success_ms"]["p95"],
                            result["counts"]["FAILED"],
                        ],
                    )
                )
                + "|"
            )
    lines += ["", report["latency_scope"], report["quality_scope"], report["reproducibility"], report["metric_note"]]
    (run_dir / ("report.trial.md" if trial else "report.md")).write_text("\n".join(lines), encoding="utf-8")
    return report


async def run(args):
    questions, _ = dataset()
    c = config(args.config)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)
    manifest = {
        "complete": False,
        "config": c,
        "questions_sha256": file_hash(ROOT / "pilot_original/questions.jsonl"),
        "provenance": read(ROOT / "provenance.json"),
        "python": platform.python_version(),
        "benchmark_code_sha256": file_hash(ROOT / "bench.py"),
        "project_files_sha256": digest(
            {p.relative_to(ROOT / "project").as_posix(): file_hash(p) for p in (ROOT / "project/src").rglob("*.py")}
        ),
        "packages": {d.metadata["Name"]: d.version for d in importlib.metadata.distributions()},
        "started_at": datetime.now(UTC).isoformat(),
    }
    write(out / "manifest.json", manifest)
    from src.applications.tillegal.retrieval.contracts import RetrievalRequest, RetrievalResponse
    from src.applications.tillegal.retrieval.hybrid_models import HybridConfig, HybridRetrievalResponse
    from src.core.config import load_settings
    from src.retrieval_bootstrap import create_retrieval_service

    db = client()
    before = export_snapshot(db)
    verify_snapshot(before)
    write(out / "snapshot.before.json", before)
    audit_result = audit(before, c)
    write(out / "corpus-audit.json", audit_result)
    require(
        audit_result["same_eligible_index_membership"] and audit_result["eligible_chunk_count"] > 0,
        "Indexes do not cover the same nonempty eligible corpus",
    )
    manifest["snapshot_before"] = before["sha256"]
    model_path = Path(args.model)
    require(model_path.is_dir(), "Local E5 checkpoint directory missing")
    manifest["model_files"] = {
        p.relative_to(model_path).as_posix(): file_hash(p) for p in model_path.rglob("*") if p.is_file()
    }
    start = time.perf_counter()
    service = create_retrieval_service(
        load_settings(environ=os.environ).supabase,
        dense_model_path=model_path,
        hybrid_config=HybridConfig(**c["hybrid"]),
    )
    # E5 loads lazily. Warm all modes once with the first real question, no gold input.
    warmup = []
    for mode in MODES:
        req = RetrievalRequest(
            query=questions[0]["question"],
            mode=mode,
            top_k=20,
            as_of_date=c["as_of_date"],
            allowed_usage_policies=c["allowed_usage_policies"],
        )
        warmup.append((await service.search(req)).model_dump(mode="json"))
    manifest["startup_and_warmup_ms"] = (time.perf_counter() - start) * 1000
    manifest["warmup_all_successful"] = all(r["status"] != "FAILED" for r in warmup)
    write(out / "warmup.json", warmup)
    write(out / "manifest.json", manifest)
    for mode in MODES:
        (out / (mode + ".jsonl")).touch()
    for i, q in enumerate(questions):
        # Rotate order to reduce systematic cache/order bias; no retries.
        for mode in MODES[i % 3 :] + MODES[: i % 3]:
            req = RetrievalRequest(
                query=q["question"],
                mode=mode,
                top_k=20,
                as_of_date=c["as_of_date"],
                allowed_usage_policies=c["allowed_usage_policies"],
            )
            start = time.perf_counter()
            try:
                response = await service.search(req)
                model = HybridRetrievalResponse if mode == "hybrid" else RetrievalResponse
                data = model.model_validate(response.model_dump()).model_dump(mode="json")
                status, error = data["status"], data["error"]
            except Exception:
                data, status = None, "FAILED"
                error = {
                    "category": "BENCHMARK_BOUNDARY",
                    "code": "UNEXPECTED_SERVICE_FAILURE",
                    "stage": "search",
                    "message": "Exception detail suppressed to protect credentials; no result scored.",
                }
            record = {
                "question_id": q["question_id"],
                "mode": mode,
                "request": req.model_dump(mode="json"),
                "status": status,
                "error": error,
                "response": data,
                "ranked_chunk_ids": [e["retrieval_chunk_id"] for e in data["evidence"]] if data else [],
                "latency_ms": (time.perf_counter() - start) * 1000,
            }
            with (out / (mode + ".jsonl")).open("a", encoding="utf-8") as stream:
                stream.write(canonical(safe(record)) + "\n")
    after = export_snapshot(db)
    write(out / "snapshot.after.json", after)
    manifest.update(snapshot_after=after["sha256"], complete=True)
    write(out / "manifest.json", manifest)
    score(out, ROOT / "gold.reviewed.jsonl", trial=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    export = sub.add_parser("export")
    export.add_argument("--out", required=True)
    suggestions = sub.add_parser("suggest")
    suggestions.add_argument("--snapshot", required=True)
    suggestions.add_argument("--question-id")
    suggestions.add_argument("--run-dir")
    suggestions.add_argument("--out", required=True)
    approve = sub.add_parser("approve", help="Human attestation after reviewing every alternative of this question")
    approve.add_argument("--snapshot", required=True)
    approve.add_argument("--question-id", required=True)
    approve.add_argument("--reviewer", required=True)
    approve.add_argument("--rationale", required=True)
    approve.add_argument("--confirm-reviewed", action="store_true", required=True)
    validate = sub.add_parser("validate-gold")
    validate.add_argument("--snapshot", required=True)
    validate.add_argument("--question-id")
    runner = sub.add_parser("run")
    runner.add_argument("--config", default=str(ROOT / "config.json"))
    runner.add_argument("--model", required=True)
    runner.add_argument("--out", required=True)
    scorer = sub.add_parser("score")
    scorer.add_argument("--run-dir", required=True)
    scorer.add_argument("--gold", default=str(ROOT / "gold.reviewed.jsonl"))
    scorer.add_argument("--trial", action="store_true")
    args = parser.parse_args()
    if args.command == "check":
        questions, gold = dataset()
        print(
            canonical(
                {
                    "questions": len(questions),
                    "groups": sum(len(g["required_evidence_groups"]) for g in gold),
                    "unmapped": sum(
                        not e["acceptable_chunk_sets"] for g in gold for e in g["required_evidence_groups"]
                    ),
                    "date": "2026-12-18 simulated",
                    "split": "pilot_dev",
                }
            )
        )
    elif args.command == "export":
        require(not Path(args.out).exists(), "Export destination already exists")
        write(args.out, export_snapshot(client()))
    elif args.command == "suggest":
        write(args.out, suggest(read(args.snapshot), args.question_id, args.run_dir))
    elif args.command in ("approve", "validate-gold"):
        _, gold = dataset()
        snapshot = read(args.snapshot)
        verify_snapshot(snapshot)
        require(not args.question_id or any(g["question_id"] == args.question_id for g in gold), "Unknown question ID")
        if args.command == "approve":
            require(args.reviewer.strip() and args.rationale.strip(), "Reviewer and rationale required")
            for g in gold:
                if g["question_id"] == args.question_id:
                    g["review_status"] = "approved"
                    for e in g["required_evidence_groups"]:
                        e["review"] = {
                            "status": "approved",
                            "reviewer": args.reviewer,
                            "rationale": args.rationale,
                            "reviewed_at": datetime.now(UTC).isoformat(),
                            "snapshot_sha256": snapshot["sha256"],
                            "approved_sets_sha256": digest(e["acceptable_chunk_sets"]),
                        }
            validate_approval(gold, snapshot, args.question_id)
            write_rows(ROOT / "gold.reviewed.jsonl", gold)
        else:
            validate_approval(gold, snapshot, args.question_id)
        print("Gold validation passed for " + (args.question_id or "all 30 questions"))
    elif args.command == "run":
        asyncio.run(run(args))
    elif args.command == "score":
        report = score(args.run_dir, args.gold, args.trial)
        print(report["label"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    logging.disable(logging.CRITICAL)
    try:
        # Suppress SDK stdout/stderr only for live operations, never exception payloads.
        if len(sys.argv) > 1 and sys.argv[1] in ("run", "export"):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                main()
            print("Operation completed; inspect output files.")
        else:
            main()
    except Exception as exc:
        if len(sys.argv) > 1 and sys.argv[1] in ("run", "export"):
            if "--out" in sys.argv:
                target = Path(sys.argv[sys.argv.index("--out") + 1])
                failure_path = target / "failure.json" if target.is_dir() else target.with_suffix(".failure.json")
                if failure_path.parent.exists() and not failure_path.exists():
                    write(
                        failure_path,
                        {
                            "status": "FAILED",
                            "code": "BENCHMARK_OPERATION_FAILED",
                            "error_type": type(exc).__name__,
                            "detail": "Suppressed; check environment, model, config and snapshot access.",
                        },
                    )
            print(
                "FAILED: configuration, model, snapshot or service unavailable. "
                "Check process environment and read permissions. No official score produced.",
                file=sys.stderr,
            )
        else:
            print("FAILED: " + safe(str(exc)), file=sys.stderr)
        raise SystemExit(2)
