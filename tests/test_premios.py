"""Pruebas de la lectura de los premios de Wikipedia y de la validación contra ellos, sin descargar nada."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingesta"))
import premios  # noqa: E402
from analisis.mejores import validar  # noqa: E402

# Wikitexto con las variantes que usa la página: año con enlace a la temporada o suelto, jugador con
# {{sortname}} o con [[enlace|etiqueta]], aclaraciones entre paréntesis y filas de notas.
TABLA = """{| class="wikitable"
! Season !! Player !! Team
|-
| [[2009 NFL season|2009]] || {{sortname|Percy|Harvin}} || [[Minnesota Vikings]]
|-
| [[2010 NFL season|2010]] || {{sortname|Sam|Bradford}} || [[St. Louis Rams]]
|-
| [[2011 NFL season|2011]] || [[Cam Newton]] || [[Carolina Panthers]]
|-
| [[2012 NFL season|2012]] || [[Robert Griffin III (American football)|Robert Griffin III]] || [[Washington Redskins]]
|-
| 2013
| [[Eddie Lacy]] || [[Green Bay Packers]]
|-
| [[2013 NFL season|2013]] || [[Keenan Allen]] || segunda fila del mismo año: no se usa
|-
| Notas: el voto lo hace un panel de periodistas
|}"""


def test_ganadores_lee_las_variantes_de_la_tabla():
    assert premios.ganadores(TABLA) == [(2010, "Sam Bradford"), (2011, "Cam Newton"),
                                        (2012, "Robert Griffin III"), (2013, "Eddie Lacy")]


def test_ganadores_respeta_el_primer_anio():
    assert premios.ganadores(TABLA, desde=2009)[0] == (2009, "Percy Harvin")
    assert premios.ganadores(TABLA, desde=2014) == []


def test_ganadores_sin_tabla_no_inventa_filas():
    assert premios.ganadores("Texto sin tabla de premios.") == []


def _novatos():
    filas = [
        # temporada, nombre, grupo, valor de reemplazo, EPA destacado, pick
        (2020, "Justin Herbert", "QB", 90.0, None, 6), (2020, "Joe Burrow", "QB", 40.0, None, 1),
        (2020, "Justin Jefferson", "WR", 70.0, None, 22),
        (2020, "Chase Young", "DL", None, 30.0, 2), (2020, "Patrick Queen", "LB", None, 35.0, 28),
        (2021, "Ja'Marr Chase", "WR", 80.0, None, 5), (2021, "Mac Jones", "QB", 85.0, None, 15),
        (2021, "Micah Parsons", "LB", None, 50.0, 12),
    ]
    t = pd.DataFrame(filas, columns=["temporada", "nombre", "grupo", "valor_reemplazo", "epa_destacado", "pick"])
    t["novato"] = True
    return t


def test_validar_ubica_al_ganador_en_el_ranking_de_los_datos():
    pr = pd.DataFrame({"premio": ["ofensivo", "ofensivo", "defensivo", "defensivo"],
                       "temporada": [2020, 2021, 2020, 2021],
                       "nombre": ["Justin Herbert", "JaMarr Chase", "Chase Young", "Micah Parsons"]})
    v = validar(_novatos(), pr)
    of = {f["temporada"]: f for f in v["ofensivo"]["filas"]}
    assert of[2020]["puesto"] == 1 and of[2020]["lider_datos"] == "Justin Herbert"
    # El nombre se cruza aunque Wikipedia y los datos escriban distinto el apóstrofo.
    assert of[2021]["puesto"] == 2 and of[2021]["lider_datos"] == "Mac Jones"
    assert v["ofensivo"]["primero"] == 1 and v["ofensivo"]["top3"] == 2 and v["ofensivo"]["mediana_puesto"] == 1.5
    de = {f["temporada"]: f for f in v["defensivo"]["filas"]}
    assert de[2020]["puesto"] == 2 and de[2021]["puesto"] == 1


def test_validar_deja_vacio_al_ganador_que_no_aparece():
    pr = pd.DataFrame({"premio": ["ofensivo", "defensivo"], "temporada": [2020, 2020],
                       "nombre": ["Jugador Inexistente", "Chase Young"]})
    v = validar(_novatos(), pr)["ofensivo"]
    assert v["filas"][0]["puesto"] is None and v["n"] == 1 and v["mediana_puesto"] is None


def _pagina(n_ofensivo=16, n_defensivo=16):
    def seccion(nombre, n):
        filas = "".join(f"|-\n| [[{2010 + i} NFL season|{2010 + i}]] || [[Jugador {nombre} {i}]] || [[Equipo]]\n" for i in range(n))
        return f"==={nombre}===\n{{| class=\"wikitable\"\n! Season !! Player !! Team\n{filas}|}}\n"
    return "==Winners==\n" + seccion("Offensive", n_ofensivo) + seccion("Defensive", n_defensivo) + "==See also==\n"


def test_main_escribe_las_dos_secciones(tmp_path):
    salida = tmp_path / "entradas" / "premios.csv"
    premios.main(salida, wikitexto=lambda titulo: _pagina())
    d = pd.read_csv(salida)
    assert list(d.columns) == ["premio", "temporada", "nombre"]
    assert d.premio.value_counts().to_dict() == {"ofensivo": 16, "defensivo": 16}
    assert d.iloc[-1].tolist() == ["defensivo", 2025, "Jugador Defensive 15"]
    assert not list(salida.parent.glob("*.parcial"))


def test_main_escribe_en_utf8_los_nombres_con_tildes(tmp_path):
    """El CSV se escribe en UTF-8 sea cual sea la codificación del sistema: analisis/mejores.py lo lee así."""
    salida = tmp_path / "premios.csv"
    premios.main(salida, wikitexto=lambda titulo: _pagina().replace("Jugador Offensive 3", "José Ñúñez"))
    assert "ofensivo,2013,José Ñúñez".encode("utf-8") in salida.read_bytes()
    assert (pd.read_csv(salida).nombre == "José Ñúñez").sum() == 1


def test_main_no_toca_el_archivo_si_falta_una_seccion(tmp_path):
    salida = tmp_path / "premios.csv"
    salida.write_text("premio,temporada,nombre\nofensivo,2010,Sam Bradford\n", encoding="utf-8")
    import pytest
    with pytest.raises(SystemExit, match="pocos ganadores en Defensive"):
        premios.main(salida, wikitexto=lambda titulo: _pagina(n_defensivo=3))
    assert salida.read_text(encoding="utf-8") == "premio,temporada,nombre\nofensivo,2010,Sam Bradford\n"


def test_wikitexto_reintenta_un_503(monkeypatch):
    import io
    import json
    import urllib.error
    respuestas = iter([urllib.error.HTTPError("u", 503, "no", {}, None),
                       io.BytesIO(json.dumps({"parse": {"wikitext": "texto"}}).encode())])

    def urlopen(req, timeout):
        r = next(respuestas)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(premios.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(premios.time, "sleep", lambda s: None)
    assert premios.wikitexto("AP NFL Offensive Rookie of the Year") == "texto"


def test_wikitexto_se_detiene_si_la_api_responde_con_error(monkeypatch):
    import io
    import json
    import pytest
    monkeypatch.setattr(premios.urllib.request, "urlopen",
                        lambda req, timeout: io.BytesIO(json.dumps({"error": {"code": "missingtitle"}}).encode()))
    with pytest.raises(SystemExit, match="missingtitle"):
        premios.wikitexto("Página que no existe")
