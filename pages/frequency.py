from dash import html, dcc, callback, Input, Output, State, no_update
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import numpy as np
from data_loader import get_dataset, get_color, TRACE_COLORS


def layout(dataset_name):
    ds = get_dataset(dataset_name)
    first_type = ds.anomaly_types[0] if ds.anomaly_types else None

    sidebar = dbc.Card([
        dbc.CardHeader([
            html.I(className="bi bi-soundwave me-2"),
            html.Strong("分析设置"),
        ]),
        dbc.CardBody([
            html.Label("变量选择", className="fw-bold small mb-1"),
            dbc.Select(
                id='fq-variable',
                options=[{'label': v, 'value': v} for v in ds.variables],
                value=ds.variables[0] if ds.variables else None,
                className="mb-3",
            ),

            html.Hr(className="my-2"),
            html.Label("异常类型", className="fw-bold small mb-1"),
            dbc.Select(
                id='fq-anomaly-type',
                options=[{'label': t, 'value': t} for t in ds.anomaly_types],
                value=first_type,
                className="mb-3",
            ),

            html.Hr(className="my-2"),
            html.Label("异常事件", className="fw-bold small mb-1"),
            dbc.Select(id='fq-event', className="mb-3"),

            html.Hr(className="my-2"),
            html.Label("FFT 窗口长度", className="fw-bold small mb-1"),
            dbc.Select(
                id='fq-nperseg',
                options=[
                    {'label': '128', 'value': 128},
                    {'label': '256', 'value': 256},
                    {'label': '512', 'value': 512},
                    {'label': '1024', 'value': 1024},
                ],
                value=256,
                className="mb-3",
            ),

            html.Hr(className="my-2"),
            html.Label("分析模式", className="fw-bold small mb-1"),
            dbc.RadioItems(
                id='fq-mode',
                options=[
                    {'label': '功率谱密度 (PSD)', 'value': 'psd'},
                    {'label': 'FFT 幅值', 'value': 'fft'},
                    {'label': '时频对比', 'value': 'comparison'},
                ],
                value='comparison',
                className="mb-3",
                input_class_name="me-1",
                label_class_name="small",
            ),
        ], className="sidebar-body"),
    ], className="shadow-sm h-100")

    main_area = html.Div([
        dcc.Graph(
            id='fq-chart',
            style={'height': 'calc(100vh - 100px)'},
            config={'scrollZoom': True, 'locale': 'zh-CN'},
        ),
    ])

    return dbc.Container([
        dbc.Row([
            dbc.Col(sidebar, width=3, className="pe-2"),
            dbc.Col(main_area, width=9, className="ps-2"),
        ], className="g-0 mt-2 px-3"),
    ], fluid=True)


@callback(
    Output('fq-event', 'options'),
    Output('fq-event', 'value'),
    Input('fq-anomaly-type', 'value'),
    State('selected-dataset', 'data'),
)
def update_event_options(anomaly_type, dataset_name):
    if not dataset_name or not anomaly_type:
        return [], None
    ds = get_dataset(dataset_name)
    filtered = ds.get_anomalies_in_range(anomaly_types=anomaly_type)
    opts = []
    for i, (_, row) in enumerate(filtered.iterrows()):
        ts = row['start_time'].strftime('%m-%d %H:%M:%S')
        dur = row['duration']
        opts.append({'label': f"#{i + 1}  {ts} ({dur}s)", 'value': i})
    default = 0 if opts else None
    return opts, default


