"""Download pinned public checkpoints into ignored local directories."""
from pathlib import Path
from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parent
MODELS = (
    ("intfloat/multilingual-e5-small", "614241f622f53c4eeff9890bdc4f31cfecc418b3", ROOT / "models/e5-small"),
    ("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", "1427fd652930e4ba29e8149678df786c240d8825", ROOT / "models/mmarco-mMiniLMv2-L12-H384-v1"),
)
for repo_id, revision, local_dir in MODELS:
    snapshot_download(repo_id=repo_id, revision=revision, local_dir=local_dir)
    print(f"Ready: {repo_id} @ {revision} -> {local_dir}")
