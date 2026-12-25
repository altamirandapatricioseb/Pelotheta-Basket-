"""Recortes de wikitexto real (dic-2026), CC BY-SA, de es.wikipedia.org."""

from datetime import datetime
from types import SimpleNamespace
from typing import cast

from sources import wikipedia_leagues as wl
from sources.http_client import PoliteClient

# Liga Colombiana de Baloncesto 2026-I: tabla con plantillas y resultados con rowspan.
COLOMBIA = """
== Primera fase ==
=== Tabla de posiciones ===
{| class="center"
|- bgcolor=#F5F5F5
! width="20" |Pos.
! width="200" |Equipos
! width="20" |{{abreviatura|PTS|Puntos}}
! width="20" |{{abreviatura|PJ|Partidos jugados}}
! width="20" |{{abreviatura|PG|Partidos ganados}}
! width="20" |{{abreviatura|PP|Partidos perdidos}}
! width="20" |{{abreviatura|PCT|Porcentaje de victorias}}
! width="20" |{{abreviatura|PTFA|Puntos a favor}}
! width="20" |{{abreviatura|PTCO|Puntos en contra}}
! width="20" |{{abreviatura|DIF|Diferencia de puntos}}
|- align="center" bgcolor="#C5D2E4"
|1.
| align="left" |[[Toros del Valle]]
|26
|14
|12
|2
|.{{#expr: ((12 / 14) round 3) * 1000 mod 1000 }}
|1104
|824
| +280
|-
| colspan="9" | Fuente: DPB.
|}
=== Resultados ===
{| class="wikitable collapsible collapsed"
! colspan="7" align="center" |Jornada 1
|-
! width="100" |Local
! width="75" |Resultado
! width="100" |Visitante
! width="150" |Coliseo
! width="95" |Fecha
! Width="95" |Hora
! width="100" |Transmisión
|- align="center"
|Caribbean
|68-78
|bgcolor="#D0E7FF"|'''Paisas'''
|rowspan=2|Evangelista Mora
|rowspan=2|10 de abril
|17:00
|rowspan=8|Señal Colombia
|- align="center"
|bgcolor="#D0E7FF"|'''Toros'''
|78-62
|Sabios
|20:00
|}
"""

# Liga Nacional de Básquetbol 2024 (Paraguay): «Sports table» y «Partido de baloncesto».
PARAGUAY = """
== Torneo Apertura ==
=== Primera Etapa ===
{{#invoke:Sports table|main|style=WL
<!--Update team results here-->
|team1 =SJO|win_SJO=11 |loss_SJO=1 |gf_SJO=1062|ga_SJO=830
|name_SJO=[[Deportivo San José]]
}}
=== Finales ===
{{Partido de baloncesto
| date       = 1 de julio, 19:30
| team1      = '''[[Deportivo San José]]'''
| score1     = '''77'''
| score2     = 71
| team2      = [[Club Olimpia|Olimpia Kings]]
}}
"""

# Liga DOS 2026 (Chile): columna «Visita» y marcador dentro de un enlace.
CHILE = """
{|class="wikitable collapsible collapsed"
|-
!colspan=7|Semana 1
|-
!Local
!Resultado
!Visita
!Gimnasio
!Fecha
!Hora
|-
|Illapel Básquetbol
|[https://fibalivestats.dcd.shared.geniussports.com/u/CLNB/2817868/ 63-'''79''']
|bgcolor=#def|'''Sportiva Italiana
|Polideportivo de Illapel
|24 de marzo
|21:00
|}
"""

# Liga Federal 2026: zonas en líneas «;» y un separador de fila corrido.
FEDERAL = """
;<u>Conferencia Sur</u>
*;Grupo único
{|class="wikitable sortable"
|-
!width=35|Pos!!Equipo!!PJ!!PG!!PP!!GF!!GC!!Pts!!%
|-align="center" bgcolor=#ffff88
|\t1\t||align=left|\tPÉRFORA (PLAZA HUINCUL)\t<sup>'''''(PI)'''''</sup>||\t14\t||12||2||1184||1013||26||85,7
\t|-align="center"
|\t2\t||align=left|\tPLOTTIER||14||8||6||1098||1058||22||57,1
|}
"""


