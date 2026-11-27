"""Source-span evidence scoring. Standard library only; chunk UUID is trace data."""

from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata
from pathlib import Path

NORMALIZATION_VERSION = "vn-source-nfc-markdown-v1"
METRIC_NAMES = ("coverage", "all_required", "hit", "reciprocal_first_complete_group_rank")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def digest(value):
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def lines(path):
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8-sig").splitlines() if x.strip()]


def save(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def normalize(raw):
    """Offsets are Python Unicode codepoints [start,end), NOT bytes or UTF-16.

    Each canonical character maps to a raw interval. NFC clusters retain their raw
    extent; whitespace collapses. Strip known HTML presentation tags, Markdown
    emphasis/code markers, heading/list presentation; preserve accents, case,
    punctuation, negation and numbers. No OCR corrections, fuzzy acceptance or
    lowercasing. Unknown tags and literal lexical underscores remain unchanged.
    """
    token = re.compile(
        r"<br\s*/?>|</?(?:p|div|span|strong|em|b|i|u)(?:\s[^>]*)?>|"
        r"&(?:\#\d+|\#x[0-9a-fA-F]+|[a-zA-Z]+);|\*\*|__|~~|`+|\*|"
        r"(?m:^[ \t]*\#{1,6}[ \t]+)|(?m:^[ \t]*[-+][ \t]+)|"
        r"\[([^\]\n]+)\]\([^\n)]*\)",
        re.IGNORECASE,
    )
    chars = []
    cursor = 0

    def literal(text, start):
        for index, char in enumerate(text):
            chars.append((char, start + index, start + index + 1))

    for match in token.finditer(raw):
        literal(raw[cursor : match.start()], cursor)
        value = match.group()
        if value.startswith("&"):
            for char in html.unescape(value):
                chars.append((char, match.start(), match.end()))
        elif value.startswith("<"):
            chars.append((" ", match.start(), match.end()))
        elif value.startswith("["):
            literal(match.group(1), match.start(1))
        cursor = match.end()
    literal(raw[cursor:], cursor)
    # Canonical composition can change character counts; retain raw origins.
    composed = []
    for char, start, end in chars:
        if unicodedata.combining(char) and composed:
            previous, a, _ = composed.pop()
            for normalized in unicodedata.normalize("NFC", previous + char):
                composed.append((normalized, a, end))
        else:
            composed.append((char, start, end))
    collapsed = []
    for char, start, end in composed:
        if char.isspace():
            if collapsed and collapsed[-1][0] == " ":
                collapsed[-1] = (" ", collapsed[-1][1], end)
            elif collapsed:
                collapsed.append((" ", start, end))
        else:
            collapsed.append((char, start, end))
    if collapsed and collapsed[-1][0] == " ":
        collapsed.pop()
    text = "".join(c[0] for c in collapsed)
    return {
        "version": NORMALIZATION_VERSION,
        "text": text,
        "sha256": sha(text),
        "raw_sha256": sha(raw),
        "unit": "unicode_codepoint",
        "interval": "[start,end)",
        "raw_map": [[a, b] for _, a, b in collapsed],
    }


def occurrences(haystack, needle):
    if not needle:
        return []
    result, start = [], 0
    while (found := haystack.find(needle, start)) >= 0:
        result.append([found, found + len(needle)])
        start = found + 1
    return result


def source_ref(source):
    return {k: source[k] for k in ("source_key", "raw_sha256", "normalized_sha256")}


def review_payload(group):
    return {k: v for k, v in group.items() if k != "review"}


def approved(group):
    r = group.get("review", {})
    return (
        r.get("status") == "approved"
        and bool(r.get("reviewer"))
        and bool(r.get("rationale"))
        and bool(r.get("reviewed_at"))
        and r.get("payload_sha256") == digest(review_payload(group))
    )


def validate_dataset(dataset, sources):
    require(dataset["normalization_version"] == NORMALIZATION_VERSION, "Normalization version mismatch")
    qids, gids = [], []
    for q in dataset["questions"]:
        qids.append(q["question_id"])
        require(q["question"].strip() and q["split"] == "pilot_dev", "Invalid question")
        require(q["required_evidence_groups"], "Empty evidence groups")
        for group in q["required_evidence_groups"]:
            gids.append(group["group_id"])
            require(group["alternatives"], "Empty alternatives")
            for alternative in group["alternatives"]:
                require(alternative["segments"], "Empty AND alternative")
                for segment in alternative["segments"]:
                    require(segment["text"].strip(), "Empty segment")
                    s = sources[segment["source_key"]]
                    require(segment["source"] == source_ref(s), "Gold source identity/hash mismatch")
                    if segment.get("span") is not None:
                        a, b = segment["span"]
                        require(0 <= a < b <= len(s["text"]), "Invalid gold offsets")
                        require(s["text"][a:b] == normalize(segment["text"])["text"], "Gold span text mismatch")
                    if approved(group):
                        require(
                            segment.get("span") is not None
                            and segment.get("alignment_status") in ("EXACT_UNIQUE", "HUMAN_VERIFIED"),
                            "Approved segment unresolved",
                        )
    require(len(qids) == len(set(qids)), "Duplicate question IDs")
    require(len(gids) == len(set(gids)), "Duplicate group IDs")


def merge(spans):
    result = []
    for a, b in sorted(spans):
        if result and a <= result[-1][1]:
            result[-1][1] = max(b, result[-1][1])
        else:
            result.append([a, b])
    return result


def missing(target, spans):
    cursor, end = target
    result = []
    for a, b in merge(spans):
        if b <= cursor or a >= end:
            continue
        if a > cursor:
            result.append([cursor, min(a, end)])
        cursor = max(cursor, min(b, end))
    if cursor < end:
        result.append([cursor, end])
    return result


def bind_sources(sources, snapshot):
    """Content hash of parsed Markdown, not PDF raw_file hash, identifies version.

    A whole-source exact normalized raw_content also establishes a presentation-only
    equivalence. Title/record ID/similarity alone is diagnostic, never acceptance.
    """
    result = {}
    tables = snapshot["tables"]
    for structure in tables["document_structures"]:
        src = next((s for s in tables["source_documents"] if s["id"] == structure["source_document_id"]), None)
        if not src:
            continue
        matches = []
        for key, source in sources.items():
            if structure.get("content_sha256") == source["raw_sha256"]:
                matches.append((key, "PARSED_MARKDOWN_SHA256_EXACT"))
            elif isinstance(src.get("raw_content"), str) and src["raw_content"].strip():
                if normalize(src["raw_content"])["sha256"] == source["normalized_sha256"]:
                    matches.append((key, "FULL_NORMALIZED_SOURCE_EQUIVALENT"))
        if len(matches) == 1:
            key, method = matches[0]
            result[structure["id"]] = {
                "status": "VERIFIED",
                "source_key": key,
                "method": method,
                "source_document_id": src["id"],
                "parser_version": structure.get("parser_version"),
                "raw_file_sha256": src.get("raw_file_sha256"),
                "parsed_content_sha256": structure.get("content_sha256"),
            }
        else:
            result[structure["id"]] = {
                "status": "UNRESOLVED_SOURCE_VERSION",
                "source_document_id": src["id"],
                "reason": "No unique whole-source identity proof; PDF/raw-file hash is not Markdown hash",
            }
    return result


def body_text(chunk):
    content = chunk["content"]
    breadcrumb = chunk.get("metadata", {}).get("breadcrumb")
    if breadcrumb:
        prefix = breadcrumb + " > "
        if not content.startswith(prefix):
            return None, "BREADCRUMB_PREFIX_MISMATCH"
        return content[len(prefix) :], "STRIPPED_DECLARED_BREADCRUMB"
    if " > " in content:
        return None, "UNDECLARED_BREADCRUMB"
    return content, "NO_BREADCRUMB"


def align_chunk(chunk, sources, bindings, blocks=()):
    """Never count a breadcrumb, trust chunk offsets or concatenate arbitrary text.

    Exact body matching, or verified block raw-offset bounds for repeated text.
    A block bound is accepted only when raw source slice normalizes exactly to the
    stored block AND contains this body uniquely. Chunk offsets are diagnostic only.
    """
    base = {
        "chunk_id": chunk["id"],
        "source_document_id": chunk["source_document_id"],
        "possible_source_keys": sorted({
            b["source_key"] for b in bindings.values()
            if b.get("status") == "VERIFIED"
            and b.get("source_document_id") == chunk["source_document_id"]
        }),
        "content_sha256": sha(chunk["content"]),
        "spans": [],
        "chunk_offsets_not_used_as_proof": [chunk.get("start_offset"), chunk.get("end_offset")],
    }
    binding = bindings.get(chunk["document_structure_id"], {})
    if binding.get("status") != "VERIFIED" or binding["source_document_id"] != chunk["source_document_id"]:
        return {**base, "status": "UNKNOWN", "reason": "UNVERIFIED_SOURCE_VERSION"}
    key = binding["source_key"]
    base["source_key"] = key
    body, method = body_text(chunk)
    if body is None:
        return {**base, "status": "UNKNOWN", "reason": method}
    normalized = normalize(body)["text"]
    base.update(body=body, body_sha256=sha(normalized), strip_method=method)
    found = occurrences(sources[key]["text"], normalized)
    if len(found) == 1:
        return {**base, "status": "VERIFIED", "method": "EXACT_UNIQUE_BODY", "spans": found}
    if len(found) > 1:
        candidates = []
        for block in blocks:
            if block.get("document_structure_id") != chunk["document_structure_id"] or block.get(
                "block_id"
            ) != chunk.get("block_id"):
                continue
            a, b = block.get("start_offset"), block.get("end_offset")
            source = sources[key]
            if not isinstance(a, int) or not isinstance(b, int) or not 0 <= a < b <= len(source["raw"]):
                continue
            if normalize(source["raw"][a:b])["text"] != normalize(block["content"])["text"]:
                continue
            for span in found:
                ra = source["raw_map"][span[0]][0]
                rb = source["raw_map"][span[1] - 1][1]
                if a <= ra and rb <= b:
                    candidates.append(span)
        unique = list({tuple(s) for s in candidates})
        if len(unique) == 1:
            return {
                **base,
                "status": "VERIFIED",
                "method": "EXACT_BODY_VALIDATED_BLOCK_BOUNDS",
                "spans": [list(unique[0])],
            }
    return {
        **base,
        "status": "UNKNOWN",
        "reason": "REPEATED_BODY_AMBIGUOUS" if found else "NO_EXACT_BODY_ALIGNMENT",
        "candidate_spans": found,
    }


def group_status(group, alignments, sources):
    """VERIFIED_SUFFICIENT / INSUFFICIENT / UNKNOWN. No fractional legal support."""
    if not approved(group):
        return {"status": "UNKNOWN", "reason": "GOLD_NOT_APPROVED", "alternatives": []}
    alternatives = []
    for option in group["alternatives"]:
        parts = []
        for segment in option["segments"]:
            key, target = segment["source_key"], segment.get("span")
            if target is None:
                parts.append({"status": "UNKNOWN", "reason": "GOLD_SPAN_UNRESOLVED"})
                continue
            verified = [a for a in alignments if a["status"] == "VERIFIED" and a.get("source_key") == key]
            spans = [s for a in verified for s in a["spans"]]
            raw_gaps = missing(target, spans)
            # Exact located spans may meet across a formatting-only whitespace gap.
            # Never bridge a missing letter, punctuation, condition or exception.
            gaps = [[a, b] for a, b in raw_gaps if sources[key]["text"][a:b].strip()]
            unknown = any(
                a["status"] == "UNKNOWN" and (
                    a.get("source_key") == key or
                    (not a.get("source_key") and
                     ("possible_source_keys" not in a or key in a["possible_source_keys"]))
                ) for a in alignments
            )
            parts.append(
                {
                    "status": "VERIFIED_SUFFICIENT" if not gaps else "UNKNOWN" if unknown else "INSUFFICIENT",
                    "source_key": key,
                    "gold_span": target,
                    "missing_spans": gaps,
                    "ignored_whitespace_gaps": [[a, b] for a, b in raw_gaps if not sources[key]["text"][a:b].strip()],
                    "missing_text": [sources[key]["text"][a:b] for a, b in gaps],
                    "contributors": [
                        {"chunk_id": a["chunk_id"], "rank": a.get("rank"), "spans": a["spans"]}
                        for a in verified
                        if any(max(x, target[0]) < min(y, target[1]) for x, y in a["spans"])
                    ],
                    "covered_character_fraction": 1 - sum(b - a for a, b in raw_gaps) / (target[1] - target[0]),
                }
            )
        states = [p["status"] for p in parts]
        state = (
            "VERIFIED_SUFFICIENT"
            if all(s == "VERIFIED_SUFFICIENT" for s in states)
            else ("INSUFFICIENT" if "INSUFFICIENT" in states else "UNKNOWN")
        )
        alternatives.append({"alternative_id": option["alternative_id"], "status": state, "segments": parts})
    states = [a["status"] for a in alternatives]
    return {
        "status": "VERIFIED_SUFFICIENT"
        if "VERIFIED_SUFFICIENT" in states
        else "UNKNOWN"
        if "UNKNOWN" in states
        else "INSUFFICIENT",
        "alternatives": alternatives,
    }


def score_question(question, record, alignment_by_id, sources, k):
    if record["status"] == "FAILED":
        return {
            "status": "FAILED",
            "metrics": None,
            "reason": "OPERATIONAL_FAILURE",
            "groups": [],
            "metric_results": {name: {"status": "FAILED", "value": None, "bounds": None} for name in METRIC_NAMES},
        }
    aligned = []
    for evidence in record["response"]["evidence"][:k]:
        alignment = alignment_by_id[evidence["retrieval_chunk_id"]]
        aligned.append({**alignment, "rank": evidence["rank"]})
    groups = [
        {"group_id": g["group_id"], **group_status(g, aligned, sources)} for g in question["required_evidence_groups"]
    ]
    count = sum(g["status"] == "VERIFIED_SUFFICIENT" for g in groups)
    unknown = sum(g["status"] == "UNKNOWN" for g in groups)
    # Bounds use all required groups, never renormalize to known groups.
    bounds = {
        "coverage": [count / len(groups), (count + unknown) / len(groups)],
        "all_required": [int(count == len(groups)), int(count + unknown == len(groups))],
        "hit": [int(count > 0), int(count + unknown > 0)],
    }
    first = None
    first_possible = None
    for n in range(1, len(aligned) + 1):
        states = [group_status(g, aligned[:n], sources)["status"] for g in question["required_evidence_groups"]]
        if first_possible is None and any(s in ("UNKNOWN", "VERIFIED_SUFFICIENT") for s in states):
            first_possible = n
        if "VERIFIED_SUFFICIENT" in states:
            first = n
            break
    bounds["reciprocal_first_complete_group_rank"] = [
        1 / first if first else 0,
        1 / first_possible if first_possible else 0,
    ]
    metric_results = {
        name: {
            "status": "KNOWN" if lower == upper else "UNKNOWN",
            "value": lower if lower == upper else None,
            "bounds": [lower, upper],
        }
        for name, (lower, upper) in bounds.items()
    }
    metrics = (
        {name: result["value"] for name, result in metric_results.items()}
        if all(result["status"] == "KNOWN" for result in metric_results.values())
        else None
    )
    return {
        "status": "UNKNOWN" if metrics is None else "VERIFIED_SUFFICIENT" if count == len(groups) else "INSUFFICIENT",
        "reason": "UNRESOLVED_GROUP_OR_EARLIER_RANK" if metrics is None else None,
        "metrics": metrics,
        "metric_results": metric_results,
        "metric_bounds": bounds,
        "first_verified_complete_group_rank": first,
        "groups": groups,
        "context": {
            "returned_chunks": len(aligned),
            "characters_with_breadcrumb": sum(len(e["content"]) for e in record["response"]["evidence"][:k]),
            "body_characters": sum(len(a.get("body", "")) for a in aligned),
            "tokens": None,
            "token_note": "Not measured; no tokenizer estimate presented as true model tokens",
        },
    }
