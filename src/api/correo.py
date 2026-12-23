"""
Envío de emails por SMTP, con la biblioteca estándar. Sirve cualquier proveedor (Resend, Gmail, Brevo...).

Los datos (SMTP_*) van en el .env. Sin SMTP_HOST el mensaje no se envía: se muestra en la terminal de la API,
para probar en la propia PC. Desde la raíz del repo:

    python src/api/correo.py                     pregunta los datos, manda una prueba y, si salió bien, los guarda en .env
    python src/api/correo.py prueba yo@mail.com  manda una prueba con lo que ya está en el .env
"""
from __future__ import annotations

import os
import smtplib
import ssl
import sys
import time
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid, parseaddr
from getpass import getpass
from html import escape
from pathlib import Path

if __name__ == "__main__":      # python src/api/correo.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NOMBRE = "Rutas de Cursada"
VARIABLES = ("SMTP_HOST", "SMTP_PUERTO", "SMTP_USUARIO", "SMTP_CLAVE", "SMTP_REMITENTE")
PUERTOS_SSL = (465, 2465)       # los demás empiezan sin cifrar y pasan a TLS antes de mandar nada
ESPERA = 5                      # segundos antes de reintentar, si la falla puede ser pasajera

PLANTILLA = """<!doctype html><html lang="es"><body style="margin:0;padding:24px 12px;background:#f5f7f8">
<div style="max-width:460px;margin:auto;background:#ffffff;border:1px solid #dde4e8;border-radius:12px;overflow:hidden;
font-family:'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:16px;line-height:1.5;color:#14232d">
<div style="background:#005673;color:#ffffff;padding:16px 24px;font-weight:bold">{nombre}</div>
<div style="padding:8px 24px 16px">{cuerpo}</div></div>
<p style="max-width:460px;margin:12px auto;font-family:Arial,sans-serif;font-size:12px;color:#61707b;text-align:center">
Proyecto académico, no oficial de la UNGS.</p></body></html>"""
PARRAFO = '<p style="margin:14px 0">{}</p>'
DESTACADO = ('<p style="margin:20px 0;padding:14px;background:#e3f2f7;border-radius:8px;text-align:center;'
             'font-family:Consolas,Menlo,monospace;font-size:28px;font-weight:bold;letter-spacing:3px">{}</p>')


def _datos() -> dict[str, str]:
    return {v: os.getenv(v, "").strip() for v in VARIABLES}


def configurado() -> bool:
    return bool(_datos()["SMTP_HOST"])


def _html(texto: str) -> str:
    """El mismo texto con diseño. Lo que está sangrado con 4 espacios va destacado."""
    partes = [(DESTACADO if p.startswith("    ") else PARRAFO).format(escape(p.strip())) for p in texto.split("\n\n")]
    return PLANTILLA.format(nombre=NOMBRE, cuerpo="".join(partes))


def _mandar(datos: dict[str, str], destino: str, asunto: str, texto: str) -> None:
    """Un intento. Si falla, lanza el error."""
    nombre, direccion = parseaddr(datos["SMTP_REMITENTE"] or datos["SMTP_USUARIO"])
    if "@" not in direccion:
        raise ValueError("falta SMTP_REMITENTE: la dirección que figura como remitente")
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = asunto, formataddr((nombre or NOMBRE, direccion)), destino
    m["Date"], m["Message-ID"] = formatdate(), make_msgid(domain=direccion.rpartition("@")[2])
    m["Auto-Submitted"] = "auto-generated"      # evita las respuestas automáticas
    m.set_content(texto)
    m.add_alternative(_html(texto), subtype="html")

    puerto, tls = int(datos["SMTP_PUERTO"] or 587), ssl.create_default_context()
    if puerto in PUERTOS_SSL:
        servidor = smtplib.SMTP_SSL(datos["SMTP_HOST"], puerto, timeout=20, context=tls)
    else:
        servidor = smtplib.SMTP(datos["SMTP_HOST"], puerto, timeout=20)
    with servidor:
        if puerto not in PUERTOS_SSL:
            servidor.starttls(context=tls)
        if datos["SMTP_USUARIO"]:
            servidor.login(datos["SMTP_USUARIO"], datos["SMTP_CLAVE"])
        servidor.send_message(m)


def _pasajera(e: Exception) -> bool:
    """¿Vale la pena reintentar? Un código 5xx (clave mal, remitente no permitido...) va a fallar siempre."""
    return isinstance(e, OSError) and not isinstance(e, smtplib.SMTPRecipientsRefused) and getattr(e, "smtp_code", 400) < 500


def explicar(e: Exception, datos: dict[str, str]) -> str:
    dicho = getattr(e, "smtp_error", b"")
    dicho = " ".join((dicho.decode(errors="replace") if isinstance(dicho, bytes) else str(dicho)).split())
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return f"El servidor no aceptó el usuario o la clave (SMTP_USUARIO, SMTP_CLAVE). Respondió: {dicho}"
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return f"El servidor no aceptó el destinatario: {e}"
    if isinstance(e, smtplib.SMTPResponseException):
        return f"El servidor no aceptó el mensaje. Revisá que el remitente esté permitido. Respondió: {dicho}"
    if isinstance(e, smtplib.SMTPServerDisconnected) or isinstance(e, OSError) and not isinstance(e, smtplib.SMTPException):
        return f"No se pudo conectar con {datos['SMTP_HOST']}, puerto {datos['SMTP_PUERTO'] or 587}: {e}"
    return f"{type(e).__name__}: {e}"


