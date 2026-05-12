import dash
from dash import html, dcc, callback, Input, Output, State
import dash_bootstrap_components as dbc

app = dash.Dash(
    __name__,
    external_stylesheets=[
        dbc.themes.FLATLY,
        dbc.icons.BOOTSTRAP,
    ],
    suppress_callback_exceptions=True,
    title='异常数据可视化系统',
)

from pages import home, preview, anomaly, frequency  # noqa: E402

navbar = dbc.Navbar(
    dbc.Container([
        dbc.Row([
            dbc.Col(html.I(className="bi bi-graph-up-arrow me-2", style={"fontSize": "1.4rem"})),
            dbc.Col(dbc.NavbarBrand("异常数据可视化系统", className="fw-bold")),
        ], align="center", className="g-0"),
        dbc.Nav([
            dbc.NavItem(dbc.NavLink("首页", href="/", id="nav-home", className="px-3")),
            dbc.NavItem(dbc.NavLink("数据预览", href="/preview", id="nav-preview", className="px-3")),
            dbc.NavItem(dbc.NavLink("异常可视化", href="/anomaly", id="nav-anomaly", className="px-3")),
            dbc.NavItem(dbc.NavLink("频域分析", href="/frequency", id="nav-frequency", className="px-3")),
        ], navbar=True, className="ms-auto"),
    ], fluid=True),
    color="dark",
    dark=True,
    className="mb-0 shadow-sm",
    style={"zIndex": 1000},
)

app.layout = html.Div([
    dcc.Location(id='url', refresh=False),
    dcc.Store(id='selected-dataset', storage_type='session'),
    navbar,
    dcc.Loading(
        html.Div(id='page-content', className="page-wrapper"),
        type='dot',
        fullscreen=True,
        style={"backgroundColor": "rgba(255,255,255,0.7)"},
    ),
])


def _no_dataset_alert():
    return dbc.Container([
        dbc.Alert([
            html.H4("请先选择数据集", className="alert-heading"),
            html.P("请返回首页选择一个数据集后再进行分析。"),
            html.Hr(),
            dbc.Button("返回首页", href="/", color="primary", outline=True),
        ], color="info", className="mt-5 shadow-sm", style={"maxWidth": "500px", "margin": "0 auto"}),
    ], fluid=True)


@callback(
    Output('page-content', 'children'),
    Input('url', 'pathname'),
    Input('selected-dataset', 'data'),
)
def display_page(pathname, dataset_name):
    if pathname == '/preview':
        return preview.layout(dataset_name) if dataset_name else _no_dataset_alert()
    elif pathname == '/anomaly':
        return anomaly.layout(dataset_name) if dataset_name else _no_dataset_alert()
    elif pathname == '/frequency':
        return frequency.layout(dataset_name) if dataset_name else _no_dataset_alert()
    return home.layout()


@callback(
    Output('nav-home', 'active'),
    Output('nav-preview', 'active'),
    Output('nav-anomaly', 'active'),
    Output('nav-frequency', 'active'),
    Input('url', 'pathname'),
)
def update_active_nav(pathname):
    return (
        pathname == '/',
        pathname == '/preview',
        pathname == '/anomaly',
        pathname == '/frequency',
    )


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=8050)
