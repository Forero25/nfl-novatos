"""Pruebas de analisis/equipos.py con datos simulados (sin DuckDB ni red)."""
import numpy as np
import pandas as pd
import pytest

from analisis.equipos import participacion_liga, qb_titular, regresiones


def _snaps(filas):
    return pd.DataFrame(filas, columns=["temporada", "equipo", "partido", "pos_snap", "snaps_of", "snaps_def", "novato"])


def test_participacion_liga_pondera_por_snaps():
    s = _snaps([
        (2020, "A", 1, "WR", 60, 0, True),
        (2020, "A", 1, "WR", 20, 0, False),
        (2020, "A", 1, "CB", 0, 30, False),
        (2020, "A", 1, "CB", 0, 10, True),
        (2021, "A", 2, "WR", 50, 0, False),
        (2021, "A", 2, "CB", 0, 40, True),
    ])
    p = participacion_liga(s).set_index("temporada")
    assert p.loc[2020, "ataque"] == pytest.approx(60 / 80)
    assert p.loc[2020, "defensa"] == pytest.approx(10 / 40)
    assert p.loc[2021, "ataque"] == 0
    assert p.loc[2021, "defensa"] == 1


def test_qb_titular_es_el_de_mas_snaps_y_el_empate_cuenta_al_novato():
    s = _snaps([
        # partido 1: el veterano juega más, el titular no es novato
        (2020, "A", 1, "QB", 50, 0, False),
        (2020, "A", 1, "QB", 15, 0, True),
        # partido 1, otro equipo: el novato es titular
        (2020, "B", 1, "QB", 70, 0, True),
        (2020, "B", 1, "WR", 90, 0, False),  # no es QB, no cuenta aunque tenga más snaps
        # partido 2: empate en snaps, cuenta el novato
        (2020, "A", 2, "QB", 30, 0, False),
        (2020, "A", 2, "QB", 30, 0, True),
        # partido 3: solo un QB veterano
        (2020, "B", 3, "QB", 64, 0, False),
    ])
    q = qb_titular(s).set_index("temporada")
    assert q.loc[2020, "partidos"] == 4  # un titular por partido y equipo
    assert q.loc[2020, "con_qb_novato"] == 2
    assert q.loc[2020, "pct"] == pytest.approx(0.5)


def _panel(beta_mismo, beta_siguiente, semilla=0, equipos=32, anios=range(2013, 2026)):
    """Panel simulado en el que 10 puntos porcentuales más de novatos mueven la diferencia en beta."""
    rng = np.random.default_rng(semilla)
    filas = []
    for k in range(equipos):
        efecto_eq = rng.normal(0, 2)
        dif_ant, efecto_pend = rng.normal(0, 4), 0.0
        for t in anios:
            part = rng.uniform(0.05, 0.35)
            dif = efecto_eq + 0.3 * dif_ant + beta_mismo * 10 * part + efecto_pend + rng.normal(0, 1.5)
            filas.append({"temporada": t, "equipo": f"E{k:02d}", "part_novatos": part, "dif_por_partido": dif,
                          "dif_previa": dif_ant if t > anios[0] else np.nan, "victorias": int(rng.integers(0, 18))})
            dif_ant, efecto_pend = dif, beta_siguiente * 10 * part
    e = pd.DataFrame(filas)
    return e.sample(frac=1, random_state=semilla)  # desordenado a propósito: la función debe ordenar


def test_regresiones_recuperan_los_efectos_simulados():
    r = regresiones(_panel(beta_mismo=-1.0, beta_siguiente=0.8))
    # tolerancia en vez de exigir que el IC cubra: con 32 grupos y efectos fijos con la diferencia rezagada
    # el error agrupado es algo optimista y el estimador tiene un sesgo pequeño de panel corto
    c = r["mismo_anio_controles"]
    assert c["coef"] == pytest.approx(-1.0, abs=0.3)
    assert c["p"] < 0.01
    s = r["anio_siguiente"]
    assert s["coef"] == pytest.approx(0.8, abs=0.3)
    assert s["p"] < 0.01
    # el año siguiente pierde la última temporada de cada equipo
    assert s["n"] == 32 * (len(range(2013, 2026)) - 1)
    assert c["n"] == 32 * (len(range(2013, 2026)) - 1)  # y la de control pierde la primera
    assert r["mismo_anio_simple"]["n"] == 32 * len(range(2013, 2026))


def test_regresiones_sin_efecto_no_lo_inventan():
    rechazos = sum(regresiones(_panel(0.0, 0.0, semilla=s))["mismo_anio_controles"]["p"] < 0.05 for s in range(20))
    assert rechazos <= 3  # con 20 paneles nulos se esperan cerca de 1 falso positivo


def test_extremos_y_descriptivo():
    e = _panel(0.0, 0.0)
    r = regresiones(e)
    assert r["descriptivo"]["max"] == pytest.approx(e.part_novatos.max())
    ext = r["extremos"]
    assert len(ext) == 5
    assert [x["part_novatos"] for x in ext] == pytest.approx(e.part_novatos.nlargest(5).tolist(), abs=1e-4)  # registros redondea a 4
    assert "dif_siguiente" not in e.columns  # no modifica el panel que recibe
