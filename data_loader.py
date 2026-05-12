import pandas as pd
import numpy as np
import os
import re
from datetime import datetime, timedelta

_cache = {}

ANOMALY_COLORS = {
    '设备启动': {'fill': 'rgba(46, 204, 113, 0.18)', 'border': '#2ecc71'},
    '设备停机': {'fill': 'rgba(231, 76, 60, 0.18)', 'border': '#e74c3c'},
    '反冲洗':   {'fill': 'rgba(52, 152, 219, 0.18)', 'border': '#3498db'},
    '短暂放气': {'fill': 'rgba(241, 196, 15, 0.22)', 'border': '#f1c40f'},
    '9井开井':  {'fill': 'rgba(155, 89, 182, 0.18)', 'border': '#9b59b6'},
    '9井关井':  {'fill': 'rgba(230, 126, 34, 0.18)', 'border': '#e67e22'},
    '其他':     {'fill': 'rgba(149, 165, 166, 0.18)', 'border': '#95a5a6'},
}

TRACE_COLORS = ['#2980b9', '#e74c3c', '#2ecc71', '#f39c12', '#9b59b6', '#1abc9c', '#e67e22']

DEFAULT_COLOR = {'fill': 'rgba(128, 128, 128, 0.15)', 'border': '#808080'}


def get_color(anomaly_type):
    return ANOMALY_COLORS.get(anomaly_type, DEFAULT_COLOR)


def list_datasets(data_dir='data'):
    datasets = []
    if not os.path.exists(data_dir):
        return datasets
    for name in sorted(os.listdir(data_dir)):
        path = os.path.join(data_dir, name)
        if not os.path.isdir(path):
            continue
        data_file = os.path.join(path, 'data.csv')
        if not os.path.exists(data_file):
            continue
        anno_file = os.path.join(path, 'anno_data.csv')
        size_mb = round(os.path.getsize(data_file) / (1024 * 1024), 1)
        datasets.append({
            'name': name,
            'has_anno': os.path.exists(anno_file),
            'size_mb': size_mb,
        })
    return datasets


def get_dataset(name, data_dir='data'):
    if name in _cache:
        return _cache[name]
    ds = Dataset(name, data_dir)
    ds.load()
    _cache[name] = ds
    return ds


