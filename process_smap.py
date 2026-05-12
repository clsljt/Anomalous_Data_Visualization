"""
SMAP 原始数据转换脚本
将 raw/SMAP.csv（长格式）转换为 data/SMAP/ 下的 data.csv + anno_data.csv

用法:
    python process_smap.py
"""

import pandas as pd
import numpy as np
import os
from datetime import datetime, timedelta

RAW_PATH = 'raw/SMAP.csv'
OUTPUT_DIR = 'data/SMAP'
BASE_TIME = datetime(2021, 1, 1, 0, 0, 0)
SECONDS_PER_DAY = 86400


def main():
    print('[1/4] 读取原始数据...')
    raw = pd.read_csv(RAW_PATH)
    print(f'  原始行数: {len(raw):,}')
    print(f'  列标识: {sorted(raw["cols"].unique())}')

    sensor_cols = sorted([c for c in raw['cols'].unique() if c != 'label'])
    print(f'  传感器列数: {len(sensor_cols)}')

    print('[2/4] 宽表转换 (pivot)...')
    sensor_data = raw[raw['cols'] != 'label']
    label_data = raw[raw['cols'] == 'label'][['date', 'data']].copy()
    label_data.columns = ['date', 'label']
    label_data['label'] = label_data['label'].astype(float)

    pivoted = sensor_data.pivot(index='date', columns='cols', values='data')
    pivoted = pivoted.sort_index()
    pivoted.columns.name = None

    pivoted = pivoted.merge(label_data, left_index=True, right_on='date', how='left')
    pivoted = pivoted.sort_values('date').reset_index(drop=True)

    n_rows = len(pivoted)
    print(f'  宽表行数: {n_rows:,}')

    print('[3/4] 生成 data.csv...')
    timestamps = [BASE_TIME + timedelta(seconds=int(i)) for i in range(n_rows)]

    data_df = pd.DataFrame()
    data_df['秒序号'] = np.arange(n_rows, dtype=float)
    data_df['时刻'] = [t.hour + t.minute / 60.0 + t.second / 3600.0 for t in timestamps]
    for col in sensor_cols:
        data_df[col] = pivoted[col].values
    data_df['time'] = [t.strftime('%Y-%m-%d %H:%M:%S') for t in timestamps]

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    data_path = os.path.join(OUTPUT_DIR, 'data.csv')
    data_df.to_csv(data_path, index=True)
    size_mb = os.path.getsize(data_path) / (1024 * 1024)
    print(f'  已保存: {data_path} ({size_mb:.1f} MB)')

    print('[4/4] 生成 anno_data.csv...')
    labels = pivoted['label'].values
    segments = _find_segments(labels)
    print(f'  异常段数量: {len(segments)}')

    records = []
    for seg_start, seg_end in segments:
        t_start = BASE_TIME + timedelta(seconds=int(seg_start))
        day_date = t_start.date()
        day_midnight = datetime.combine(day_date, datetime.min.time())
        day_offset_start = int((t_start - day_midnight).total_seconds())

        t_end = BASE_TIME + timedelta(seconds=int(seg_end))
        day_offset_end = int((t_end - day_midnight).total_seconds())

        if t_end.date() != t_start.date():
            day_offset_end = int((t_end - day_midnight).total_seconds())

        date_str = f'{t_start.month}月{t_start.day}日'
        records.append({
            'date': date_str,
            'start': day_offset_start,
            'end': day_offset_end,
            'type': 'anomaly',
        })

    anno_df = pd.DataFrame(records)
    anno_path = os.path.join(OUTPUT_DIR, 'anno_data.csv')
    anno_df.to_csv(anno_path, index=False)
    print(f'  已保存: {anno_path}')

    print()
    print('转换完成!')
    print(f'  数据范围: {timestamps[0]} ~ {timestamps[-1]}')
    print(f'  传感器变量: {sensor_cols}')
    print(f'  异常段数: {len(segments)}')
    print(f'  输出目录: {OUTPUT_DIR}/')


def _find_segments(labels):
    segments = []
    in_seg = False
    start = 0
    for i, v in enumerate(labels):
        if v == 1.0 and not in_seg:
            start = i
            in_seg = True
        elif v != 1.0 and in_seg:
            segments.append((start, i - 1))
            in_seg = False
    if in_seg:
        segments.append((start, len(labels) - 1))
    return segments


if __name__ == '__main__':
    main()
