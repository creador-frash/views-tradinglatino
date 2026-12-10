"""Sigue el directo nocturno del canal y guarda el pico de espectadores simultáneos.

Reglas (hora de Argentina; M = la medianoche de la noche que se sigue):
  - El script arranca a las 23:50 y espera el directo.
  - Si el directo no empezó a la 01:30 (M + 90 min), el script se cancela.
  - Si el directo se cae antes de las 00:30 (M + 30 min), el script espera
    un reinicio hasta las 01:30.
  - Si el directo termina o se cae después de las 00:30, el script no espera
    un reinicio: cierra tras 10 minutos sin directo.
  - Tope absoluto: el script termina a las 02:00 (M + 120 min), aunque el
    directo siga en curso.

Variables de entorno:
    YT_API_KEY            clave de la API de YouTube Data v3
    YT_CHANNEL_ID         ID del canal (empieza con UC)
    INTERVALO             segundos entre consultas (por defecto 120)
    LIMITE_TOTAL_MIN      minutos tras M en que el script termina siempre (por defecto 120)
    LIMITE_INICIO_MIN     minutos tras M para cancelar si no hay directo (por defecto 90)
    LIMITE_REINICIO_MIN   minutos tras M hasta donde una falla permite reinicio (por defecto 30)
    FECHA_COMO_NOCHE      1 = el directo de la noche del lunes se guarda como lunes (por defecto 1)
    PRUEBA                1 = solo comprueba clave y canal, y sale
"""
import csv
import datetime as dt
import os
import sys
import time
from zoneinfo import ZoneInfo

import requests

print = __import__("functools").partial(print, flush=True)  # log visible en vivo

KEY = os.environ["YT_API_KEY"]
CHANNEL_ID = os.environ["YT_CHANNEL_ID"]
API = "https://www.googleapis.com/youtube/v3"
PICOS = "picos.csv"
INTERVALO = int(os.environ.get("INTERVALO", "120"))
LIMITE_TOTAL_MIN = int(os.environ.get("LIMITE_TOTAL_MIN", "120"))
LIMITE_INICIO_MIN = int(os.environ.get("LIMITE_INICIO_MIN", "90"))
LIMITE_REINICIO_MIN = int(os.environ.get("LIMITE_REINICIO_MIN", "30"))
FECHA_COMO_NOCHE = os.environ.get("FECHA_COMO_NOCHE", "1") == "1"
FALTAS_PARA_CERRAR = 5  # consultas seguidas sin directo (con INTERVALO=120: 10 min)
CAMPOS = ["video_id", "fecha", "titulo", "pico", "hora_pico"]
AR = ZoneInfo("America/Argentina/Buenos_Aires")


class ErrorApi(Exception):
    pass


def ahora():
    return dt.datetime.now(AR)


def api_get(recurso, **params):
    r = requests.get(f"{API}/{recurso}", params={**params, "key": KEY}, timeout=20)
    datos = r.json()
    if "error" in datos:
        e = datos["error"]
        raise ErrorApi(f'{e.get("code")}: {e.get("message")}')
    return datos


def a_hora_ar(texto_iso):
    return dt.datetime.fromisoformat(texto_iso.replace("Z", "+00:00")).astimezone(AR)


BUSQUEDA_CADA_MIN = 10  # búsqueda de respaldo (100 unidades) como mucho cada 10 min
_ultima_busqueda = [None]
_conocidos = []  # directos hallados por búsqueda, para no buscarlos otra vez


def directo_actual():
    """Devuelve (video_id, titulo, espectadores, inicio) del directo en curso, o None."""
    uploads = "UU" + CHANNEL_ID[2:]  # lista de subidas del canal
    r = api_get("playlistItems", part="contentDetails",
                playlistId=uploads, maxResults=5)
    ids = [i["contentDetails"]["videoId"] for i in r.get("items", [])]
    ids += [i for i in _conocidos if i not in ids]
    x = _en_vivo_entre(ids)
    if x is None:
        # Respaldo: a veces el directo tarda en aparecer en la lista de subidas.
        t = ahora()
        u = _ultima_busqueda[0]
        if u is None or t - u >= dt.timedelta(minutes=BUSQUEDA_CADA_MIN):
            _ultima_busqueda[0] = t
            s = api_get("search", part="id", channelId=CHANNEL_ID,
                        eventType="live", type="video", maxResults=3)
            extra = [i["id"]["videoId"] for i in s.get("items", [])]
            x = _en_vivo_entre([i for i in extra if i not in ids])
            if x:
                _conocidos.append(x[0])
                print(f"{t:%H:%M} directo encontrado por búsqueda de respaldo")
    return x