class Dataset:
    def __init__(self, name, data_dir='data'):
        self.name = name
        self.data_dir = data_dir
        self.df = None
        self.anno = None
        self.variables = []
        self.anomaly_types = []
        self.time_min = None
        self.time_max = None
        self._start_time = None
        self._day_offsets = {}

    def load(self):
        base = os.path.join(self.data_dir, self.name)
        self.df = pd.read_csv(
            os.path.join(base, 'data.csv'),
            index_col=0,
            dtype={'秒序号': np.float64, '时刻': np.float64},
        )
        self.df['time'] = pd.to_datetime(self.df['time'], format='mixed', errors='coerce')
        self.df = self.df.dropna(subset=['time']).reset_index(drop=True)

        exclude = {'秒序号', '时刻', 'time'}
        self.variables = [c for c in self.df.columns if c not in exclude]

        self.time_min = self.df['time'].iloc[0]
        self.time_max = self.df['time'].iloc[-1]
        self._start_time = self.time_min

        dates = self.df['time'].dt.date
        self._day_offsets = self.df.groupby(dates)['秒序号'].first().to_dict()

        anno_path = os.path.join(base, 'anno_data.csv')
        if os.path.exists(anno_path):
            self._load_annotations(anno_path)

    def _load_annotations(self, path):
        raw = pd.read_csv(path)
        raw.columns = [c.strip() for c in raw.columns]
        cols_to_keep = [c for c in raw.columns if c and not c.startswith('Unnamed')]
        raw = raw[cols_to_keep]
        raw = raw.dropna(subset=['type'])
        raw['type'] = raw['type'].str.strip()
        raw['date'] = raw['date'].str.strip()

        year = self._start_time.year
        first_date = self._start_time.date()
        first_date_midnight = datetime.combine(first_date, datetime.min.time())
        data_start_offset = (self._start_time - first_date_midnight).total_seconds()

        records = []
        for _, row in raw.iterrows():
            parsed_date = self._parse_date(row['date'], year)
            if parsed_date is None:
                continue

            if parsed_date in self._day_offsets:
                offset = self._day_offsets[parsed_date]
            else:
                day_midnight = datetime.combine(parsed_date, datetime.min.time())
                offset = (day_midnight - first_date_midnight - timedelta(seconds=data_start_offset)).total_seconds()
                if parsed_date == first_date:
                    offset = 0

            abs_s = int(offset + row['start'])
            abs_e = int(offset + row['end'])
            t_start = self._start_time + timedelta(seconds=abs_s)
            t_end = self._start_time + timedelta(seconds=abs_e)
            has_data = abs_s < len(self.df) and abs_e >= 0
            records.append({
                'date_str': row['date'],
                'start_sec': abs_s,
                'end_sec': abs_e,
                'start_time': t_start,
                'end_time': t_end,
                'type': row['type'],
                'duration': abs_e - abs_s,
                'has_data': has_data,
            })

        self.anno = pd.DataFrame(records)
        if len(self.anno) > 0:
            self.anomaly_types = sorted(self.anno['type'].unique().tolist())
            anno_max = self.anno['end_time'].max()
            if pd.notna(anno_max) and anno_max > self.time_max:
                self.time_max = anno_max
        else:
            self.anomaly_types = []

    @staticmethod
    def _parse_date(s, year):
        m = re.match(r'(\d+)月(\d+)日', str(s))
        if m:
            return datetime(year, int(m.group(1)), int(m.group(2))).date()
        return None

    def get_time_slice(self, start_time, end_time, max_points=8000):
        s = max(0, int((start_time - self._start_time).total_seconds()))
        e = min(len(self.df) - 1, int((end_time - self._start_time).total_seconds()))
        if s > e:
            return self.df.iloc[0:0]
        chunk = self.df.iloc[s:e + 1]
        if len(chunk) > max_points:
            step = max(1, len(chunk) // max_points)
            chunk = chunk.iloc[::step]
        return chunk

    def get_sec_slice(self, start_sec, end_sec):
        s = max(0, int(start_sec))
        e = min(len(self.df) - 1, int(end_sec))
        if s > e or s >= len(self.df):
            return self.df.iloc[0:0]
        return self.df.iloc[s:e + 1]

    def get_anomalies_in_range(self, start_time=None, end_time=None, anomaly_types=None):
        if self.anno is None or len(self.anno) == 0:
            return pd.DataFrame()
        mask = pd.Series(True, index=self.anno.index)
        if start_time is not None:
            mask &= self.anno['end_time'] >= start_time
        if end_time is not None:
            mask &= self.anno['start_time'] <= end_time
        if anomaly_types is not None:
            if isinstance(anomaly_types, str):
                anomaly_types = [anomaly_types]
            mask &= self.anno['type'].isin(anomaly_types)
        return self.anno[mask].reset_index(drop=True)

    def get_dates(self):
        all_dates = set(self._day_offsets.keys())
        if self.anno is not None and len(self.anno) > 0:
            for t in self.anno['start_time']:
                if pd.notna(t):
                    all_dates.add(t.date())
            for t in self.anno['end_time']:
                if pd.notna(t):
                    all_dates.add(t.date())
        return sorted(all_dates)

    def get_normal_segments(self, duration=300, count=5):
        """Get segments of data that are NOT anomalous."""
        if self.anno is None or len(self.anno) == 0:
            mid = len(self.df) // 2
            return [(mid, mid + duration)]

        anomaly_intervals = list(zip(
            self.anno['start_sec'].values,
            self.anno['end_sec'].values,
        ))
        anomaly_intervals.sort()

        normal_segs = []
        prev_end = 0
        for a_start, a_end in anomaly_intervals:
            gap = a_start - prev_end
            if gap >= duration + 60:
                seg_start = prev_end + 30
                normal_segs.append((seg_start, seg_start + duration))
                if len(normal_segs) >= count:
                    break
            prev_end = max(prev_end, a_end)

        if len(normal_segs) < count:
            last = anomaly_intervals[-1][1] if anomaly_intervals else 0
            if last + duration + 30 < len(self.df):
                normal_segs.append((last + 30, last + 30 + duration))

        return normal_segs
