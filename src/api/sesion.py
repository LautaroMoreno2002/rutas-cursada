"""Contraseñas y sesiones.

* La contraseña nunca se guarda: se guarda su hash (scrypt con sal propia).
* Al ingresar se entrega un token "<id de usuario>.<secreto>". En la base queda solo
  el hash del secreto y la fecha en que vence.
* Con muchas contraseñas equivocadas seguidas, esa cuenta tiene que esperar unos minutos.
* Quien administra puede dar una contraseña temporal: con esa se ingresa, pero solo para elegir otra.
"""
from __future__ import annotations

import hashlib
import secrets
import threading
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from api import usuarios
from db import db, tablas as t

DIAS_SESION = 30
MINUTOS_CODIGO = 15
CODIGOS_POR_DIA = 5          # por cuenta
MAX_INTENTOS, MINUTOS_ESPERA = 10, 15
LETRAS_CODIGO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"        # sin las que se confunden: 0 y O, 1, I y L
bearer = HTTPBearer(auto_error=False, description="Token que devuelven /auth/registro y /auth/login")


_a_la_vez = threading.Semaphore(4)       # cada cálculo ocupa 16 MB: que muchos juntos no llenen un servidor chico


def _scrypt(clave: str, sal: bytes) -> str:
    with _a_la_vez:
        return hashlib.scrypt(clave.encode(), salt=sal, n=2**14, r=8, p=1).hex()


def cifrar(clave: str) -> str:
    sal = secrets.token_bytes(16)
    return f"{sal.hex()}${_scrypt(clave, sal)}"


def coincide(clave: str, guardada: str) -> bool:
    sal, esperado = guardada.split("$")
    return secrets.compare_digest(_scrypt(clave, bytes.fromhex(sal)), esperado)


def frenar(email: str) -> None:
    """429 si esa cuenta ya tuvo demasiados intentos fallidos."""
    desde = (datetime.now(timezone.utc) - timedelta(minutes=MINUTOS_ESPERA)).isoformat()
    with db.leer() as con:
        n = con.execute(select(t.intento.c.cantidad).where(t.intento.c.email == email.lower(), t.intento.c.desde > desde)).scalar()
    if (n or 0) >= MAX_INTENTOS:
        raise HTTPException(429, f"Demasiados intentos. Probá de nuevo en {MINUTOS_ESPERA} minutos")


def anotar_intento(email: str, bien: bool) -> None:
    email, ahora = email.lower(), datetime.now(timezone.utc)
    i = t.intento
    try:
        with db.escribir() as con:
            con.execute(delete(i).where(i.c.desde <= (ahora - timedelta(minutes=MINUTOS_ESPERA)).isoformat()))
            if bien:
                con.execute(delete(i).where(i.c.email == email))
            elif not con.execute(update(i).where(i.c.email == email).values(cantidad=i.c.cantidad + 1)).rowcount:
                con.execute(insert(i).values(email=email, cantidad=1, desde=ahora.isoformat()))
    except IntegrityError:      # dos primeros intentos a la vez: con uno alcanza
        pass


def _hash(secreto: str) -> str:
    return hashlib.sha256(secreto.encode()).hexdigest()


def abrir(uid: str) -> str:
    """Crea una sesión y devuelve su token. De paso borra las vencidas."""
    secreto, ahora = secrets.token_urlsafe(32), datetime.now(timezone.utc)

    def aplicar(u):
        vigentes = {k: v for k, v in u.get("sesiones", {}).items() if v > ahora.isoformat()}
        u["sesiones"] = {**vigentes, _hash(secreto): (ahora + timedelta(days=DIAS_SESION)).isoformat()}
        u["ultimo_ingreso"] = ahora.isoformat(timespec="seconds")

    usuarios.modificar(uid, aplicar)
    return f"{uid}.{secreto}"


def clave_al_azar() -> str:
    """Fácil de dictar o copiar: k7mp-4xhd-9wqt."""
    return "-".join("".join(secrets.choice(LETRAS_CODIGO) for _ in range(4)) for _ in range(3)).lower()


def nuevo_codigo(uid: str) -> str | None:
    """Código para recuperar la contraseña. Se guarda cifrado, sirve una vez y vence en minutos.
    None si el anterior tiene menos de un minuto o ya pidió varios en el día, para no llenar de emails la casilla."""
    codigo, ahora = "".join(secrets.choice(LETRAS_CODIGO) for _ in range(8)), datetime.now(timezone.utc)
    cifrado, creado = cifrar(codigo), []

    def aplicar(u):
        dia, minuto = ((ahora - timedelta(**t)).isoformat() for t in ({"days": 1}, {"minutes": 1}))
        pedidos = [p for p in (u.get("recuperar") or {}).get("pedidos", []) if p > dia]
        if len(pedidos) < CODIGOS_POR_DIA and max(pedidos, default="") < minuto:
            u["recuperar"] = {"codigo": cifrado, "pedidos": [*pedidos, ahora.isoformat()],
                              "vence": (ahora + timedelta(minutes=MINUTOS_CODIGO)).isoformat()}
            creado.append(codigo)

    usuarios.modificar(uid, aplicar)
    return creado[0] if creado else None


def codigo_valido(u: dict, codigo: str) -> bool:
    r = u.get("recuperar")
    limpio = "".join(c for c in codigo.upper() if c.isalnum())
    return bool(r) and r["vence"] > datetime.now(timezone.utc).isoformat() and coincide(limpio, r["codigo"])


def _separar(cred: HTTPAuthorizationCredentials | None) -> tuple[str, str]:
    uid, _, secreto = (cred.credentials if cred else "").partition(".")
    return uid, _hash(secreto)


def usuario_de_sesion(cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    """Dependencia de FastAPI: el usuario de la sesión, o 401. Con una contraseña temporal solo se llega hasta acá."""
    uid, huella = _separar(cred)
    u = usuarios.obtener(uid)
    if not u or u["desactivado"] or u.get("sesiones", {}).get(huella, "") <= datetime.now(timezone.utc).isoformat():
        raise HTTPException(401, "Ingresá con tu cuenta para continuar")
    return u


def usuario_actual(u: dict = Depends(usuario_de_sesion)) -> dict:
    """La que usa casi todo: además, ya eligió su contraseña."""
    if u["clave_temporal"]:
        raise HTTPException(403, "Primero elegí tu contraseña nueva")
    return u


def cerrar(cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> None:
    uid, huella = _separar(cred)
    if usuarios.obtener(uid):
        usuarios.modificar(uid, lambda u: u.get("sesiones", {}).pop(huella, None))