def _en_vivo_entre(ids):
    if not ids:
        return None
    v = api_get("videos", part="liveStreamingDetails,snippet", id=",".join(ids))
    for it in v.get("items", []):
        d = it.get("liveStreamingDetails", {})
        if d.get("actualStartTime") and not d.get("actualEndTime"):
            cv = d.get("concurrentViewers")
            return (it["id"], it["snippet"]["title"],
                    int(cv) if cv else None, a_hora_ar(d["actualStartTime"]))
    return None


def cargar():
    if not os.path.exists(PICOS):
        return {}
    with open(PICOS, newline="", encoding="utf-8") as f:
        return {r["video_id"]: r for r in csv.DictReader(f)}


def guardar(datos):
    with open(PICOS, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        w.writeheader()
        w.writerows(datos.values())


def medianoche_de_referencia(t):
    """La medianoche más cercana a t: 23:50 del lunes -> 00:00 del martes."""
    return (t + dt.timedelta(hours=12)).replace(hour=0, minute=0, second=0, microsecond=0)


def prueba():
    """Comprueba la clave, el canal y si hay directo ahora. No guarda nada."""
    try:
        c = api_get("channels", part="snippet", id=CHANNEL_ID)
        if not c.get("items"):
            print("No encuentro el canal. Revisa YT_CHANNEL_ID.")
            sys.exit(1)
        print("Canal encontrado:", c["items"][0]["snippet"]["title"])
        x = directo_actual()
    except ErrorApi as e:
        print("Error de la API:", e)
        sys.exit(1)
    if x is None:
        print("Ahora no hay ningún directo en curso. La conexión funciona.")
    else:
        print(f"Directo en curso: {x[1]} con {x[2]} espectadores.")


def main():
    if os.environ.get("PRUEBA"):
        return prueba()

    datos = cargar()
    inicio = ahora()
    M = medianoche_de_referencia(inicio)
    limite_inicio = M + dt.timedelta(minutes=LIMITE_INICIO_MIN)
    limite_reinicio = M + dt.timedelta(minutes=LIMITE_REINICIO_MIN)
    fin_total = M + dt.timedelta(minutes=LIMITE_TOTAL_MIN)
    fecha_noche = (M - dt.timedelta(days=1)).date().isoformat()
    print(f"Inicio {inicio:%d/%m %H:%M}. Se cancela sin directo a las "
          f"{limite_inicio:%d/%m %H:%M}. Tope total: {fin_total:%d/%m %H:%M}.")

    # GitHub puede arrancar antes o con retraso. Si arrancó muy temprano
    # (por ejemplo, de día), no hace nada; si arrancó antes de las 23:50, espera.
    comienzo_sondeo = M - dt.timedelta(minutes=10)
    if inicio < M - dt.timedelta(hours=3):
        print("Arranque demasiado temprano para esta noche. Fin.")
        return
    if inicio < comienzo_sondeo:
        espera = (comienzo_sondeo - inicio).total_seconds()
        print(f"Espero hasta las {comienzo_sondeo:%H:%M} para empezar a consultar.")
        time.sleep(espera)

    visto, ultimo_visto, faltas = False, None, 0
    while ahora() < fin_total:
        if not visto and ahora() >= limite_inicio:
            print(f"No empezó el directo antes de las {limite_inicio:%H:%M}. Cancelado.")
            return
        try:
            x = directo_actual()
        except ErrorApi as e:
            print("error de la API:", e)
            if str(e).startswith(("400", "403")):  # clave inválida o cuota agotada
                sys.exit(1)
            time.sleep(INTERVALO)
            continue
        except requests.RequestException as e:
            print("error de red:", e)
            time.sleep(INTERVALO)
            continue

        t = ahora()
        print(f"{t:%H:%M} " + ("sin directo" if x is None
                               else f"en directo: {x[2]} espectadores"))
        if x is None:
            if visto:
                faltas += 1
                if ultimo_visto < limite_reinicio:
                    # Falla temprana: se espera un reinicio hasta el límite de inicio.
                    if t >= limite_inicio:
                        print(f"No hubo reinicio antes de las {limite_inicio:%H:%M}. Fin.")
                        return
                elif faltas >= FALTAS_PARA_CERRAR:
                    print("El directo terminó después del margen de reinicio. Fin.")
                    return
        else:
            visto, ultimo_visto, faltas = True, t, 0
            vid, titulo, viewers, inicio_directo = x
            if viewers is not None:
                actual = datos.get(vid)
                if actual is None or viewers > int(actual["pico"]):
                    datos[vid] = {
                        "video_id": vid,
                        "fecha": fecha_noche if FECHA_COMO_NOCHE
                        else inicio_directo.date().isoformat(),
                        "titulo": titulo,
                        "pico": viewers,
                        "hora_pico": t.strftime("%H:%M"),
                    }
                    guardar(datos)
                    print(f"{t:%H:%M} nuevo pico: {viewers} ({titulo})")
        time.sleep(INTERVALO)
    print(f"Se llegó al tope de las {fin_total:%H:%M}. Fin.")


if __name__ == "__main__":
    main()
