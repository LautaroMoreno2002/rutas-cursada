"""Envío de emails con la biblioteca estándar. Los datos del servidor (SMTP_*) van en el .env.

Sin SMTP_HOST el mensaje no se envía: se muestra en la terminal de la API, para probar en la propia PC."""
from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage


def configurado() -> bool:
    return bool(os.getenv("SMTP_HOST"))


def enviar(destino: str, asunto: str, texto: str) -> None:
    if not configurado():
        print(f"\n--- Email para {destino} (falta configurar SMTP_HOST)\n{texto}\n---\n", flush=True)
        return
    usuario, puerto = os.getenv("SMTP_USUARIO", ""), int(os.getenv("SMTP_PUERTO") or 587)
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = asunto, os.getenv("SMTP_REMITENTE") or usuario, destino
    m.set_content(texto)
    tls = ssl.create_default_context()
    try:
        if puerto == 465:
            servidor = smtplib.SMTP_SSL(os.environ["SMTP_HOST"], puerto, timeout=20, context=tls)
        else:
            servidor = smtplib.SMTP(os.environ["SMTP_HOST"], puerto, timeout=20)
        with servidor:
            if puerto != 465:
                servidor.starttls(context=tls)
            if usuario:
                servidor.login(usuario, os.getenv("SMTP_CLAVE", ""))
            servidor.send_message(m)
    except (OSError, smtplib.SMTPException) as e:
        print(f"No se pudo enviar el email: {type(e).__name__}: {e}. Revisá los SMTP_* del .env", flush=True)