def enviar(destino: str, asunto: str, texto: str) -> None:
    """Nunca lanza un error: el resultado queda en la terminal de la API, sin la dirección de nadie."""
    datos = _datos()
    if not datos["SMTP_HOST"]:
        print(f"\n--- Email para {destino} (falta configurar SMTP_HOST)\n{texto}\n---\n", flush=True)
        return
    for ultimo in (False, True):
        try:
            _mandar(datos, destino, asunto, texto)
            print(f"Email enviado: {asunto}", flush=True)
            return
        except (OSError, ValueError) as e:      # los errores de smtplib también son OSError
            if ultimo or not _pasajera(e):
                print(f"No se pudo enviar el email. {explicar(e, datos)}", flush=True)
                return
        time.sleep(ESPERA)


# ------------------------------------------------------------------ #
# Configuración desde la terminal
# ------------------------------------------------------------------ #
PRUEBA = ("Prueba de envío", "Hola:\n\nSi estás leyendo esto, el envío de emails funciona. Los códigos para recuperar la "
                             "contraseña van a llegar así:\n\n    ABCD-2345\n\nEste es solo un ejemplo.")


def _probar(datos: dict[str, str], destino: str, puertos: tuple[int, ...]) -> dict[str, str]:
    """Manda la prueba. Si un puerto está bloqueado sigue con el otro, y devuelve los datos con el que anduvo."""
    for i, puerto in enumerate(puertos, 1):
        datos = {**datos, "SMTP_PUERTO": str(puerto)}
        print(f"Probando con {datos['SMTP_HOST']}, puerto {puerto}...", flush=True)
        try:
            _mandar(datos, destino, *PRUEBA)
            print(f"\nEnviado. Fijate en la casilla de {destino} (y en el correo no deseado).")
            return datos
        except (OSError, ValueError) as e:
            if i == len(puertos) or isinstance(e, (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused, ValueError)):
                sys.exit(f"\nNo se pudo enviar. {explicar(e, datos)}\nNo se cambió nada.")
    raise AssertionError("sin puertos")


def _preguntar(que: str, vale=bool, leer=None) -> str:
    while not vale(r := (leer or input)(f"{que}: ").strip()):
        print("  No parece correcto, probá de nuevo.")
    return r


def _es_email(x: str) -> bool:
    return parseaddr(x)[1] == x and "." in x.rpartition("@")[2] and "@" in x


def configurar(env: Path) -> None:
    from dotenv import dotenv_values, set_key
    print("¿Con qué servicio se mandan los emails?\n"
          "  1. Resend: desde tu propio dominio\n"
          "  2. Gmail: desde tu cuenta, con una contraseña de aplicación\n"
          "  3. Otro servidor SMTP")
    servicio = _preguntar("Número", lambda x: x in ("1", "2", "3"))
    datos, puertos = dict.fromkeys(VARIABLES, ""), (587, 465)
    if servicio == "1":
        datos.update(SMTP_HOST="smtp.resend.com", SMTP_USUARIO="resend")
        datos["SMTP_CLAVE"] = _preguntar("API key de Resend (no se ve al pegarla)", lambda x: x.startswith("re_"), getpass)
        datos["SMTP_REMITENTE"] = _preguntar("Remitente, del dominio que verificaste (ej. no-responder@midominio.com)", _es_email)
    elif servicio == "2":
        datos.update(SMTP_HOST="smtp.gmail.com", SMTP_USUARIO=_preguntar("Tu dirección de Gmail", _es_email))
        clave = _preguntar("Contraseña de aplicación, 16 letras (no se ve al pegarla)",
                           lambda x: len("".join(x.split())) == 16, getpass)
        datos["SMTP_CLAVE"] = "".join(clave.split())
    else:
        datos["SMTP_HOST"] = _preguntar("Servidor (ej. smtp-relay.brevo.com)")
        puerto = _preguntar("Puerto (Enter: probar 587 y 465)", lambda x: not x or x.isdigit())
        puertos = (int(puerto),) if puerto else puertos
        datos["SMTP_USUARIO"] = _preguntar("Usuario")
        datos["SMTP_CLAVE"] = _preguntar("Clave (no se ve al pegarla)", leer=getpass)
        datos["SMTP_REMITENTE"] = _preguntar("Remitente (dirección que figura en el email)", _es_email)

    datos = _probar(datos, _preguntar("¿A qué dirección mandamos la prueba?", _es_email), puertos)
    for variable, valor in datos.items():
        set_key(env, variable, valor)
    guardado = dotenv_values(env)
    if any((guardado.get(v) or "") != datos[v] for v in VARIABLES):
        sys.exit(f"La prueba salió bien, pero los datos no quedaron bien escritos en {env}. Revisalos a mano.")
    print(f"Los datos quedaron en {env}. La API los toma al reiniciarla.")


if __name__ == "__main__":
    from api import config       # carga el .env
    try:
        if sys.argv[1:2] == ["prueba"] and len(sys.argv) == 3 and _es_email(sys.argv[2]):
            if not configurado():
                sys.exit("Falta configurar el envío: corré python src/api/correo.py")
            _probar(_datos(), sys.argv[2], (int(_datos()["SMTP_PUERTO"] or 587),))
        elif len(sys.argv) == 1:
            configurar(config.RAIZ / ".env")
        else:
            sys.exit(__doc__)
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nCancelado: no se cambió nada.")
