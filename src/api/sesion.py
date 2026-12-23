"""Contraseñas y sesiones, solo con la biblioteca estándar.

* La contraseña nunca se guarda: se guarda su hash (scrypt con sal propia).
* Al ingresar se entrega un token "<id de usuario>.<secreto>". En el archivo del
  usuario queda solo el hash del secreto y la fecha en que vence.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api import usuarios

DIAS_SESION = 30
_bearer = HTTPBearer(auto_error=False, description="Token que devuelven /auth/registro y /auth/login")


def _scrypt(clave: str, sal: bytes) -> str:
    return hashlib.scrypt(clave.encode(), salt=sal, n=2**14, r=8, p=1).hex()


def cifrar(clave: str) -> str:
    sal = secrets.token_bytes(16)
    return f"{sal.hex()}${_scrypt(clave, sal)}"


def coincide(clave: str, guardada: str) -> bool:
    sal, esperado = guardada.split("$")
    return secrets.compare_digest(_scrypt(clave, bytes.fromhex(sal)), esperado)


def _hash(secreto: str) -> str:
    return hashlib.sha256(secreto.encode()).hexdigest()


def abrir(uid: str) -> str:
    """Crea una sesión y devuelve su token. De paso borra las vencidas."""
    secreto, ahora = secrets.token_urlsafe(32), datetime.now(timezone.utc)

    def aplicar(u):
        vigentes = {k: v for k, v in u.get("sesiones", {}).items() if v > ahora.isoformat()}
        u["sesiones"] = {**vigentes, _hash(secreto): (ahora + timedelta(days=DIAS_SESION)).isoformat()}

    usuarios.modificar(uid, aplicar)
    return f"{uid}.{secreto}"


def _separar(cred: HTTPAuthorizationCredentials | None) -> tuple[str, str]:
    uid, _, secreto = (cred.credentials if cred else "").partition(".")
    return uid, _hash(secreto)


def usuario_actual(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
    """Dependencia de FastAPI: el usuario de la sesión, o 401."""
    uid, huella = _separar(cred)
    u = usuarios.obtener(uid)
    if not u or u.get("sesiones", {}).get(huella, "") <= datetime.now(timezone.utc).isoformat():
        raise HTTPException(401, "Ingresá con tu cuenta para continuar")
    return u


def cerrar(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
    uid, huella = _separar(cred)
    if usuarios.obtener(uid):
        usuarios.modificar(uid, lambda u: u.get("sesiones", {}).pop(huella, None))
