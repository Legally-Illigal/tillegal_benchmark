"""Synthetic tests; never written into real gold or passed off as retrieval runs."""

import json
from types import SimpleNamespace

import pytest


def require_local_baseline():
    if not (cli.ROOT / "imports/baseline-01/snapshot.before.json").is_file():
        pytest.skip("Optional historical database snapshot is not distributed")

import content_bench as cli
import content_core as c


def source(raw="Không xây nhà nếu nguy hiểm; trừ trường hợp X.", key="s"):
    n = c.normalize(raw)
    return {**n, "raw": raw, "source_key": key, "normalized_sha256": n["sha256"]}


def group(s, spans=None):
    spans = spans or [[0, len(s["text"])]]
    g = {
        "group_id": "g",
        "alternatives": [
            {
                "alternative_id": "one",
                "segments": [
                    {
                        "source_key": s["source_key"],
                        "source": c.source_ref(s),
                        "span": [a, b],
                        "text": s["text"][a:b],
                        "alignment_status": "EXACT_UNIQUE",
                    }
                    for a, b in spans
                ],
            }
        ],
    }
    return approve(g)


def approve(g):
    g["review"] = {
        "status": "approved",
        "reviewer": "synthetic",
        "rationale": "test only",
        "reviewed_at": "test",
        "payload_sha256": c.digest(c.review_payload(g)),
    }
    return g


def chunk(content, cid="a", structure="st", metadata=None):
    return {
        "id": cid,
        "content": content,
        "document_structure_id": structure,
        "source_document_id": "db",
        "metadata": metadata or {},
        "content_sha256": c.sha(content),
    }


def binding(key="s"):
    return {"st": {"status": "VERIFIED", "source_key": key, "source_document_id": "db"}}


def test_one_complete_chunk_and_uuid_invariance():
    s = source()
    g = group(s)
    a = c.align_chunk(chunk(s["raw"]), {"s": s}, binding())
    b = c.align_chunk(chunk(s["raw"], "entirely-new-uuid"), {"s": s}, binding())
    assert c.group_status(g, [a], {"s": s})["status"] == "VERIFIED_SUFFICIENT"
    q = {"required_evidence_groups": [g]}

    def score(cid, alignment):
        rec = {"status": "OK", "response": {"evidence": [{"retrieval_chunk_id": cid, "rank": 1, "content": s["raw"]}]}}
        return c.score_question(q, rec, {cid: alignment}, {"s": s}, 5)["metrics"]

    assert score("a", a) == score("entirely-new-uuid", b)


def test_two_chunks_union_and_missing_exception():
    s = source()
    g = group(s)
    text = s["text"]
    boundary = text.index("trừ")
    first = c.align_chunk(chunk(text[:boundary].rstrip()), {"s": s}, binding())
    second = c.align_chunk(chunk(text[boundary:], "b"), {"s": s}, binding())
    assert c.group_status(g, [first], {"s": s})["status"] == "INSUFFICIENT"
    assert c.group_status(g, [first, second], {"s": s})["status"] == "VERIFIED_SUFFICIENT"
    # Use a split inside a word to demonstrate exact contiguous coverage without invented glue.
    cut = text.index("hiểm") + 2
    a = c.align_chunk(chunk(text[:cut]), {"s": s}, binding())
    b = c.align_chunk(chunk(text[cut:], "b"), {"s": s}, binding())
    assert c.group_status(g, [a, b], {"s": s})["status"] == "VERIFIED_SUFFICIENT"
    detail = c.group_status(g, [first], {"s": s})["alternatives"][0]["segments"][0]
    assert "trừ" in "".join(detail["missing_text"])


def test_overlap_never_double_counts():
    s = source("abcdefghij")
    g = group(s)
    a = c.align_chunk(chunk("abcdefg"), {"s": s}, binding())
    b = c.align_chunk(chunk("defghij", "b"), {"s": s}, binding())
    result = c.group_status(g, [a, a, b], {"s": s})
    assert result["alternatives"][0]["segments"][0]["covered_character_fraction"] == 1
    assert c.merge([[0, 7], [3, 10], [0, 7]]) == [[0, 10]]


