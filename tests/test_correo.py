"""Envío de emails: qué se manda, qué se reintenta y qué queda guardado al configurarlo."""
import smtplib

import pytest
from dotenv import dotenv_values

from api import correo

GMAIL = {"SMTP_HOST": "smtp.gmail.com", "SMTP_USUARIO": "ana@gmail.com", "SMTP_CLAVE": "abcdefghijklmnop"}
TEXTO = "Hola:\n\nTu código es <uno>\n\n    ABCD-2345\n\nVence en 15 minutos."


@pytest.fixture
def servidor(monkeypatch):
    """Un servidor SMTP de mentira. `fallas`: los errores que va a dar, en orden, antes de aceptar."""
    class Falso:
        fallas, enviados, conexiones, clave = [], [], [], None

        def __init__(self, host, puerto, **_):
            Falso.conexiones.append((type(self).__name__, host, puerto))
            self.cifrado = isinstance(self, FalsoSSL)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def starttls(self, context):
            assert context.check_hostname
            self.cifrado = True

        def login(self, usuario, clave):
            assert self.cifrado, "la clave nunca viaja sin cifrar"
            Falso.clave = clave
            if Falso.fallas:
                raise Falso.fallas.pop(0)

        def send_message(self, m):
            Falso.enviados.append(m)

    class FalsoSSL(Falso):
        pass

    for v in correo.VARIABLES:
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(smtplib, "SMTP", Falso)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FalsoSSL)
    monkeypatch.setattr(correo, "ESPERA", 0)
    return Falso


def usar(monkeypatch, datos):
    for k, v in datos.items():
        monkeypatch.setenv(k, v)


def test_el_mensaje(servidor, monkeypatch, capsys):
    usar(monkeypatch, GMAIL)
    correo.enviar("beto@example.com", "Código", TEXTO)
    m, = servidor.enviados
    assert (m["From"], m["To"], m["Subject"]) == ("Rutas de Cursada <ana@gmail.com>", "beto@example.com", "Código")
    assert m["Date"] and m["Message-ID"].endswith("@gmail.com>")
    texto, html = (p.get_content() for p in m.iter_parts())
    assert texto.strip() == TEXTO and "&lt;uno&gt;" in html and ">ABCD-2345</p>" in html
    assert servidor.conexiones == [("Falso", "smtp.gmail.com", 587)]
    assert "beto" not in capsys.readouterr().out                    # el registro no dice a quién


def test_ssl_y_remitente(servidor, monkeypatch):
    usar(monkeypatch, {**GMAIL, "SMTP_PUERTO": "465", "SMTP_REMITENTE": "Cursada UNGS <no-responder@example.com>"})
    correo.enviar("beto@example.com", "Código", TEXTO)
    assert servidor.conexiones[0][0] == "FalsoSSL" and servidor.enviados[0]["From"] == "Cursada UNGS <no-responder@example.com>"


def test_reintenta_solo_lo_pasajero(servidor, monkeypatch, capsys):
    usar(monkeypatch, GMAIL)
    servidor.fallas = [smtplib.SMTPServerDisconnected("se cortó")]
    correo.enviar("beto@example.com", "Código", TEXTO)
    assert len(servidor.conexiones) == 2 and len(servidor.enviados) == 1
    servidor.fallas = [smtplib.SMTPAuthenticationError(535, b"Bad credentials")]
    correo.enviar("beto@example.com", "Código", TEXTO)              # no lanza el error: lo cuenta
    salida = capsys.readouterr().out
    assert len(servidor.conexiones) == 3 and "no aceptó el usuario o la clave" in salida and GMAIL["SMTP_CLAVE"] not in salida


def test_sin_configurar_lo_muestra(servidor, capsys):
    correo.enviar("beto@example.com", "Código", TEXTO)
    assert "ABCD-2345" in capsys.readouterr().out and not servidor.conexiones


@pytest.fixture
def responder(monkeypatch):
    def cargar(*respuestas):
        r = iter(respuestas)
        monkeypatch.setattr("builtins.input", lambda _: next(r))
        monkeypatch.setattr(correo, "getpass", lambda _: next(r))
    return cargar


def test_configurar_guarda_solo_si_anduvo(servidor, responder, tmp_path):
    env = tmp_path / ".env"
    env.write_text("# base\nDATABASE_URL=mysql://a:b@localhost/c\nSMTP_HOST=\nSMTP_CLAVE=\n", encoding="utf-8")
    antes = env.read_text(encoding="utf-8")
    gmail = ("2", "ana@gmail.com", "abcd efgh ijkl mnop", "beto@example.com")

    servidor.fallas = [smtplib.SMTPAuthenticationError(535, b"Bad credentials")]
    responder(*gmail)
    with pytest.raises(SystemExit, match="no aceptó el usuario o la clave"):
        correo.configurar(env)
    assert env.read_text(encoding="utf-8") == antes

    servidor.fallas = [TimeoutError("puerto bloqueado")]            # el 587 no anda: sigue con el 465
    responder(*gmail)
    correo.configurar(env)
    v = dotenv_values(env)
    assert v["DATABASE_URL"] == "mysql://a:b@localhost/c" and env.read_text(encoding="utf-8").startswith("# base\n")
    assert (v["SMTP_HOST"], v["SMTP_PUERTO"], v["SMTP_USUARIO"], v["SMTP_CLAVE"]) == (
        "smtp.gmail.com", "465", "ana@gmail.com", "abcdefghijklmnop")


def test_configurar_resend_y_otro(servidor, responder, tmp_path):
    env = tmp_path / ".env"                                         # todavía no existe
    responder("1", "mal", "re_123", "sin-arroba", "no-responder@example.com", "beto@example.com")
    correo.configurar(env)
    v = dotenv_values(env)
    assert (v["SMTP_HOST"], v["SMTP_USUARIO"], v["SMTP_CLAVE"], v["SMTP_REMITENTE"]) == (
        "smtp.resend.com", "resend", "re_123", "no-responder@example.com")
    rara = "c'l#a v\"e=$1"
    responder("3", "smtp.example.com", "2525", "usuario", rara, "a@example.com", "beto@example.com")
    correo.configurar(env)
    v = dotenv_values(env)
    assert servidor.clave == v["SMTP_CLAVE"] == rara and v["SMTP_PUERTO"] == "2525"