def test_colombia_tabla_y_partidos_con_nombre_completo() -> None:
    games, table = wl.parse_season(COLOMBIA, "col-liga-profesional", 2026)
    assert table == [
        {
            "posicion": 1,
            "team_name": "Toros del Valle",
            "pj": 14,
            "pg": 12,
            "pp": 2,
            "pf": 1104,
            "pc": 824,
            "dif": 280,
            "puntos": 26,
            "pct": 0.857,
            "grupo": "Primera fase",
        }
    ]
    assert [(g.played_at, g.home_name, g.away_name, g.home_points) for g in games] == [
        (datetime(2026, 4, 10, 17), "Caribbean", "Paisas", 68),
        (datetime(2026, 4, 10, 20), "Toros del Valle", "Sabios", 78),
    ]
    assert games[1].home_route == "toros-del-valle"


def test_paraguay_plantillas_sin_puntos_publicados() -> None:
    games, table = wl.parse_season(PARAGUAY, "par-liga-nacional", 2024)
    assert (table[0]["pj"], table[0]["pf"], table[0]["puntos"]) == (12, 1062, None)
    assert table[0]["grupo"] == "Torneo Apertura · Primera Etapa"
    (game,) = games
    assert (game.played_at, game.home_name, game.away_points) == (
        datetime(2024, 7, 1, 19, 30),
        "Deportivo San José",
        71,
    )


def test_chile_y_federal() -> None:
    games, _ = wl.parse_season(CHILE, "chi-liga-dos", 2026)
    assert [(g.home_points, g.away_points) for g in games] == [(63, 79)]
    table = wl.parse_standings(FEDERAL)
    assert [(r["team_name"], r["pg"], r["pc"]) for r in table] == [
        ("PÉRFORA (PLAZA HUINCUL)", 12, 1013),
        ("PLOTTIER", 8, 1058),
    ]
    assert table[0]["grupo"] == "Conferencia Sur · Grupo único"


def test_partido_sin_fecha_no_se_inventa() -> None:
    assert wl.parse_games(PARAGUAY.replace("1 de julio, 19:30", ""), 2024) == []


def test_fetch_season_guarda_revision_y_tolera_articulo_faltante() -> None:
    class Client:
        def get(self, url: str, **_: object) -> SimpleNamespace:
            if "2026-II" in url:
                return SimpleNamespace(status=404, text=lambda: "")
            body = COLOMBIA if "action=raw" in url else 'x"wgRevisionId":123,'
            return SimpleNamespace(status=200, text=lambda: body)

    games, table = wl.fetch_season(cast(PoliteClient, Client()), "col-liga-profesional", 2026)
    assert len(games) == 2
    assert table[0]["grupo"] == "I · Primera fase"
    assert wl.ATTRIBUTION["col-liga-profesional", 2026] == [
        "https://es.wikipedia.org/wiki/Liga_Colombiana_de_Baloncesto_2026-I?oldid=123"
    ]


def test_equipo_con_colspan_abarca_la_posicion() -> None:
    wikitext = """{| class="wikitable"
! colspan="2" |Equipo
!PJ
!PG
!PP
|-
|1.º
|Boca Juniors
|38
|29
|9
|}"""
    [row] = wl.parse_standings(wikitext)
    assert (row["team_name"], row["posicion"], row["pg"], row["pp"]) == ("Boca Juniors", 1, 29, 9)


def test_fila_con_columnas_corridas_no_entra() -> None:
    """«Posiciones finales» de la Liga Nacional (2013, 2018, 2020, 2021): el «equipo» eran puntos."""
    mala = "|-\n| {} || 34 || 18 || 4396\n"
    filas = "".join(mala.format(equipo) for equipo in ("86", "100.0", "14-4"))
    tabla = "{|\n! Equipo !! PJ !! PG !! PP\n" + filas + "|-\n| Boca || 38 || 23 || 15\n|}"
    assert [r["team_name"] for r in wl.parse_standings(tabla)] == ["Boca"]