def test_same_words_other_source_and_version_rejected():
    s = source()
    other = source(s["raw"], "other")
    a = c.align_chunk(chunk(s["raw"]), {"s": s, "other": other}, binding("other"))
    assert c.group_status(group(s), [a], {"s": s})["status"] == "INSUFFICIENT"
    b = c.align_chunk(chunk(s["raw"], structure="new-version"), {"s": s}, binding())
    assert b["status"] == "UNKNOWN"


def test_repeated_text_is_ambiguous_without_validated_position():
    s = source("Lặp lại. Khác. Lặp lại.")
    a = c.align_chunk(chunk("Lặp lại."), {"s": s}, binding())
    assert a["status"] == "UNKNOWN" and a["reason"] == "REPEATED_BODY_AMBIGUOUS"
    ch = chunk("Lặp lại.")
    ch["block_id"] = "b1"
    block = {"document_structure_id": "st", "block_id": "b1", "content": "Lặp lại.", "start_offset": 0, "end_offset": 8}
    b = c.align_chunk(ch, {"s": s}, binding(), [block])
    assert b["status"] == "VERIFIED" and b["spans"] == [[0, 8]]


def test_breadcrumb_cannot_supply_missing_evidence():
    s = source("Không xây nhà. Nội dung khác.")
    ch = chunk("Không xây nhà. > Nội dung khác.", metadata={"breadcrumb": "Không xây nhà."})
    a = c.align_chunk(ch, {"s": s}, binding())
    g = group(s, [[0, len("Không xây nhà.")]])
    assert a["body"] == "Nội dung khác."
    assert c.group_status(g, [a], {"s": s})["status"] == "INSUFFICIENT"


def test_markdown_whitespace_nfc_trace_preserves_legal_words():
    raw = "## **Điều 4.**\r\nKhông   xây<br>nhà; trừ 2 trường hợp &amp; ngoại lệ."
    n = c.normalize(raw)
    assert n["text"] == "Điều 4. Không xây nhà; trừ 2 trường hợp & ngoại lệ."
    assert c.normalize("Không")["text"] == "Không"
    pos = n["text"].index("Không")
    a, b = n["raw_map"][pos]
    assert raw[a:b] == "K"
    assert n["raw_sha256"] != n["sha256"]


def test_fuzzy_ocr_never_accepted():
    s = source("Không xây nhà.")
    a = c.align_chunk(chunk("Không xây nhả."), {"s": s}, binding())
    assert a["status"] == "UNKNOWN"
    assert c.group_status(group(s), [a], {"s": s})["status"] == "UNKNOWN"


def test_or_and_and_multisource():
    s = source("abcdefghij")
    other = source("12345", "t")
    g = group(s, [[0, 3], [7, 10]])
    a = c.align_chunk(chunk("abc"), {"s": s}, binding())
    b = c.align_chunk(chunk("hij", "b"), {"s": s}, binding())
    assert c.group_status(g, [a], {"s": s})["status"] == "INSUFFICIENT"
    assert c.group_status(g, [a, b], {"s": s})["status"] == "VERIFIED_SUFFICIENT"
    g["alternatives"].append({"alternative_id": "other", "segments": group(other)["alternatives"][0]["segments"]})
    approve(g)
    t = c.align_chunk(chunk("12345"), {"t": other}, binding("t"))
    assert c.group_status(g, [t], {"s": s, "t": other})["status"] == "VERIFIED_SUFFICIENT"


def test_failed_no_match_and_unknown_are_different():
    s = source()
    q = {"required_evidence_groups": [group(s)]}
    failed = c.score_question(q, {"status": "FAILED"}, {}, {"s": s}, 5)
    empty = c.score_question(q, {"status": "NO_MATCH", "response": {"evidence": []}}, {}, {"s": s}, 5)
    q["required_evidence_groups"][0]["review"] = {"status": "pending"}
    unknown = c.score_question(q, {"status": "NO_MATCH", "response": {"evidence": []}}, {}, {"s": s}, 5)
    assert failed["status"] == "FAILED" and failed["metrics"] is None
    assert empty["status"] == "INSUFFICIENT" and empty["metrics"]["hit"] == 0
    assert unknown["status"] == "UNKNOWN" and unknown["metrics"] is None


