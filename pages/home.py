from dash import html, callback, Input, Output, ctx, ALL, no_update
import dash_bootstrap_components as dbc
from data_loader import list_datasets


def layout():
    datasets = list_datasets()

    if not datasets:
        return dbc.Container([
            dbc.Alert("在 data/ 目录下未找到数据集。请添加数据后刷新页面。",
                      color="warning", className="mt-5"),
        ])

    cards = []
    for ds in datasets:
        badge = dbc.Badge("已标注", color="success", className="ms-2") if ds['has_anno'] \
            else dbc.Badge("无标注", color="secondary", className="ms-2")

        card = dbc.Card([
            dbc.CardBody([
                html.Div([
                    html.I(className="bi bi-database-fill",
                           style={"fontSize": "2.5rem", "color": "#3498db"}),
                ], className="text-center mb-3"),
                html.H4([ds['name'], badge], className="card-title text-center"),
                html.Hr(),
                html.Div([
                    html.Div([
                        html.Span("数据大小", className="text-muted small"),
                        html.Br(),
                        html.Strong(f"{ds['size_mb']} MB"),
                    ], className="text-center"),
                ], className="mb-3"),
                dbc.Button([
                    html.I(className="bi bi-arrow-right-circle me-2"),
                    "选择此数据集",
                ], id={'type': 'select-btn', 'index': ds['name']},
                    color="primary", className="w-100 mt-2"),
            ])
        ], className="shadow-sm h-100 dataset-card")
        cards.append(dbc.Col(card, xs=12, sm=6, md=4, lg=3, className="mb-4"))

    return dbc.Container([
        html.Div([
            html.H2("选择数据集", className="fw-bold"),
            html.P("请选择一个数据集开始分析", className="text-muted"),
        ], className="mt-4 mb-4"),
        dbc.Row(cards, className="g-3"),
    ], fluid=True, className="px-4")


@callback(
    Output('selected-dataset', 'data'),
    Output('url', 'pathname'),
    Input({'type': 'select-btn', 'index': ALL}, 'n_clicks'),
    prevent_initial_call=True,
)
def on_select_dataset(clicks):
    if not clicks or not any(clicks):
        return no_update, no_update
    triggered = ctx.triggered_id
    if triggered is None:
        return no_update, no_update
    return triggered['index'], '/preview'