@callback(
    Output('fq-chart', 'figure'),
    Input('fq-variable', 'value'),
    Input('fq-anomaly-type', 'value'),
    Input('fq-event', 'value'),
    Input('fq-nperseg', 'value'),
    Input('fq-mode', 'value'),
    State('selected-dataset', 'data'),
)
def update_frequency_chart(variable, anomaly_type, event_idx, nperseg, mode, dataset_name):
    if not dataset_name or not variable or not anomaly_type or event_idx is None:
        fig = go.Figure()
        fig.update_layout(template='plotly_white', annotations=[
            dict(text="请选择变量和异常事件", xref='paper', yref='paper',
                 x=0.5, y=0.5, showarrow=False, font_size=16, font_color='#999'),
        ])
        return fig

    ds = get_dataset(dataset_name)
    nperseg = int(nperseg)
    event_idx = int(event_idx)

    filtered = ds.get_anomalies_in_range(anomaly_types=anomaly_type)
    if event_idx >= len(filtered):
        return go.Figure()

    anno_row = filtered.iloc[event_idx]
    anom_data = ds.get_sec_slice(anno_row['start_sec'], anno_row['end_sec'])
    anom_signal = anom_data[variable].values.astype(float)

    anom_with_context = ds.get_sec_slice(
        anno_row['start_sec'] - 30, anno_row['end_sec'] + 30
    )

    duration = len(anom_signal)
    normal_start = max(0, anno_row['start_sec'] - duration - 60)
    normal_end = normal_start + duration
    normal_data = ds.get_sec_slice(normal_start, normal_end)
    normal_signal = normal_data[variable].values.astype(float)

    if len(normal_signal) < 4 or len(anom_signal) < 4:
        fig = go.Figure()
        fig.update_layout(template='plotly_white', annotations=[
            dict(text="数据段过短，无法进行频域分析", xref='paper', yref='paper',
                 x=0.5, y=0.5, showarrow=False, font_size=16, font_color='#999'),
        ])
        return fig

    ac = get_color(anomaly_type)
    fs = 1.0

    if mode == 'comparison':
        return _build_comparison(
            anom_with_context, anom_signal, normal_signal, normal_data,
            variable, anno_row, nperseg, fs, ac
        )
    elif mode == 'psd':
        return _build_psd(anom_signal, normal_signal, variable, anno_row, nperseg, fs, ac)
    elif mode == 'fft':
        return _build_fft(anom_signal, normal_signal, variable, anno_row, fs, ac)

    return go.Figure()


