from dash import html, dcc, callback, Input, Output, State, no_update
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime
from data_loader import get_dataset, get_color, TRACE_COLORS


def layout(dataset_name):
    ds = get_dataset(dataset_name)
    dates = ds.get_dates()
    first_date = dates[0] if dates else ds.time_min.date()

    sidebar = dbc.Card([
        dbc.CardHeader([
            html.I(className="bi bi-funnel-fill me-2"),
            html.Strong("筛选条件"),
        ]),
        dbc.CardBody([
            html.Label("日期范围", className="fw-bold small mb-1"),
            dcc.DatePickerRange(
                id='pv-date-range',
                min_date_allowed=ds.time_min.date(),
                max_date_allowed=ds.time_max.date(),
                start_date=first_date,
                end_date=first_date,
                display_format='YYYY-MM-DD',
                className="w-100 mb-3",
            ),

            html.Label("开始时间", className="fw-bold small mb-1"),
            dbc.Input(
                id='pv-start-time', type='text', value='00:00:00',
                placeholder='HH:MM:SS', size="sm", className="mb-2",
            ),
            html.Label("结束时间", className="fw-bold small mb-1"),
            dbc.Input(
                id='pv-end-time', type='text', value='23:59:59',
                placeholder='HH:MM:SS', size="sm", className="mb-3",
            ),

            html.Hr(className="my-2"),
            html.Label("变量选择", className="fw-bold small mb-1"),
            dbc.Checklist(
                id='pv-variables',
                options=[{'label': v, 'value': v} for v in ds.variables],
                value=ds.variables[:],
                className="mb-3 var-checklist",
                input_class_name="me-1",
                label_class_name="small",
            ),

            html.Hr(className="my-2"),
            html.Label("异常类型", className="fw-bold small mb-1"),
            dbc.Checklist(
                id='pv-anomaly-types',
                options=[{'label': t, 'value': t} for t in ds.anomaly_types],
                value=ds.anomaly_types[:],
                className="mb-2 var-checklist",
                input_class_name="me-1",
                label_class_name="small",
            ),
        ], className="sidebar-body"),
    ], className="shadow-sm h-100")

    main_chart = html.Div([
        dcc.Graph(
            id='pv-chart',
            style={'height': 'calc(100vh - 100px)'},
            config={
                'scrollZoom': True,
                'displayModeBar': True,
                'modeBarButtonsToAdd': ['drawrect', 'eraseshape'],
                'locale': 'zh-CN',
            },
        ),
    ])

    return dbc.Container([
        dbc.Row([
            dbc.Col(sidebar, width=3, className="pe-2"),
            dbc.Col(main_chart, width=9, className="ps-2"),
        ], className="g-0 mt-2 px-3"),
    ], fluid=True)


@callback(
    Output('pv-chart', 'figure'),
    Input('pv-date-range', 'start_date'),
    Input('pv-date-range', 'end_date'),
    Input('pv-start-time', 'value'),
    Input('pv-end-time', 'value'),
    Input('pv-variables', 'value'),
    Input('pv-anomaly-types', 'value'),
    State('selected-dataset', 'data'),
)
def update_preview_chart(start_date, end_date, start_time, end_time,
                         variables, anomaly_types, dataset_name):
    if not dataset_name or not variables:
        return _empty_fig("请选择至少一个变量")

    ds = get_dataset(dataset_name)

    start_time = start_time or '00:00:00'
    end_time = end_time or '23:59:59'

    try:
        t_start = datetime.strptime(f"{start_date} {start_time}", "%Y-%m-%d %H:%M:%S")
        t_end = datetime.strptime(f"{end_date} {end_time}", "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return _empty_fig("时间格式错误，请使用 HH:MM:SS")

    chunk = ds.get_time_slice(t_start, t_end)
    if len(chunk) == 0:
        return _empty_fig("所选时间范围内无数据")

    n_vars = len(variables)
    fig = make_subplots(
        rows=n_vars, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        subplot_titles=variables,
    )

    for i, var in enumerate(variables):
        color = TRACE_COLORS[i % len(TRACE_COLORS)]
        fig.add_trace(
            go.Scattergl(
                x=chunk['time'], y=chunk[var],
                mode='lines', name=var,
                line={'width': 1.2, 'color': color},
                hovertemplate=f'{var}: %{{y:.4f}}<extra></extra>',
            ),
            row=i + 1, col=1,
        )
        fig.update_yaxes(
            title_text=var, title_font_size=10, title_standoff=5,
            tickfont_size=9, row=i + 1, col=1,
        )

    if anomaly_types:
        annos = ds.get_anomalies_in_range(t_start, t_end, anomaly_types)
        for _, anno_row in annos.iterrows():
            ac = get_color(anno_row['type'])
            for i in range(n_vars):
                fig.add_vrect(
                    x0=anno_row['start_time'], x1=anno_row['end_time'],
                    fillcolor=ac['fill'], line_width=0, layer='below',
                    row=i + 1, col=1,
                )
            fig.add_vrect(
                x0=anno_row['start_time'], x1=anno_row['end_time'],
                fillcolor=ac['fill'], line_width=0, layer='below',
                annotation_text=anno_row['type'],
                annotation_position='top left',
                annotation_font_size=9,
                annotation_font_color=ac['border'],
                row=1, col=1,
            )

    fig.update_layout(
        template='plotly_white',
        height=max(500, n_vars * 180),
        showlegend=True,
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='center', x=0.5),
        margin=dict(l=60, r=20, t=50, b=40),
        hovermode='x unified',
    )
    fig.update_xaxes(
        title_text='时间', row=n_vars, col=1,
        rangeslider=dict(visible=True, thickness=0.05),
    )

    return fig


def _empty_fig(msg="无数据"):
    fig = go.Figure()
    fig.update_layout(
        template='plotly_white',
        annotations=[dict(
            text=msg, xref='paper', yref='paper',
            x=0.5, y=0.5, showarrow=False, font_size=16, font_color='#999',
        )],
    )
    return fig