def test_earlier_ambiguous_rank_does_not_fake_rr():
    s = source("abc xyz abc")
    g = group(s, [[0, 3]])
    unknown = {"chunk_id": "u", "status": "UNKNOWN", "source_key": "s", "spans": []}
    known = {"chunk_id": "v", "status": "VERIFIED", "source_key": "s", "spans": [[0, 3]], "body": "abc"}
    r = {
        "status": "OK",
        "response": {
            "evidence": [
                {"retrieval_chunk_id": "u", "rank": 1, "content": "abc"},
                {"retrieval_chunk_id": "v", "rank": 2, "content": "abc"},
            ]
        },
    }
    scored = c.score_question({"required_evidence_groups": [g]}, r, {"u": unknown, "v": known}, {"s": s}, 5)
    assert scored["status"] == "UNKNOWN" and scored["first_verified_complete_group_rank"] == 2
    assert scored["metric_bounds"]["coverage"] == [1, 1]


def test_no_arbitrary_join_or_chunk_offset_trust():
    s = source("Không xây nhà. Đoạn giữa. Được sửa nhà.")
    ch = chunk("Không xây nhà. Được sửa nhà.")
    ch.update(start_offset=0, end_offset=len(s["raw"]))
    assert c.align_chunk(ch, {"s": s}, binding())["status"] == "UNKNOWN"


def test_source_identity_uses_parsed_markdown_hash_not_pdf():
    s = source("**Nội dung**")
    snap = {
        "tables": {
            "source_documents": [{"id": "db", "raw_file_sha256": "different-pdf-hash"}],
            "document_structures": [{"id": "st", "source_document_id": "db", "content_sha256": s["raw_sha256"]}],
        }
    }
    assert c.bind_sources({"s": s}, snap)["st"]["method"] == "PARSED_MARKDOWN_SHA256_EXACT"
    snap["tables"]["document_structures"][0]["content_sha256"] = "different"
    assert c.bind_sources({"s": s}, snap)["st"]["status"] == "UNRESOLVED_SOURCE_VERSION"
    snap["tables"]["source_documents"][0]["raw_content"] = "Nội dung"
    assert c.bind_sources({"s": s}, snap)["st"]["method"] == "FULL_NORMALIZED_SOURCE_EQUIVALENT"


def test_approval_invalidated_when_spans_change():
    s = source()
    g = group(s)
    assert c.approved(g)
    g["alternatives"][0]["segments"][0]["span"][0] = 1
    assert not c.approved(g)


def test_real_pilot_counts_source_hash_and_ambiguous_gold():
    d = cli.dataset()
    assert len(d["questions"]) == 30
    assert sum(len(q["required_evidence_groups"]) for q in d["questions"]) == 41
    segments = [
        s
        for q in d["questions"]
        for g in q["required_evidence_groups"]
        for a in g["alternatives"]
        for s in a["segments"]
    ]
    sources = cli.sources_at()
    original_matches = [
        c.occurrences(sources[s["source_key"]]["text"], c.normalize(s["text"])["text"]) for s in segments
    ]
    assert sum(len(matches) == 1 for matches in original_matches) == 40
    assert sum(len(matches) > 1 for matches in original_matches) == 1


def test_real_import_reports_unknown_not_fake_zero(tmp_path, monkeypatch):
    require_local_baseline()
    d = json.loads(json.dumps(cli.dataset()))
    for q in d["questions"]:
        for g in q["required_evidence_groups"]:
            g["review"] = {"status": "pending"}
    monkeypatch.setattr(cli, "dataset", lambda: d)
    result = cli.report_run(cli.ROOT / "imports/baseline-01", tmp_path / "report.json")
    assert result["modes"]["bm25"]["counts"]["OK"] == 30
    assert result["modes"]["dense"]["counts"]["FAILED"] == 14
    for mode in result["modes"].values():
        assert mode["at_k"]["5"]["scored_count"] == 0
        assert mode["at_k"]["5"]["full_scope_mean"] is None
    with pytest.raises(ValueError, match="Official refused"):
        cli.report_run(cli.ROOT / "imports/baseline-01", tmp_path / "official.json", True)


