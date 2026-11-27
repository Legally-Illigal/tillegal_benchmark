"""Comparable retrieval report from validated saved runs; no online retrieval."""
import argparse
import json
from pathlib import Path

KS = ('5', '10', '20')
METRICS = ('coverage', 'all_required', 'hit', 'reciprocal_first_complete_group_rank')


def build(report):
    modes = report['modes']
    rows = {m: {q['question_id']: q for q in v['per_question']} for m, v in modes.items()}
    ids = set(next(iter(rows.values())))
    if any(set(v) != ids or len(v) != len(modes[m]['per_question']) for m, v in rows.items()):
        raise ValueError('Different or duplicate question IDs')
    result = {'label': 'PROVISIONAL_FIXED_SAMPLE_PILOT_DEV', 'question_count': len(ids),
              'dataset_sha256': report['dataset_sha256'], 'snapshot_sha256': report['snapshot_sha256'],
              'metrics': {}, 'operations': {}, 'per_question': rows}
    for metric in METRICS:
        fixed = sorted(q for q in ids if all(rows[m][q]['at_k'][k]['metric_results'][metric]['status'] == 'KNOWN'
                                           for m in modes for k in KS))
        section = {'fixed_question_ids': fixed, 'excluded_question_ids': sorted(ids-set(fixed)), 'modes': {}}
        for m in modes:
            values = {}
            for k in KS:
                points = [rows[m][q]['at_k'][k]['metric_results'][metric] for q in sorted(ids)]
                selected = [rows[m][q]['at_k'][k]['metric_results'][metric]['value'] for q in fixed]
                values[k] = {'fixed_n': len(fixed), 'fixed_mean': sum(selected)/len(selected) if selected else None,
                             'fixed_sum': sum(selected), 'scope_count': len(ids),
                             'known_count': sum(p['status']=='KNOWN' for p in points),
                             'unknown_count': sum(p['status']=='UNKNOWN' for p in points),
                             'failed_count': sum(p['status']=='FAILED' for p in points),
                             'full_scope_mean': sum(p['value'] for p in points)/len(ids)
                             if all(p['status']=='KNOWN' for p in points) else None,
                             'full_scope_bounds': [sum(p['bounds'][i] for p in points)/len(ids) for i in (0,1)]
                             if all(p['bounds'] is not None for p in points) else None}
            # Full evidence already established cannot disappear at a larger prefix.
            for q in ids:
                lower = [rows[m][q]['at_k'][k]['metric_results'][metric]['bounds'] for k in KS]
                if all(x is not None for x in lower) and any(a[0] > b[0]+1e-12 for a,b in zip(lower,lower[1:])):
                    raise ValueError(f'Nonmonotonic verified lower bound: {m}/{q}/{metric}')
            section['modes'][m] = values
        result['metrics'][metric] = section
    for m,v in modes.items():
        result['operations'][m] = {key:v[key] for key in ('counts','latency_success_ms','reranking_counts')}
    result['all_30_determined'] = all(len(x['fixed_question_ids'])==len(ids) for x in result['metrics'].values())
    return result


def render(r):
    lines=['# Benchmark retrieval: so sánh trên mẫu cố định', '', r['label'], '',
           'Mỗi câu dùng cùng danh sách top 20; @5/@10/@20 là các prefix. Phạm vi luôn là toàn bộ câu hỏi.',
           'Mỗi metric dùng một danh sách câu cố định qua mọi phương pháp và mọi k. Điểm tập con không đại diện cho toàn bộ 30 câu.',
           'UNKNOWN giữ nguyên; FAILED không chấm thành 0. Không có điểm tổng gộp. Pilot_dev không phải test độc lập.', '',
           '|Metric|Mode|k|Mẫu cố định|Điểm tập con|Known / Unknown / Failed toàn bộ|Biên toàn bộ|',
           '|---|---|---|---|---|---|---|']
    for metric,section in r['metrics'].items():
        for mode,ks in section['modes'].items():
            for k,v in ks.items():
                value='chưa đo' if v['fixed_mean'] is None else f"{v['fixed_mean']:.6f}"
                lines.append(f"|{metric}|{mode}|{k}|{v['fixed_n']}/{r['question_count']}|{value}|{v['known_count']}/{v['unknown_count']}/{v['failed_count']}|{v['full_scope_bounds']}|")
        lines += ['', f"{metric} — câu trong mẫu: {', '.join(section['fixed_question_ids'])}.",
                  f"Câu chưa so sánh trọn vẹn: {', '.join(section['excluded_question_ids'])}.", '']
    lines += ['Biên toàn bộ là khoảng do chưa xác định nội dung, không phải khoảng tin cậy thống kê.',
              'Nếu full_scope_mean trong JSON là null thì chưa có điểm chính xác cho cả bộ; không công bố điểm tập con thành điểm cả bộ.',
              'Gold đã duyệt vẫn có thể gặp chunk chưa xác minh nguồn/vị trí. Cần xử lý alignment có bằng chứng, không hạ tiêu chuẩn để tăng số câu chấm được.',
              'JSON chứa từng câu và từng nhóm căn cứ để truy nguyên UNKNOWN, cùng latency và trạng thái vận hành.']
    return '\n'.join(lines)+'\n'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run-dir',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    import content_bench
    scored=args.out.with_name(args.out.stem+'.validated.json')
    r=build(content_bench.report_run(args.run_dir,scored))
    args.out.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
    args.out.with_suffix('.md').write_text(render(r),encoding='utf-8')
    print(r['label'])
    print('all_30_determined:',r['all_30_determined'])

if __name__=='__main__':
    main()
