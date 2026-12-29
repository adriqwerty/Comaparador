import datetime as dt
import fundly
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config("Comparador de fondos", "📊", layout="wide")
import html
import plotly.io as pio

COLORES = ["#0F5C55", "#2F3B45", "#B08D57", "#5B8DB8", "#9C5B5B",
           "#7A9E7E", "#6F6390", "#C27C4E", "#8A949C", "#3E7C91"]
pio.templates["ficha"] = pio.templates["plotly_white"]
pio.templates["ficha"].layout.update(
    colorway=COLORES, font=dict(family="IBM Plex Sans, sans-serif", color="#1F2428"),
    paper_bgcolor="white", plot_bgcolor="white", hovermode="x unified",
    legend=dict(orientation="h", y=-0.15, title_text=""), margin=dict(l=10, r=10, t=50, b=10))
px.defaults.template = "ficha"
px.defaults.color_discrete_sequence = COLORES

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&display=swap');
html, body, .stApp, h1, h2, h3, button, input, textarea {font-family:'IBM Plex Sans',sans-serif!important}
.stApp {background:#FAFAF9; color:#1F2428}
header[data-testid="stHeader"] {background:transparent}
.block-container {padding-top:2rem; max-width:1300px}
.stButton button[kind="primary"] {background:#0F5C55; border-color:#0F5C55; color:#fff}
[data-baseweb="tag"] {background:#E3EFEC!important; color:#1F2428!important; max-width:100%!important}
[data-baseweb="tag"] span {color:#1F2428!important; max-width:420px!important}
.cabecera {border-bottom:2px solid #1F2428; padding-bottom:12px; margin-bottom:20px}
.cabecera h1 {font-size:2rem; font-weight:600; margin:0; padding:0}
.cabecera p {color:#656D73; margin:4px 0 0}
.fondos {display:grid; grid-template-columns:repeat(auto-fill,minmax(230px,1fr)); gap:12px; margin-bottom:20px}
.fondo {background:#fff; border:1px solid #E4E4E1; border-top:4px solid; border-radius:6px; padding:12px 14px}
.fondo b {display:block; font-size:.9rem; font-weight:500; min-height:2.8em; line-height:1.4}
.fondo strong {font-size:1.6rem; font-weight:600; font-variant-numeric:tabular-nums}
.fondo small {color:#656D73; display:block}
[data-testid="stSidebar"] {background:#F1F1EF}
[data-testid="stMetric"] {background:#fff; border:1px solid #E4E4E1; border-radius:6px; padding:14px}
</style>""", unsafe_allow_html=True)

NOMBRES = {"ES0112231008": "Avantage Fund A FI", "IE00BDGV0290": "Guinness Global Equity Income D",
           "ES0173311103": "Renta 4 Multigestión Numantia", "IE00B2NXKW18": "Seilern World Growth EUR U R",
           "LU0168736675": "Sifter Fund Global PA"}
ETIQUETAS = {"id": "ISIN", "name": "Nombre", "type": "Tipo", "category": "Categoría", "provider": "Gestora",
             "currency": "Divisa", "domicile": "Domicilio", "ter": "TER", "size": "Patrimonio"}

@st.cache_data(ttl=43200, show_spinner=False)
def descargar(isin):
    inicio = (dt.date.today() - dt.timedelta(days=10 * 366)).isoformat()
    datos = fundly.history(isin, start=inicio, currency="EUR").to_pandas()
    serie = datos.squeeze("columns") if isinstance(datos, pd.DataFrame) else datos
    serie.index = pd.to_datetime(serie.index)
    try:
        ficha = fundly.instrument(isin).to_dict()
    except fundly.FundlyError:
        ficha = {"id": isin}
    return ficha, serie.dropna().sort_index()

def anualizada(s, anos):
    corte = s.index[-1] - pd.DateOffset(years=anos)
    if s.index[0] > corte:
        return None
    return ((s.iloc[-1] / s[:corte].iloc[-1]) ** (1 / anos) - 1) * 100

def metricas(s):
    m = {f"Rentab. {n}A anual. %": anualizada(s, n) for n in (1, 3, 5, 10)}
    fin_ano = s.resample("YE").last()
    anual = fin_ano.pct_change().dropna() * 100
    for fecha, v in anual.iloc[::-1].items():
        etiqueta = "En el año %" if fecha.year == s.index[-1].year else f"Año {fecha.year} %"
        m[etiqueta] = v
    mensual = s.resample("ME").last().pct_change().dropna()
    for n in (1, 3, 5):
        r = mensual.tail(n * 12)
        if len(mensual) < n * 12:
            continue
        vol = r.std() * 12 ** .5
        abajo = (r.clip(upper=0) ** 2).mean() ** .5 * 12 ** .5
        m[f"Volatilidad {n}A %"] = vol * 100
        m[f"Sharpe {n}A"] = r.mean() * 12 / vol if vol else None
        m[f"Sortino {n}A"] = r.mean() * 12 / abajo if abajo else None
    m["Máxima caída %"] = (s / s.cummax() - 1).min() * 100
    m["Peor mes %"] = mensual.min() * 100
    m["Mejor mes %"] = mensual.max() * 100
    m["Meses positivos %"] = (mensual > 0).mean() * 100
    return pd.Series(m, dtype=float)

def num(v, sufijo=""):
    return "—" if v is None or pd.isna(v) else f"{v:.2f}{sufijo}".replace(".", ",")

st.session_state.setdefault("nombres", dict(NOMBRES))
st.session_state.setdefault("isins", list(NOMBRES))

def anadir(isin, nombre):
    if len(st.session_state.isins) >= 10:
        st.toast("Máximo 10 fondos. Quita uno antes de añadir otro.")
    elif isin not in st.session_state.isins:
        st.session_state.nombres[isin] = nombre
        st.session_state.isins = st.session_state.isins + [isin]

st.markdown('<div class="cabecera"><h1>Comparador de fondos</h1>'
            '<p>Rentabilidad y riesgo de tus fondos, con datos en euros</p></div>', unsafe_allow_html=True)

with st.sidebar:
    st.header("Tus fondos")
    q = st.text_input("Añadir un fondo", placeholder="Nombre o ISIN, y pulsa Intro").strip()
    if q:
        try:
            encontrados = fundly.search(q, limit=6)
        except fundly.FundlyError as e:
            encontrados = []
            st.warning(f"No se ha podido buscar: {e}")
        if not encontrados:
            st.info("Sin resultados. Prueba con el ISIN completo.")
        for f in encontrados:
            st.markdown(f"**{f.name}**  \n{f.id}")
            st.button("Añadir", key=f"add_{f.id}", on_click=anadir, args=(f.id, f.name),
                      disabled=f.id in st.session_state.isins, use_container_width=True)
    st.multiselect("En la comparativa", list(st.session_state.nombres), key="isins",
                   max_selections=10, format_func=lambda i: st.session_state.nombres.get(i, i))

if not st.session_state.isins:
    st.info("Busca un fondo para empezar.")
    st.stop()

fichas, series = {}, {}
with st.spinner("Descargando datos…"):
    for isin in st.session_state.isins:
        try:
            ficha, serie = descargar(isin)
            nombre = ficha.get("name") or isin
            if nombre in series:
                nombre = f"{nombre} ({isin})"
            fichas[nombre], series[nombre] = ficha, serie
        except Exception as e:
            st.warning(f"{isin}: sin datos. {e}")
if not series:
    st.stop()

res = pd.DataFrame({n: metricas(s) for n, s in series.items()})
res = res.reindex(dict.fromkeys(i for n in series for i in metricas(series[n]).index))
st.caption(f"Último dato disponible: {max(x.index[-1] for x in series.values()):%d/%m/%Y}")
tarjetas = "".join(
    f'<div class="fondo" style="border-top-color:{COLORES[i % 10]}"><b>{html.escape(n)}</b>'
    f'<strong>{num(res[n].get("Rentab. 5A anual. %"), " %")}</strong><small>anual a 5 años</small>'
    f'<small>Volatilidad 3 años: {num(res[n].get("Volatilidad 3A %"), " %")}</small>'
    f'<small>Actualizado: {series[n].index[-1]:%d/%m/%Y}</small></div>'
    for i, n in enumerate(series))
st.markdown(f'<div class="fondos">{tarjetas}</div>', unsafe_allow_html=True)

def destacar(fila):
    v = fila.dropna()
    if len(v) < 2:
        return [""] * len(fila)
    mejor = v.min() if fila.name.startswith("Volatilidad") else v.max()
    return ["background-color:#E3EFEC;font-weight:600" if x == mejor else "" for x in fila]

t1, t2, t3 = st.tabs(["Comparativa", "Gráficos", "Ficha del fondo"])

with t1:
    st.caption("En verde, el mejor valor de cada fila.")
    st.dataframe(res.style.apply(destacar, axis=1).format(num), use_container_width=True, height=700)
    st.download_button("Descargar CSV", res.to_csv(sep=";", decimal=","), "comparativa.csv")

with t2:
    anos = st.radio("Periodo (años)", [1, 3, 5, 10], index=2, horizontal=True)
    precios = pd.DataFrame(series).sort_index().ffill().dropna()
    if len(precios) > 1:
        precios = precios[precios.index >= precios.index[-1] - pd.DateOffset(years=anos)]
        base = precios / precios.iloc[0] * 100
        ejes = {"value": "", "index": "", "variable": ""}
        st.caption(f"Periodo común desde el {precios.index[0]:%d/%m/%Y}")
        st.plotly_chart(px.line(base, title="Evolución (base 100)", labels=ejes), use_container_width=True)
        st.plotly_chart(px.line((precios / precios.cummax() - 1) * 100, title="Caídas desde máximos (%)",
                                labels=ejes), use_container_width=True)
        corr = precios.resample("ME").last().pct_change().corr().round(2)
        st.plotly_chart(px.imshow(corr, text_auto=True, zmin=-1, zmax=1, color_continuous_scale="RdBu_r",
                                  title="Correlación mensual"), use_container_width=True)
    else:
        st.info("Los fondos no tienen un periodo en común.")

with t3:
    elegido = st.selectbox("Fondo", list(series))
    ficha, s = fichas[elegido], series[elegido]
    st.subheader(elegido)
    for col, clave in zip(st.columns(4), ["Rentab. 1A anual. %", "Rentab. 5A anual. %",
                                          "Volatilidad 3A %", "Máxima caída %"]):
        col.metric(clave, num(res[elegido].get(clave)))
    st.caption(f"Último valor: {num(s.iloc[-1])} € a {s.index[-1]:%d/%m/%Y}")

    def barras(valores):
        v = pd.Series(valores, dtype=float)
        fig = px.bar(x=v.index, y=v.values)
        fig.update_traces(marker_color=["#BF342B" if x < 0 else "#409860" for x in v.fillna(0)],
                          text=["" if pd.isna(x) else num(x, "%") for x in v], textposition="outside",
                          hovertemplate="%{x}: %{text}<extra></extra>")
        fig.update_layout(xaxis_title="", yaxis_title="Rentabilidad (%)", xaxis_type="category", hovermode="closest")
        st.plotly_chart(fig, use_container_width=True)

    def desde(anos):
        corte = s.index[-1] - pd.DateOffset(years=anos)
        return None if s.index[0] > corte else (s.iloc[-1] / s[:corte].iloc[-1] - 1) * 100

    st.subheader("Rentabilidad")
    p1, p2 = st.tabs(["Por periodos", "Por años"])
    with p1:
        previo = s[s.index.year < s.index[-1].year]
        periodos = {"Año actual": (s.iloc[-1] / previo.iloc[-1] - 1) * 100 if len(previo) else None,
                    "Un año": desde(1)}
        periodos |= {f"{n} años": anualizada(s, n) for n in (2, 3, 5, 10)}
        barras(periodos)
        st.caption("Calculada en euros. A partir de 2 años, anualizada.")
    with p2:
        anual = s.resample("YE").last().pct_change().dropna() * 100
        barras({str(f.year): v for f, v in anual.tail(10).items()})

    st.subheader("Riesgo")
    st.caption("Alpha, beta, correlación y tracking error se calculan frente al MSCI World.")
    try:
        bench = descargar("IE00B4L5Y983")[1]  # ETF del MSCI World
    except Exception:
        bench = None
        st.warning("No se ha podido cargar el índice de referencia.")

    def riesgo(anos):
        if desde(anos) is None:
            st.info("No hay historial suficiente para este periodo.")
            return
        tramo = s[s.index >= s.index[-1] - pd.DateOffset(years=anos)]
        r = tramo.resample("W-FRI").last().ffill().pct_change().dropna()
        vol = r.std() * 52 ** .5
        filas = {"Rentabilidad": num(anualizada(s, anos), "%"), "Volatilidad": num(vol * 100, "%"),
                 "Máxima caída": num((tramo / tramo.cummax() - 1).min() * 100, "%"),
                 "Ratio de Sharpe": num(r.mean() * 52 / vol if vol else None)}
        if bench is not None:
            rb = bench.resample("W-FRI").last().ffill().pct_change()
            par = pd.concat([r, rb], axis=1, join="inner").dropna()
            if len(par) > 20:
                x, y = par.iloc[:, 1], par.iloc[:, 0]
                beta = y.cov(x) / x.var()
                corr = y.corr(x)
                te = (y - x).std() * 52 ** .5
                filas |= {"Alpha": num((y.mean() - beta * x.mean()) * 52 * 100), "Beta": num(beta),
                          "R cuadrado": num(corr ** 2 * 100), "Tracking error": num(te * 100),
                          "Correlación": num(corr * 100),
                          "Ratio de información": num((y - x).mean() * 52 / te if te else None)}
        st.table(pd.DataFrame({"Valor": filas}))

    for tab, anos in zip(st.tabs(["12 meses", "3 años", "5 años"]), (1, 3, 5)):
        with tab:
            riesgo(anos)

    st.subheader("Datos del fondo")
    datos = {ETIQUETAS.get(k, k): str(v) for k, v in ficha.items() if v not in (None, "", [], {})}
    st.table(pd.DataFrame({"Dato": datos}))
    st.plotly_chart(px.area(s, title="Valor liquidativo (€)", labels={"value": "", "index": ""})
                    .update_layout(showlegend=False), use_container_width=True)