def test_real_alignment_matches_tl17_body_and_excludes_breadcrumb():
    require_local_baseline()
    snap = c.load(cli.ROOT / "imports/baseline-01/snapshot.before.json")
    sources = cli.sources_at()
    bind = c.bind_sources(sources, snap)
    ch = next(ch for ch in snap["tables"]["retrieval_chunks"] if ch["id"] == "f2b7c118-32b2-47b0-b1df-d8d21f392d4d")
    a = c.align_chunk(ch, sources, bind, snap["tables"]["document_blocks"])
    assert a["status"] == "VERIFIED" and a["method"] == "EXACT_UNIQUE_BODY"
    assert not a["body"].startswith("Quyết định")


def test_full_gold_multigroup_metrics():
    s = source("abcdefghij")
    g1 = group(s, [[0, 3]])
    g2 = group(s, [[7, 10]])
    g2["group_id"] = "g2"
    approve(g2)
    a = c.align_chunk(chunk("abc"), {"s": s}, binding())
    b = c.align_chunk(chunk("hij", "b"), {"s": s}, binding())
    q = {"required_evidence_groups": [g1, g2]}
    rec = {
        "status": "OK",
        "response": {
            "evidence": [
                {"retrieval_chunk_id": "a", "rank": 1, "content": "abc"},
                {"retrieval_chunk_id": "b", "rank": 2, "content": "hij"},
            ]
        },
    }
    result = c.score_question(q, rec, {"a": a, "b": b}, {"s": s}, 1)
    assert result["metrics"] == {
        "coverage": 0.5,
        "all_required": 0,
        "hit": 1,
        "reciprocal_first_complete_group_rank": 1,
    }
    assert c.score_question(q, rec, {"a": a, "b": b}, {"s": s}, 5)["metrics"]["coverage"] == 1


def test_set_span_and_approve_never_need_chunk_ids(tmp_path, monkeypatch):
    original_root = cli.ROOT
    d = cli.dataset()
    c.save(tmp_path / "dataset.json", d)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "dataset", lambda: c.load(tmp_path / "dataset.json"))
    monkeypatch.setattr(cli, "sources_at", lambda: cli_source_copy(original_root))
    args = SimpleNamespace(
        question_id="TL-9-08",
        group_id="TL-9-08-9-1-a",
        alternative_id="pilot-original",
        segment_index=0,
        start=13323,
        end=13396,
        reviewer="synthetic-test",
        reason="fixture only",
    )
    cli.set_span(args)
    updated = c.load(tmp_path / "dataset.json")
    q = next(q for q in updated["questions"] if q["question_id"] == "TL-9-08")
    g = next(g for g in q["required_evidence_groups"] if g["group_id"] == "TL-9-08-9-1-a")
    assert g["alternatives"][0]["segments"][0]["span"] == [13323, 13396]
    assert not c.approved(g)
    cli.approve(SimpleNamespace(question_id="TL-17-01", reviewer="synthetic-test", reason="fixture only"))
    updated = c.load(tmp_path / "dataset.json")
    q = next(q for q in updated["questions"] if q["question_id"] == "TL-17-01")
    assert c.approved(q["required_evidence_groups"][0])
    assert "chunk" not in json.dumps(q["required_evidence_groups"][0]["alternatives"])


def cli_source_copy(root):
    return {s["source_key"]: s for s in (c.load(p) for p in (root / "sources").glob("*.json"))}


