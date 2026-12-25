"""Las cifras de «Lo que encontré» en el README salen de resultados/*.json.

El pipeline recalcula esos JSON cada martes durante la temporada y el bot los publica sin tocar el README; esta prueba
falla si una corrida mueve una cifra o un orden que el README afirma, en vez de dejar el texto viejo en silencio.
"""
import json
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parents[1]
README = (RAIZ / "README.md").read_text(encoding="utf-8")
HALLAZGOS = README.split("## Lo que encontré", 1)[1].split("\n## ", 1)[0]


def leer(nombre):
    return json.loads((RAIZ / "resultados" / f"{nombre}.json").read_text(encoding="utf-8"))


def co(x: float, decimales: int) -> str:
    return f"{x:.{decimales}f}".replace(".", ",")


def test_mejores_temporadas_de_novato_en_ataque():
    top = [(x["nombre"], x["temporada"]) for x in leer("mejores")["ofensivos"][:3]]
    (n1, t1), (n2, t2), (n3, t3) = top
    assert f"fue la de {n1} en {t1}" in HALLAZGOS
    assert f"La siguen {n2} ({t2}) y {n3} ({t3})" in HALLAZGOS


def test_robustez_al_nivel_de_reemplazo():
    variantes = {v["titulares"]["QB"]: v for v in leer("mejores")["robustez"]}
    primero = leer("mejores")["ofensivos"][0]
    # Con 24 o 40 QB titulares el primero no cambia, pero el segundo y el tercero sí.
    assert all(v["top5"][0] == f"{primero['nombre']} ({primero['temporada']})" for v in variantes.values())
    assert all(variantes[q]["top5"][1:3] != variantes[32]["top5"][1:3] for q in (24, 40))
    assert "(24 o 40 QB en vez de 32)" in HALLAZGOS
    assert f"coincide en {variantes[24]['coinciden_top10']} y {variantes[40]['coinciden_top10']} de 10 nombres" in HALLAZGOS


def test_coincidencia_con_los_votantes():
    v = leer("mejores")["validacion"]
    assert f"en {v['ofensivo']['primero']} de {v['ofensivo']['n']} temporadas" in HALLAZGOS
    assert f"en defensa {v['defensivo']['top3']} de {v['defensivo']['n']} ganadores quedan entre los tres primeros" in HALLAZGOS


def test_contrato_de_novato():
    qb = {f["etapa"]: f["valor_por_pct"] for f in leer("contratos")["valor"] if f["grupo"] == "QB"}
    assert f"cerca de {round(qb['Años 2 a 4'])} puntos de EPA sobre reemplazo" in HALLAZGOS
    assert f"un veterano, cerca de {round(qb['Año 5 en adelante'])}" in HALLAZGOS
    assert qb["Años 2 a 4"] > qb["Año 5 en adelante"]


def test_auc_de_los_modelos():
    auc = {m["modelo"]: m["auc"] for m in leer("prediccion")["metricas"]}
    assert f"(AUC {co(auc['Solo novato (logística)'], 2)}) supera a uno solo con el draft ({co(auc['Solo draft (logística)'], 2)})" in HALLAZGOS
    assert f"los dos juntos llegan a {co(auc['Draft + novato (logística)'], 2)}" in HALLAZGOS
    assert auc["Solo novato (logística)"] > auc["Solo draft (logística)"]


def test_equipos_con_novatos():
    r = leer("equipos")["resultados"]
    assert "pierden más ese año" in HALLAZGOS and "no anticipa que mejoren el siguiente" in HALLAZGOS
    assert r["mismo_anio_controles"]["ic_alto"] < 0 and r["mismo_anio_simple"]["ic_alto"] < 0
    assert r["anio_siguiente"]["ic_bajo"] < 0 < r["anio_siguiente"]["ic_alto"]
