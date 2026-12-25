"""Ganadores del Novato Ofensivo y Defensivo del Año de la AP, desde Wikipedia (CC BY-SA 4.0).

Se usa solo para validar las métricas: ¿el mejor novato según los datos coincide con el que eligieron los votantes?
Corre en GitHub Actions y guarda entradas/premios.csv.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PAGINA = "AP NFL Offensive Rookie of the Year"  # una sola página con las secciones ===Offensive=== y ===Defensive===
SECCIONES = {"ofensivo": "Offensive", "defensivo": "Defensive"}
SALIDA = Path(__file__).resolve().parents[1] / "entradas" / "premios.csv"


def wikitexto(titulo: str, intentos: int = 4, espera: float = 10) -> str:
    """Wikitexto de la página; reintenta cortes de red, 5xx y 429, pero no otros errores de la consulta."""
    q = urllib.parse.urlencode({"action": "parse", "page": titulo, "prop": "wikitext", "format": "json", "formatversion": 2, "redirects": 1})
    req = urllib.request.Request(f"https://en.wikipedia.org/w/api.php?{q}", headers={"User-Agent": "portafolio-nfl-novatos/1.0 (github.com/Forero25/nfl-novatos)"})
    for i in range(intentos):
        try:
            respuesta = json.load(urllib.request.urlopen(req, timeout=60))
            break
        except urllib.error.HTTPError as e:
            if (e.code < 500 and e.code != 429) or i == intentos - 1:
                raise
            print(f"reintento {i + 1} ({e.code})", file=sys.stderr)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if i == intentos - 1:
                raise
            print(f"reintento {i + 1} ({e})", file=sys.stderr)
        time.sleep(espera * (i + 1))
    if "parse" not in respuesta:  # la API responde 200 con {"error": ...} si la página no existe
        raise SystemExit(f"Wikipedia no devolvió la página {titulo}: {respuesta.get('error')}")
    return respuesta["parse"]["wikitext"]


def ganadores(texto: str, desde: int = 2010) -> list[tuple[int, str]]:
    """Recorre las filas de la tabla: cada fila trae el año de la temporada y luego el enlace al jugador."""
    filas = re.split(r"\n\|-", texto)
    out = []
    for f in filas:
        a = re.search(r"\[\[(\d{4}) NFL season\|", f) or re.search(r"\|\s*(\d{4})\s*\n", f)
        if not a:
            continue
        anio = int(a.group(1))
        resto = f[a.end():]
        j = re.search(r"\{\{sortname\|([^|}]+)\|([^|}]+)", resto) or re.search(r"\[\[([^\]|]+?)(?:\|([^\]]+))?\]\]", resto)
        if not j or anio < desde:
            continue
        nombre = f"{j.group(1)} {j.group(2)}" if "sortname" in j.group(0) else (j.group(2) or j.group(1))
        nombre = re.sub(r"\s*\(.*?\)$", "", nombre).strip()
        out.append((anio, nombre))
    vistos, final = set(), []
    for a, n in out:
        if a not in vistos:
            vistos.add(a); final.append((a, n))
    return final


def filas(texto: str) -> list[tuple[str, int, str]]:
    """(premio, temporada, nombre) de las dos secciones; se detiene si falta una o trae muy pocos ganadores."""
    out = []
    for premio, seccion in SECCIONES.items():
        m = re.search(r"===\s*" + seccion + r"\s*===(.*?)(?=\n===?[^=]|\Z)", texto, re.S)
        if not m:
            raise SystemExit(f"no encontré la sección {seccion}")
        g = ganadores(m.group(1))
        if len(g) < 15:
            raise SystemExit(f"muy pocos ganadores en {seccion}: {g}")
        print(premio, g)
        out += [(premio, a, n) for a, n in g]
    return out


def main(salida: Path = SALIDA, wikitexto=wikitexto) -> None:
    """Escribe el CSV solo después de leer y revisar las dos secciones. Antes se abría el archivo primero: si la
    descarga fallaba o faltaba la sección defensiva, entradas/premios.csv quedaba vacío o a medias."""
    datos = filas(wikitexto(PAGINA))
    salida.parent.mkdir(exist_ok=True)
    temporal = salida.with_suffix(".parcial")
    with open(temporal, "w", newline="", encoding="utf-8") as f:  # analisis/mejores.py lo lee en UTF-8
        w = csv.writer(f); w.writerow(["premio", "temporada", "nombre"])
        w.writerows(datos)
    temporal.replace(salida)


if __name__ == "__main__":
    main()