def test_official_full_scope_no_match_and_uuid_independence(tmp_path, monkeypatch):
    require_local_baseline()
    original_root = cli.ROOT
    d = cli.dataset()
    for q in d["questions"]:
        for g in q["required_evidence_groups"]:
            for a in g["alternatives"]:
                for s in a["segments"]:
                    if s["span"] is None:
                        s["span"] = s["candidate_spans"][0]
                        s["alignment_status"] = "HUMAN_VERIFIED"
            approve(g)
    monkeypatch.setattr(cli, "dataset", lambda: d)
    snap = c.load(original_root / "imports/baseline-01/snapshot.before.json")
    c.save(tmp_path / "snapshot.before.json", snap)
    c.save(tmp_path / "snapshot.after.json", snap)
    config = {"top_k": 20, "as_of_date": "2026-12-18", "allowed_usage_policies": ["EXPERIMENTAL_ONLY"]}
    c.save(
        tmp_path / "manifest.json",
        {"config": config, "complete": True, "snapshot_before": snap["sha256"], "snapshot_after": snap["sha256"]},
    )
    for mode in cli.MODES:
        rs = []
        for q in d["questions"]:
            req = {"query": q["question"], "mode": mode, **config}
            response = {**req, "status": "NO_MATCH", "error": None, "evidence": []}
            rs.append(
                {
                    "question_id": q["question_id"],
                    "mode": mode,
                    "request": req,
                    "response": response,
                    "status": "NO_MATCH",
                    "error": None,
                    "ranked_chunk_ids": [],
                    "latency_ms": 1,
                }
            )
        (tmp_path / (mode + ".jsonl")).write_text("".join(json.dumps(r) + "\n" for r in rs), encoding="utf-8")
    result = cli.report_run(tmp_path, tmp_path / "official.json", True)
    assert result["official_eligible"]
    assert result["modes"]["bm25"]["at_k"]["20"]["full_scope_mean"]["coverage"] == 0
    assert result["modes"]["bm25"]["at_k"]["20"]["scored_count"] == 30


@pytest.mark.parametrize("with_reranking", [False, True])
def test_live_runner_preloads_once_and_only_questions_enter_search(tmp_path, monkeypatch, with_reranking):
    require_local_baseline()
    import asyncio

    import src.applications.tillegal.retrieval.contracts as contracts
    import src.applications.tillegal.retrieval.hybrid_models as hybrid
    import src.applications.tillegal.retrieval.reranking_models as reranking
    import src.core.config as config_module
    import src.integrations.embeddings.e5_query_encoder as enc_module
    import src.retrieval_bootstrap as boot

    import legacy_support as legacy

    calls = []
    loaded = []

    class Encoder:
        def __init__(self, path):
            self.path = path

        def _get_model(self):
            loaded.append(self.path)

    class Response:
        status = "NO_MATCH"
        reranking = SimpleNamespace(status="APPLIED")

        def __init__(self, req):
            self.req = req

        def model_dump(self, **kw):
            return {**self.req.model_dump(mode="json"), "status": "NO_MATCH", "evidence": [], "error": None}

        @classmethod
        def model_validate(cls, data):
            return SimpleNamespace(model_dump=lambda **kw: data)

    class Service:
        _pair_scorer = SimpleNamespace(_load=lambda: None)

        async def search(self, req):
            calls.append(req.model_dump(mode="json"))
            assert isinstance(self._query_embedder, Encoder)
            return Response(req)

    snap = c.load(cli.ROOT / "imports/baseline-01/snapshot.before.json")
    # Keep this orchestration test tiny; real 3989-chunk import is tested separately.
    selected = snap["tables"]["retrieval_chunks"][0]
    for table in ("sparse_chunk_documents", "dense_chunk_embeddings"):
        snap["tables"][table] = [r for r in snap["tables"][table] if r["retrieval_chunk_id"] == selected["id"]]
    snap["tables"]["source_documents"] = [
        r for r in snap["tables"]["source_documents"] if r["id"] == selected["source_document_id"]
    ]
    snap["tables"]["retrieval_chunks"] = [selected]
    snap["tables"]["document_structures"] = [
        r for r in snap["tables"]["document_structures"] if r["id"] == selected["document_structure_id"]
    ]
    for table in ("document_blocks", "document_nodes", "sparse_postings"):
        snap["tables"][table] = []
    snap["sha256"] = c.digest(snap["tables"])
    monkeypatch.setattr(legacy, "client", lambda: None)
    monkeypatch.setattr(legacy, "export_snapshot", lambda db: snap)
    monkeypatch.setattr(boot, "create_retrieval_service", lambda *a, **kw: Service())
    monkeypatch.setattr(enc_module, "E5QueryEncoder", Encoder)
    monkeypatch.setattr(config_module, "load_settings", lambda **kw: SimpleNamespace(supabase=None))
    monkeypatch.setattr(contracts, "RetrievalResponse", Response)
    monkeypatch.setattr(hybrid, "HybridRetrievalResponse", Response)
    monkeypatch.setattr(reranking, "RerankedHybridRetrievalResponse", Response)
    monkeypatch.setattr(cli, "report_run", lambda *a, **kw: None)
    model = tmp_path / "model"
    model.mkdir()
    out = tmp_path / "run"
    asyncio.run(
        cli.run_live(
            SimpleNamespace(
                config=cli.ROOT / "config.json",
                out=out,
                model=model,
                rerank_model=model if with_reranking else None,
                rerank_timeout=10,
                rerank_total_timeout=40,
            )
        )
    )
    assert len(loaded) == 1 and len(calls) == (124 if with_reranking else 93)
    assert all(set(r) == {"query", "mode", "top_k", "as_of_date", "allowed_usage_policies"} for r in calls)
    assert all(r["top_k"] == 20 for r in calls)
    assert c.load(out / "manifest.json")["complete"]
    if with_reranking:
        rows = c.lines(out / "hybrid_reranked.jsonl")
        assert len(rows) == 30 and all(
            r["mode"] == "hybrid_reranked" and r["request"]["mode"] == "hybrid" for r in rows
        )


