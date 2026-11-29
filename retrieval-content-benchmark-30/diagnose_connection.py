"""Read-only connection check. Never renders keys, URLs or exception text."""
import contextlib
import io
import json
import logging
import os
from pathlib import Path
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "project-reranking"))
logging.disable(logging.CRITICAL)


def diagnose():
    result = {"url_present": bool(os.environ.get("SUPABASE_URL")),
              "service_key_present": bool(os.environ.get("SUPABASE_SERVICE_ROLE_KEY")),
              "anon_key_present": bool(os.environ.get("SUPABASE_ANON_KEY"))}
    if not result["url_present"] or not (result["service_key_present"] or result["anon_key_present"]):
        return {**result, "status": "FAILED", "code": "MISSING_PROCESS_ENVIRONMENT",
                "next_step": "Set SUPABASE_URL and server key in THIS PowerShell window"}
    hostname = urlparse(os.environ["SUPABASE_URL"]).hostname or ""
    expected_ref = os.environ.get("BENCHMARK_EXPECTED_PROJECT_REF", "").strip()
    result["valid_supabase_url"] = hostname.endswith(".supabase.co") and bool(hostname.split(".")[0])
    result["expected_project"] = not expected_ref or hostname == f"{expected_ref}.supabase.co"
    stage = "configuration"
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            import legacy_support
            client = legacy_support.client()
            stage = "read_rpc"
            response = client.rpc("get_sparse_index", {"p_index_name": "vbpl-bm25-unicode-v1"}).execute()
        row = response.data
        return {**result, "status": "OK", "rpc_reachable": True,
                "sparse_index_status": row.get("status") if isinstance(row, dict) else None}
    except Exception as exc:
        return {**result, "status": "FAILED", "stage": stage, "error_type": type(exc).__name__,
                "code": "CONFIGURATION_OR_READ_RPC_FAILED",
                "next_step": "Check matching project/key, Data API, read RPC permissions and network"}


if __name__ == "__main__":
    result = diagnose()
    text = json.dumps(result, indent=2)
    (ROOT / "connection-diagnostic.json").write_text(text + "\n", encoding="utf-8")
    print(text)
