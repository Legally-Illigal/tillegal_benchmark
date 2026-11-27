"""DEMO SYNTHETIC ONLY. Never edits dataset.json or imports/baseline-01."""

from pathlib import Path

import content_core as core


def main():
    raw = "Không xây nhà tại nơi nguy hiểm; trừ trường hợp được quy định."
    normalized = core.normalize(raw)
    source = {**normalized, "source_key": "demo-source", "raw": raw, "normalized_sha256": normalized["sha256"]}
    group = {
        "group_id": "demo-group",
        "alternatives": [
            {
                "alternative_id": "one",
                "segments": [
                    {
                        "source_key": "demo-source",
                        "source": core.source_ref(source),
                        "span": [0, len(source["text"])],
                        "text": raw,
                        "alignment_status": "EXACT_UNIQUE",
                    }
                ],
            }
        ],
    }
    group["review"] = {
        "status": "approved",
        "reviewer": "SYNTHETIC_FIXTURE",
        "reviewed_at": "DEMO_ONLY",
        "rationale": "Synthetic demonstration, no legal approval",
        "payload_sha256": core.digest(group),
    }
    cut = source["text"].index("trừ") + 2
    chunks = [
        {
            "id": "DEMO-A",
            "source_document_id": "demo-db",
            "document_structure_id": "demo-structure",
            "content": source["text"][:cut],
            "metadata": {},
        },
        {
            "id": "DEMO-B",
            "source_document_id": "demo-db",
            "document_structure_id": "demo-structure",
            "content": source["text"][cut:],
            "metadata": {},
        },
    ]
    binding = {"demo-structure": {"status": "VERIFIED", "source_key": "demo-source", "source_document_id": "demo-db"}}
    align = {c["id"]: core.align_chunk(c, {"demo-source": source}, binding) for c in chunks}
    q = {"required_evidence_groups": [group]}
    rec = {
        "status": "OK",
        "response": {
            "evidence": [
                {"retrieval_chunk_id": c["id"], "rank": i + 1, "content": c["content"]} for i, c in enumerate(chunks)
            ]
        },
    }
    result = {
        "label": "SYNTHETIC_DEMO_NOT_RETRIEVAL_EXPERIMENT",
        "source": source,
        "gold": group,
        "chunks": chunks,
        "alignment": align,
        "first_chunk_only": core.score_question(q, rec, align, {"demo-source": source}, 1),
        "both_chunks": core.score_question(q, rec, align, {"demo-source": source}, 5),
    }
    core.require(result["both_chunks"]["metrics"]["coverage"] == 1, "Demo must cover source")
    core.require(result["first_chunk_only"]["metrics"]["coverage"] == 0, "Partial demo not complete")
    core.save(Path(__file__).parent / "demo/output.synthetic.json", result)
    print(result["label"])


if __name__ == "__main__":
    main()
