"""Mở rộng lịch pilot, giữ thứ tự nguồn cũ, xuất bảng đường dẫn gốc."""
import argparse
import copy
import random
import subprocess
import sys
from core import *

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--total", type=int, default=20)
    args = parser.parse_args()
    previous = read(args.previous / "scheduled.json")
    if args.total <= len(previous):
        raise ValueError("total phải lớn hơn lịch cũ")
    run = args.run.resolve()
    subprocess.run([sys.executable, "-B", str(ROOT / "bench.py"), "inventory", "--run", str(run)], check=True)
    records = read(run / "inventory.json")
    by_id = {r["document_id"]: r for r in records}
    selected = [by_id[r["document_id"]] for r in previous]
    families = {f for r in selected for f in r["folders"]}
    candidates = [r for r in records if r["format"] == ".docx" and families.isdisjoint(r["folders"])]
    random.Random(SEED).shuffle(candidates)
    for record in candidates:
        if not families.isdisjoint(record["folders"]):
            continue
        selected.append(record)
        families.update(record["folders"])
        if len(selected) == args.total:
            break
    if len(selected) != args.total:
        raise ValueError(f"Chỉ có {len(selected)} nguồn DOCX khác nhóm thư mục")
    mapping = []
    for index, record in enumerate(selected, 1):
        folder = run / record["document_id"]
        folder.mkdir()
        try:
            convert(record, folder)
        except Exception as exc:
            record["conversion_error"] = repr(exc)
        mapping.append(dict(stt=index, selection="giữ từ pilot 6" if index <= len(previous) else "bổ sung",
            document_id=record["document_id"], crawl_folder=record["document_family_id"],
            source_path=record["raw_file_paths"][0], benchmark_folder=str(folder),
            canonical_path=str(folder / "canonical"), review_status="proposed"))
    save(run / "scheduled.json", selected)
    save(run / "manifest.json", records)
    info = read(run / "run.json")
    info["selection"] = dict(previous_run=str(args.previous.resolve()), total=args.total,
        retained=len(previous), seed=SEED, policy="Giữ lịch cũ; shuffle DOCX seed cố định, tránh trùng nhóm thư mục đề xuất")
    save(run / "run.json", info)
    table(run / "data_source_mapping.csv", mapping)
    lines = ["# Đối chiếu 20 nguồn pilot với dữ liệu crawl", "",
        "Sáu nguồn đầu giữ từ pilot cũ, 14 nguồn sau được bổ sung. Các nguồn là tệp DOCX đề xuất, đang chờ duyệt quan hệ phiên bản và thành phần pháp lý.", ""]
    for row in mapping:
        lines.extend([f'## {row["stt"]:02d}. {row["document_id"]}', "",
            f'- Lựa chọn: {row["selection"]}',
            f'- Thư mục crawl: {row["crawl_folder"]}',
            f'- Tệp nguồn: [{Path(row["source_path"]).name}](<{Path(row["source_path"]).as_posix()}>)',
            f'- Đường dẫn đầy đủ: `{row["source_path"]}`',
            f'- Output A/B: `{row["benchmark_folder"]}`', ""])
    (run / "DATA_SOURCES.md").write_text("\n".join(lines), encoding="utf8")
    subprocess.run([sys.executable, "-B", str(ROOT / "bench.py"), "run", "--run", str(run)], check=True)

if __name__ == "__main__":
    main()
