"""Download pinned upstream checkouts and tokenizer into this project."""
import subprocess
import urllib.request
from core import ROOT, REF, checkout, revision, tokenizer_path

def main():
    (ROOT / "vendor").mkdir(exist_ok=True)
    for method, commit in REF.items():
        target = checkout(method)
        if target.exists():
            state = revision(method)
            if state["commit"] != commit or state["dirty"]:
                raise RuntimeError(f"Existing checkout differs; inspect manually: {target}")
            print(method, state["commit"])
            continue
        target.mkdir(parents=True)
        def git(*args):
            subprocess.run(["git", "-c", "safe.directory="+target.as_posix(), "-C", str(target), *args], check=True)
        git("init")
        git("remote", "add", "origin", "https://github.com/Legally-Illigal/tillegal-ai.git")
        git("fetch", "--depth", "1", "origin", commit)
        git("checkout", "--detach", "FETCH_HEAD")
        if revision(method)["commit"] != commit:
            raise RuntimeError("Commit mismatch")
    path = tokenizer_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".download")
        urllib.request.urlretrieve(
            "https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3/tokenizer.json",
            temporary,
        )
        temporary.replace(path)
    print("Ready:", ROOT / "vendor")

if __name__ == "__main__":
    main()