def test_metric_states_are_independent_when_rr_unknown():
    s = source("abc xyz")
    g = group(s, [[0, 3]])
    aligned = {
        "u": {"chunk_id": "u", "status": "UNKNOWN", "source_key": "s", "spans": []},
        "v": {"chunk_id": "v", "status": "VERIFIED", "source_key": "s", "spans": [[0, 3]], "body": "abc"},
    }
    rec = {
        "status": "OK",
        "response": {
            "evidence": [
                {"retrieval_chunk_id": "u", "rank": 1, "content": "unknown"},
                {"retrieval_chunk_id": "v", "rank": 2, "content": "abc"},
            ]
        },
    }
    scored = c.score_question({"required_evidence_groups": [g]}, rec, aligned, {"s": s}, 5)
    for name in ("coverage", "all_required", "hit"):
        assert scored["metric_results"][name] == {"status": "KNOWN", "value": 1, "bounds": [1, 1]}
    rr = scored["metric_results"]["reciprocal_first_complete_group_rank"]
    assert rr["status"] == "UNKNOWN" and rr["bounds"] == [0.5, 1]


def test_k5_k10_k20_really_use_different_prefixes():
    s = source("ABC DEF")
    g = group(s)
    aligned = {}
    evidence = []
    for rank in range(1, 21):
        cid = str(rank)
        spans = [[0, 3]] if rank == 2 else [[4, 7]] if rank == 7 else []
        aligned[cid] = {"chunk_id": cid, "status": "VERIFIED", "source_key": "s", "spans": spans, "body": "demo"}
        evidence.append({"retrieval_chunk_id": cid, "rank": rank, "content": "demo"})
    rec = {"status": "OK", "response": {"evidence": evidence}}
    scored = {k: c.score_question({"required_evidence_groups": [g]}, rec, aligned, {"s": s}, k) for k in (5, 10, 20)}
    assert scored[5]["metric_results"]["coverage"]["value"] == 0
    assert scored[10]["metric_results"]["coverage"]["value"] == 1
    assert scored[20]["metric_results"]["coverage"]["value"] == 1
    assert scored[5]["context"]["returned_chunks"] == 5
    assert scored[10]["context"]["returned_chunks"] == 10
    assert scored[10]["metrics"]["reciprocal_first_complete_group_rank"] == 1 / 7


def test_hit_and_all_required_can_be_known_with_unknown_coverage():
    s = source("abc def ghi")
    g1 = group(s, [[0, 3]])
    g2 = group(s, [[4, 7]])
    g2["group_id"] = "g2"
    g2["review"] = {"status": "pending"}
    g3 = group(s, [[8, 11]])
    aligned = {"v": {"chunk_id": "v", "status": "VERIFIED", "source_key": "s", "spans": [[0, 3]], "body": "abc"}}
    rec = {"status": "OK", "response": {"evidence": [{"retrieval_chunk_id": "v", "rank": 1, "content": "abc"}]}}
    scored = c.score_question({"required_evidence_groups": [g1, g2, g3]}, rec, aligned, {"s": s}, 5)
    assert scored["metric_results"]["coverage"]["status"] == "UNKNOWN"
    assert scored["metric_results"]["hit"]["value"] == 1
    assert scored["metric_results"]["all_required"]["value"] == 0
