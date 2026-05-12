from dash import html, dcc, callback, Input, Output, State, no_update
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from data_loader import get_dataset, get_color, TRACE_COLORS


def layout(dataset_name):
    ds = get_dataset(dataset_name)
    dates = ds.get_dates()
    first_type = ds.anomaly_types[0] if ds.anomaly_types else None

    sidebar = dbc.Card([
        dbc.CardHeader([
            html.I(className="bi bi-funnel-fill me-2"),
            html.Strong("筛选条件"),
        ]),
        dbc.CardBody([
            html.Label("日期范围", className="fw-bold small mb-1"),
            dcc.DatePickerRange(
                id='an-date-range',
                min_date_allowed=ds.time_min.date(),
                max_date_allowed=ds.time_max.date(),
                start_date=dates[0] if dates else ds.time_min.date(),
                end_date=dates[-1] if dates else ds.time_max.date(),
                display_format='YYYY-MM-DD',
                className="w-100 mb-3",
            ),

            html.Hr(className="my-2"),
            html.Label("变量选择", className="fw-bold small mb-1"),
            dbc.Checklist(
                id='an-variables',
                options=[{'label': v, 'value': v} for v in ds.variables],
                value=ds.variables[:],
                className="mb-3 var-checklist",
                input_class_name="me-1",
                label_class_name="small",
            ),

            html.Hr(className="my-2"),
            html.Label("异常类型（单选）", className="fw-bold small mb-1"),
            dbc.RadioItems(
                id='an-anomaly-type',
                options=[{'label': t, 'value': t} for t in ds.anomaly_types],
                value=first_type,
                className="mb-3",
                input_class_name="me-1",
                label_class_name="small",
            ),

            html.Hr(className="my-2"),
            html.Label("展示布局", className="fw-bold small mb-1"),
            dbc.RadioItems(
                id='an-grid-size',
                options=[
                    {'label': '2 × 2', 'value': 2},
                    {'label': '3 × 3', 'value': 3},
                    {'label': '4 × 4', 'value': 4},
                ],
                value=2,
                inline=True,
                className="mb-3",
                input_class_name="me-1",
                label_class_name="small me-3",
            ),

            html.Hr(className="my-2"),
            html.Label("分页", className="fw-bold small mb-1"),
            html.Div([
                dbc.ButtonGroup([
                    dbc.Button(html.I(className="bi bi-chevron-left"), id='an-prev',
                               color="outline-primary", size="sm"),
                    dbc.Button("1 / 1", id='an-page-info', color="light", size="sm", disabled=True),
                    dbc.Button(html.I(className="bi bi-chevron-right"), id='an-next',
                               color="outline-primary", size="sm"),
                ], className="w-100"),
            ]),
            dcc.Store(id='an-current-page', data=1),
        ], className="sidebar-body"),
    ], className="shadow-sm h-100")

    main_area = html.Div([
        dcc.Graph(
            id='an-chart',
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
    Output('an-current-page', 'data'),
    Input('an-prev', 'n_clicks'),
    Input('an-next', 'n_clicks'),
    Input('an-anomaly-type', 'value'),
    Input('an-date-range', 'start_date'),
    Input('an-date-range', 'end_date'),
    Input('an-grid-size', 'value'),
    State('an-current-page', 'data'),
    State('selected-dataset', 'data'),
    prevent_initial_call=True,
)
def update_page_number(prev_click, next_click, anomaly_type, start_date, end_date,
                       grid_size, current_page, dataset_name):
    if not dataset_name:
        return 1

    from dash import ctx
    trigger = ctx.triggered_id

    if trigger in ('an-anomaly-type', 'an-date-range', 'an-grid-size'):
        return 1

    ds = get_dataset(dataset_name)
    from datetime import datetime
    try:
        t_start = datetime.strptime(f"{start_date} 00:00:00", "%Y-%m-%d %H:%M:%S")
        t_end = datetime.strptime(f"{end_date} 23:59:59", "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return 1

    filtered = ds.get_anomalies_in_range(t_start, t_end, anomaly_type)
    n_per_page = grid_size ** 2
    total_pages = max(1, -(-len(filtered) // n_per_page))

    if trigger == 'an-prev':
        return max(1, (current_page or 1) - 1)
    elif trigger == 'an-next':
        return min(total_pages, (current_page or 1) + 1)
    return 1


@callback(
    Output('an-chart', 'figure'),
    Output('an-page-info', 'children'),
    Input('an-current-page', 'data'),
    Input('an-variables', 'value'),
    Input('an-anomaly-type', 'value'),
    Input('an-grid-size', 'value'),
    Input('an-date-range', 'start_date'),
    Input('an-date-range', 'end_date'),
    State('selected-dataset', 'data'),
)
def update_anomaly_grid(current_page, variables, anomaly_type, grid_size,
                        start_date, end_date, dataset_name):
    if not dataset_name or not variables or not anomaly_type:
        fig = go.Figure()
        fig.update_layout(template='plotly_white', annotations=[
            dict(text="请选择异常类型和变量", xref='paper', yref='paper',
                 x=0.5, y=0.5, showarrow=False, font_size=16, font_color='#999'),
        ])
        return fig, "0 / 0"

    ds = get_dataset(dataset_name)
    from datetime import datetime
    try:
        t_start = datetime.strptime(f"{start_date} 00:00:00", "%Y-%m-%d %H:%M:%S")
        t_end = datetime.strptime(f"{end_date} 23:59:59", "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return go.Figure(), "0 / 0"

    filtered = ds.get_anomalies_in_range(t_start, t_end, anomaly_type)

    n_per_page = grid_size ** 2
    total_pages = max(1, -(-len(filtered) // n_per_page))
    page = min(max(1, current_page or 1), total_pages)
    start_idx = (page - 1) * n_per_page
    end_idx = min(start_idx + n_per_page, len(filtered))
    page_items = filtered.iloc[start_idx:end_idx]

    if len(page_items) == 0:
        fig = go.Figure()
        fig.update_layout(template='plotly_white', annotations=[
            dict(text="所选条件下无异常数据", xref='paper', yref='paper',
                 x=0.5, y=0.5, showarrow=False, font_size=16, font_color='#999'),
        ])
        return fig, f"0 / 0"

    padding = 30
    n_rows = grid_size
    n_cols = grid_size

    subplot_titles = []
    for i in range(n_per_page):
        if i < len(page_items):
            row_data = page_items.iloc[i]
            ts = row_data['start_time'].strftime('%m-%d %H:%M:%S')
            dur = row_data['duration']
            subplot_titles.append(f"{row_data['type']} | {ts} ({dur}s)")
        else:
            subplot_titles.append("")

    fig = make_subplots(
        rows=n_rows, cols=n_cols,
        subplot_titles=subplot_titles,
        vertical_spacing=0.08,
        horizontal_spacing=0.06,
    )

    ac = get_color(anomaly_type)
    show_legend_vars = set()

    for idx in range(len(page_items)):
        r = idx // n_cols + 1
        c = idx % n_cols + 1
        anno_row = page_items.iloc[idx]

        s = max(0, anno_row['start_sec'] - padding)
        e = min(len(ds.df) - 1, anno_row['end_sec'] + padding)
        window = ds.df.iloc[s:e + 1]

        for vi, var in enumerate(variables):
            color = TRACE_COLORS[vi % len(TRACE_COLORS)]
            show_legend = var not in show_legend_vars
            fig.add_trace(
                go.Scatter(
                    x=window['time'], y=window[var],
                    mode='lines', name=var,
                    line={'width': 1, 'color': color},
                    showlegend=show_legend,
                    legendgroup=var,
                    hovertemplate=f'{var}: %{{y:.4f}}<extra></extra>',
                ),
                row=r, col=c,
            )
            show_legend_vars.add(var)

        fig.add_vrect(
            x0=anno_row['start_time'], x1=anno_row['end_time'],
            fillcolor=ac['fill'],
            line=dict(color=ac['border'], width=1, dash='dot'),
            layer='below',
            row=r, col=c,
        )

    for i in range(n_rows):
        for j in range(n_cols):
            fig.update_xaxes(tickfont_size=8, tickangle=-30, row=i + 1, col=j + 1)
            fig.update_yaxes(tickfont_size=8, row=i + 1, col=j + 1)

    fig.update_layout(
        template='plotly_white',
        height=max(500, n_rows * 250),
        showlegend=True,
        legend=dict(orientation='h', yanchor='bottom', y=1.01, xanchor='center', x=0.5,
                    font_size=10),
        margin=dict(l=40, r=20, t=60, b=30),
    )
    fig.update_annotations(font_size=10)

    return fig, f"{page} / {total_pages}"