def _build_comparison(anom_context, anom_signal, normal_signal, normal_data,
                      variable, anno_row, nperseg, fs, ac):
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=[
            f"异常段时域 ({anno_row['type']})",
            "正常段时域（对照）",
            "功率谱密度对比",
            "FFT 幅值对比",
        ],
        vertical_spacing=0.12, horizontal_spacing=0.08,
    )

    fig.add_trace(go.Scatter(
        x=list(range(len(anom_context))),
        y=anom_context[variable].values,
        mode='lines', name='异常段 (含上下文)',
        line={'width': 1.2, 'color': '#3498db'},
    ), row=1, col=1)

    padding = 30
    anom_start_in_context = padding
    anom_end_in_context = len(anom_context) - padding
    if anom_end_in_context > anom_start_in_context:
        fig.add_vrect(
            x0=anom_start_in_context, x1=anom_end_in_context,
            fillcolor=ac['fill'],
            line=dict(color=ac['border'], width=1, dash='dot'),
            layer='below', row=1, col=1,
        )

    fig.add_trace(go.Scatter(
        x=list(range(len(normal_data))),
        y=normal_data[variable].values,
        mode='lines', name='正常段',
        line={'width': 1.2, 'color': '#2ecc71'},
    ), row=1, col=2)

    from scipy import signal

    seg = min(nperseg, len(anom_signal) // 2) if len(anom_signal) >= 8 else len(anom_signal) // 2
    seg = max(seg, 4)

    f_a, psd_a = signal.welch(anom_signal, fs=fs, nperseg=seg)
    f_n, psd_n = signal.welch(normal_signal, fs=fs, nperseg=min(seg, len(normal_signal) // 2 or 4))

    fig.add_trace(go.Scatter(
        x=f_a, y=10 * np.log10(psd_a + 1e-12),
        mode='lines', name='异常 PSD',
        line={'width': 1.5, 'color': ac['border']},
    ), row=2, col=1)
    fig.add_trace(go.Scatter(
        x=f_n, y=10 * np.log10(psd_n + 1e-12),
        mode='lines', name='正常 PSD',
        line={'width': 1.5, 'color': '#2ecc71'},
    ), row=2, col=1)

    n_fft = max(len(anom_signal), len(normal_signal))
    fft_a = np.abs(np.fft.rfft(anom_signal, n=n_fft))
    fft_n = np.abs(np.fft.rfft(normal_signal, n=n_fft))
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / fs)

    fig.add_trace(go.Scatter(
        x=freqs, y=fft_a,
        mode='lines', name='异常 FFT',
        line={'width': 1.5, 'color': ac['border']},
    ), row=2, col=2)
    fig.add_trace(go.Scatter(
        x=freqs, y=fft_n,
        mode='lines', name='正常 FFT',
        line={'width': 1.5, 'color': '#2ecc71'},
    ), row=2, col=2)

    fig.update_xaxes(title_text='样本', row=1, col=1, title_font_size=10)
    fig.update_xaxes(title_text='样本', row=1, col=2, title_font_size=10)
    fig.update_xaxes(title_text='频率 (Hz)', row=2, col=1, title_font_size=10)
    fig.update_xaxes(title_text='频率 (Hz)', row=2, col=2, title_font_size=10)
    fig.update_yaxes(title_text=variable, row=1, col=1, title_font_size=10)
    fig.update_yaxes(title_text=variable, row=1, col=2, title_font_size=10)
    fig.update_yaxes(title_text='PSD (dB)', row=2, col=1, title_font_size=10)
    fig.update_yaxes(title_text='幅值', row=2, col=2, title_font_size=10)

    fig.update_layout(
        template='plotly_white',
        height=700,
        showlegend=True,
        legend=dict(orientation='h', yanchor='bottom', y=1.03, xanchor='center', x=0.5,
                    font_size=10),
        margin=dict(l=50, r=20, t=70, b=40),
    )
    return fig


def _build_psd(anom_signal, normal_signal, variable, anno_row, nperseg, fs, ac):
    from scipy import signal

    fig = make_subplots(
        rows=1, cols=2,
        subplot_titles=["线性尺度 PSD", "对数尺度 PSD"],
        horizontal_spacing=0.1,
    )

    seg_a = min(nperseg, len(anom_signal) // 2) if len(anom_signal) >= 8 else max(4, len(anom_signal) // 2)
    seg_n = min(nperseg, len(normal_signal) // 2) if len(normal_signal) >= 8 else max(4, len(normal_signal) // 2)

    f_a, psd_a = signal.welch(anom_signal, fs=fs, nperseg=seg_a)
    f_n, psd_n = signal.welch(normal_signal, fs=fs, nperseg=seg_n)

    for i, (title_suffix, transform) in enumerate([
        ("", lambda x: x),
        (" (dB)", lambda x: 10 * np.log10(x + 1e-12)),
    ]):
        fig.add_trace(go.Scatter(
            x=f_a, y=transform(psd_a),
            mode='lines', name=f'异常 ({anno_row["type"]})',
            line={'width': 1.5, 'color': ac['border']},
            showlegend=(i == 0),
            legendgroup='anomaly',
        ), row=1, col=i + 1)
        fig.add_trace(go.Scatter(
            x=f_n, y=transform(psd_n),
            mode='lines', name='正常',
            line={'width': 1.5, 'color': '#2ecc71'},
            showlegend=(i == 0),
            legendgroup='normal',
        ), row=1, col=i + 1)
        fig.update_xaxes(title_text='频率 (Hz)', row=1, col=i + 1, title_font_size=10)

    fig.update_yaxes(title_text=f'{variable} PSD', row=1, col=1, title_font_size=10)
    fig.update_yaxes(title_text=f'{variable} PSD (dB)', row=1, col=2, title_font_size=10)

    fig.update_layout(
        template='plotly_white',
        height=500,
        showlegend=True,
        legend=dict(orientation='h', yanchor='bottom', y=1.05, xanchor='center', x=0.5),
        margin=dict(l=50, r=20, t=60, b=40),
        title=dict(text=f"功率谱密度分析 — {variable} — {anno_row['type']}", font_size=14),
    )
    return fig


def _build_fft(anom_signal, normal_signal, variable, anno_row, fs, ac):
    fig = make_subplots(
        rows=2, cols=1,
        subplot_titles=[
            f"异常段 FFT 幅值 ({anno_row['type']})",
            "正常段 FFT 幅值（对照）",
        ],
        vertical_spacing=0.12,
    )

    n_fft = max(len(anom_signal), len(normal_signal))

    fft_a = np.abs(np.fft.rfft(anom_signal, n=n_fft))
    fft_n = np.abs(np.fft.rfft(normal_signal, n=n_fft))
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / fs)

    fig.add_trace(go.Scatter(
        x=freqs, y=fft_a, mode='lines', name='异常',
        line={'width': 1.5, 'color': ac['border']},
        fill='tozeroy', fillcolor=ac['fill'],
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=freqs, y=fft_n, mode='lines', name='正常',
        line={'width': 1.5, 'color': '#2ecc71'},
        fill='tozeroy', fillcolor='rgba(46, 204, 113, 0.1)',
    ), row=2, col=1)

    fig.update_xaxes(title_text='频率 (Hz)', title_font_size=10)
    fig.update_yaxes(title_text='幅值', title_font_size=10)

    fig.update_layout(
        template='plotly_white',
        height=600,
        showlegend=True,
        legend=dict(orientation='h', yanchor='bottom', y=1.03, xanchor='center', x=0.5),
        margin=dict(l=50, r=20, t=60, b=40),
        title=dict(text=f"FFT 分析 — {variable}", font_size=14),
    )
    return fig
