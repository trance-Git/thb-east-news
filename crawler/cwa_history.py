# -*- coding: utf-8 -*-
"""氣象署大雨特報／颱風警報歷史：把 data/cwa.json 裡每一報累積到 data/cwa-history.json。

氣象署資料集只留「最新一報」，大雨特報解除後就看不到當初發布了哪些縣，
平台的「機房特別巡查」需要知道某縣是不是真的發布過、什麼時候解除，所以另外保存歷史。

由 GitHub Actions（.github/workflows/cwa-history.yml）在中繼電腦每次推 data/cwa.json 時執行。
用法：python3 crawler/cwa_history.py [cwa.json ...]   （不給參數就讀 data/cwa.json）
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIST = os.path.join(ROOT, 'data', 'cwa-history.json')
KEEP_DAYS = 14
TW = timezone(timedelta(hours=8))
SETS = {'W-C0033-003': 'rain', 'W-C0034-001': 'typhoon'}


def parse_t(s):
    try:
        return datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except Exception:
        return None


def infos_of(node, msg_type=''):
    """走訪 JSON，找出 CAP info（有 headline / effective 的物件）；msgType 在外層 alert 上"""
    out = []
    if isinstance(node, list):
        for n in node:
            out += infos_of(n, msg_type)
    elif isinstance(node, dict):
        if node.get('msgType'):
            msg_type = node['msgType']
        if 'headline' in node or 'effective' in node:
            out.append((node, msg_type))
        else:
            for v in node.values():
                out += infos_of(v, msg_type)
    return out


def slim(info, msg_type):
    """只留平台判斷用得到的欄位，檔案才不會越長越大"""
    areas = info.get('area') or []
    if isinstance(areas, dict):
        areas = [areas]
    return {
        'effective': info.get('effective') or info.get('onset') or '',
        'onset': info.get('onset') or '',
        'expires': info.get('expires') or '',
        'headline': info.get('headline') or '',
        'event': info.get('event') or '',
        'msgType': msg_type or '',
        'parameter': info.get('parameter') or [],
        'description': str(info.get('description') or '')[:300],
        'area': [{'areaDesc': (a.get('areaDesc') if isinstance(a, dict) else str(a))} for a in areas],
    }


def key_of(kind, e):
    return '|'.join([kind, e['effective'], e['headline'], e['msgType'],
                     ','.join(sorted(a['areaDesc'] or '' for a in e['area']))])


def main(paths):
    hist = {'rain': [], 'typhoon': []}
    if os.path.exists(HIST):
        try:
            with open(HIST, encoding='utf-8') as f:
                old = json.load(f)
            hist['rain'] = old.get('rain') or []
            hist['typhoon'] = old.get('typhoon') or []
        except Exception as e:
            print('讀取舊歷史失敗，重新開始：', e)
    before = json.dumps(hist, ensure_ascii=False, sort_keys=True)

    seen = {key_of(k, e) for k in hist for e in hist[k]}
    for p in paths:
        try:
            with open(p, encoding='utf-8-sig') as f:
                bundle = json.load(f)
        except Exception as e:
            print('略過', p, e)
            continue
        ds = bundle.get('datasets') or {}
        for sid, kind in SETS.items():
            for info, mt in infos_of(ds.get(sid)):
                e = slim(info, mt)
                if not e['effective']:
                    continue
                k = key_of(kind, e)
                if k not in seen:
                    seen.add(k)
                    hist[kind].append(e)

    cut = datetime.now(TW) - timedelta(days=KEEP_DAYS)
    for kind in hist:
        hist[kind] = sorted((e for e in hist[kind] if (parse_t(e['effective']) or cut) >= cut),
                            key=lambda e: parse_t(e['effective']) or cut)

    after = json.dumps(hist, ensure_ascii=False, sort_keys=True)
    if after == before and os.path.exists(HIST):
        print('沒有新的特報')
        return
    with open(HIST, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(hist, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print('已更新：大雨 %d 報、颱風 %d 報' % (len(hist['rain']), len(hist['typhoon'])))


if __name__ == '__main__':
    args = []
    for a in sys.argv[1:]:   # 給資料夾＝依檔名排序讀裡面所有 .json（第一次建立歷史時用 git 舊版本補）
        if os.path.isdir(a):
            args += [os.path.join(a, n) for n in sorted(os.listdir(a)) if n.endswith('.json')]
        else:
            args.append(a)
    main(args or [os.path.join(ROOT, 'data', 'cwa.json')])
