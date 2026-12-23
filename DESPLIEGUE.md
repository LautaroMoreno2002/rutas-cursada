# Publicar la web

Es un solo programa que entrega la web y la API, y guarda todo en una base de datos. El código es el mismo en todos lados:
lo único que cambia es la configuración, sobre todo `DATABASE_URL`.

| Dónde | Base de datos | `DATABASE_URL` |
|---|---|---|
| Tu PC | SQLite (un archivo, sin instalar nada) | vacía |
| VPS | MySQL o MariaDB. Si el servidor no tiene, SQLite | la completa el instalador |
| Render o Vercel | PostgreSQL, por ejemplo [Neon](https://neon.com) | la que da el proveedor |

Las tablas, las carreras y la oferta se cargan solas al arrancar.

## En tu PC

```bash
python -m pip install -r requirements.txt
```

```bash
python iniciar.py
```

Se abre en http://localhost:8000. Las cuentas quedan en `src/data/rutas.db`. Si usaste la versión anterior, que guardaba
archivos en `src/data/usuarios`, las cuentas pasan solas a la base la primera vez.

## En un VPS (Ubuntu o Debian)

Puede compartir el servidor con otros sitios: usa su propio puerto (8000, cerrado hacia afuera), su propia base con su propio
usuario y su propio servicio. En Caddy agrega un bloque al final, sin tocar los demás. Ocupa unos 100 MB de memoria.

1. Crear un subdominio que apunte a la IP del servidor. En [DuckDNS](https://www.duckdns.org): escribir el nombre,
   **add domain**, y poner la IP del servidor en **current ip**.
2. Entrar al servidor por SSH y bajar el repo:

   ```bash
   git clone https://github.com/LautaroMoreno2002/rutas-cursada.git ~/rutas-cursada
   ```

3. Instalar, con tu subdominio en lugar del ejemplo:

   ```bash
   cd ~/rutas-cursada && bash despliegue/instalar.sh TU-SUBDOMINIO.duckdns.org
   ```

El instalador crea la base y su usuario en MySQL (con una contraseña al azar que queda en `.env`), el servicio
`rutas-cursada`, que arranca solo con el servidor, y el bloque de Caddy, que consigue el certificado HTTPS. Se puede correr de
nuevo sin problema. Si el puerto está ocupado, avisa: `PUERTO=8010 bash despliegue/instalar.sh ...`.

| Para | Comando, desde `~/rutas-cursada` |
|---|---|
| Actualizar a la última versión | `bash despliegue/actualizar.sh` |
| Ver qué pasa | `journalctl -u rutas-cursada -n 50 --no-pager` |
| Configurar los emails | `bash despliegue/correo.sh` |
| Ver qué hay en la base | `.venv/bin/python src/db/db.py` |
| Hacer un respaldo | `bash despliegue/respaldo.sh` |
| Aplicar cambios del `.env` | `sudo systemctl restart rutas-cursada` |

**Respaldo automático**: `crontab -e` y agregar esta línea (todos los días a las 6:45 UTC; quedan los últimos 14 en
`~/respaldos-rutas`). Conviene bajar alguno a tu PC cada tanto.

```
45 6 * * * bash $HOME/rutas-cursada/despliegue/respaldo.sh
```

### Ver los datos en MySQL

`sudo mysql` entra sin contraseña. Con esto se abre la base de la web, y se sale con `exit`:

```bash
sudo mysql --default-character-set=utf8mb4 rutas_cursada
```

| Para ver | Consulta |
|---|---|
| Las tablas | `SHOW TABLES;` |
| Las cuentas | `SELECT nombre, email, carreras, creado_en FROM usuario ORDER BY creado_en DESC;` |
| Lo que cursó cada quien | `SELECT u.nombre, m.materia_id, m.estado, m.nota FROM usuario_materia m JOIN usuario u ON u.id = m.usuario_id ORDER BY u.nombre;` |
| Las rutas guardadas | `SELECT u.nombre, r.nombre AS ruta, r.carrera_id, r.elegida, r.guardado_en FROM ruta r JOIN usuario u ON u.id = r.usuario_id;` |

Las fechas están en UTC. Mejor no usar `SELECT *` en `usuario`: trae la foto entera. Qué guarda cada tabla está en
[`src/db/tablas.py`](src/db/tablas.py).

**Con ventanas, desde tu PC** ([MySQL Workbench](https://dev.mysql.com/downloads/workbench/)): primero, dentro de `sudo mysql`,
crear un usuario que solo pueda leer, así no se borra nada sin querer:

```sql
CREATE USER 'rutas_lectura'@'127.0.0.1' IDENTIFIED BY 'ELEGIR-UNA-CLAVE';
GRANT SELECT ON rutas_cursada.* TO 'rutas_lectura'@'127.0.0.1';
```

Después, en Workbench, una conexión nueva con **Connection Method: Standard TCP/IP over SSH**: en los datos de SSH, la IP del
servidor, el usuario `ubuntu` y tu archivo de clave; en los de MySQL, `127.0.0.1`, puerto `3306` y el usuario `rutas_lectura`.
Viaja por SSH, así que no hay que abrir el puerto 3306 en el firewall.

**Sacarla del servidor**: `sudo systemctl disable --now rutas-cursada`, borrar su bloque de `/etc/caddy/Caddyfile` y
`sudo systemctl reload caddy`.

## En Render

1. Crear una base gratis en [Neon](https://neon.com) y copiar la dirección que empieza con `postgresql://`.
2. En Render: **New > Blueprint**, elegir el repo y pegar esa dirección en `DATABASE_URL`. Lo demás sale de `render.yaml`.

No dejes `DATABASE_URL` vacía: el plan gratis borra los archivos en cada reinicio, y con ellos las cuentas. En ese plan la web se
duerme sin visitas y la primera carga tarda. Además bloquea los puertos 465 y 587, los que usa el envío de emails.

## En Vercel

1. Crear la base en Neon, igual que arriba.
2. En Vercel: **Add New > Project**, elegir el repo y, en **Environment Variables**, cargar `DATABASE_URL`. Después, **Deploy**.

La oferta no se puede importar desde el servidor (los procesos largos se cortan): ver "Actualizar la oferta cada semestre".

## Emails

"Olvidé mi contraseña" manda un código por email. Para activarlo hace falta una cuenta en un servicio de envío:

- **[Resend](https://resend.com), si tenés un dominio.** Los mensajes salen de tu dominio. El plan gratis manda 100 por día.
  1. Crear la cuenta y, en **Domains > Add Domain**, agregar el dominio.
  2. Cargar en el DNS del dominio los registros que muestra. Si el DNS está en Vercel, **Auto Configure** los carga solo.
  3. Cuando figure como verificado, en **API Keys** crear una con permiso **Sending access**. Se muestra una sola vez.
- **Gmail, sin dominio.** Quien recibe el código ve tu dirección: conviene una cuenta aparte para la web.
  1. Activar la verificación en dos pasos de esa cuenta.
  2. Crear una [contraseña de aplicación](https://myaccount.google.com/apppasswords): son 16 letras.

Después, en el servidor, desde `~/rutas-cursada`:

```bash
bash despliegue/correo.sh
```

Pregunta los datos, manda una prueba y, solo si salió bien, los guarda en `.env` y reinicia. Si falla dice el motivo y no cambia
nada. En una PC es lo mismo con `python src/api/correo.py`; en Vercel o Render, los `SMTP_*` se cargan en el panel.

Para probar de nuevo más adelante, `bash despliegue/correo.sh prueba tu@email.com`. Si alguien dice que no le llegó, el resultado
de cada envío está en `journalctl -u rutas-cursada -n 50 --no-pager`.

## Configuración

Va en `.env` (PC y VPS) o en el panel del hosting. Ninguna es obligatoria en una PC. Están explicadas en `.env.example`.

| Variable | Para qué |
|---|---|
| `DATABASE_URL` | Qué base usar |
| `SMTP_HOST`, `SMTP_PUERTO`, `SMTP_USUARIO`, `SMTP_CLAVE`, `SMTP_REMITENTE` | Mandar el código de "Olvidé mi contraseña" (ver "Emails"). Sin esto, el código queda en el registro del servidor |
| `ADMIN_TOKEN` | Clave para administrar con la API, sin una cuenta. En la web no hace falta |
| `CORS_ORIGENES` | Solo si la web se publica en otra dirección que la API |

## Administrar la web

Una sola cuenta administra. Se crea en la web como cualquier otra y después se indica una vez, desde `~/rutas-cursada`:

```bash
.venv/bin/python src/api/usuarios.py admin tu@email.com
```

En **Configuración** le aparecen **Períodos** (ver la sección siguiente) y **Usuarios**. En cada usuario, **Administrar** permite:

- **Blanquear** la contraseña: muestra una temporal para pasarle. Al ingresar, tiene que elegir otra. Sirve aunque no haya emails configurados.
- **Desactivar**: se cierran sus sesiones y no puede ingresar, pero conserva sus datos. **Activar** lo revierte.
- Corregir su nombre o email, o **borrar** la cuenta con todo lo suyo.

Si te olvidás tu propia contraseña, se recupera como cualquiera, con "Olvidé mi contraseña".

## Actualizar la oferta cada semestre

Se hace en la web, con la cuenta que administra. Una sola vez, desde `~/rutas-cursada`, hay que instalar lo que lee el PDF:

```bash
.venv/bin/pip install -r requirements-dev.txt
```

Importar usa unos 400 MB de memoria: si el servidor tiene 1 GB o menos, conviene agregarle swap.

Después, en **Configuración > Períodos**, pegar la dirección del PDF de la oferta académica e **Importar**. El que es más nuevo pasa a
ser el vigente y los anteriores quedan guardados. Ahí mismo se elige otro como vigente.

**En Vercel o Render** no se puede importar desde el servidor. Se hace en tu PC, con el `DATABASE_URL` de esa base en el `.env`:
`python iniciar.py` y los mismos pasos.

Los archivos de `src/data` son los horarios con los que arranca una base nueva. Para cambiarlos: primero el año y el semestre en
`periodo_meta.json`, y después `extractor-periodo.py` y `leer-periodo.py` (ver el README).

## Mudarse o restaurar un respaldo

`copiar` pasa todo, con cuentas y rutas, de la base configurada a otra **vacía**, sea del tipo que sea:

```bash
python src/db/db.py copiar "postgresql://usuario:clave@servidor/base"
```

Un respaldo es un archivo SQLite. Para restaurarlo se copia al revés, indicando el archivo como origen:

```bash
DATABASE_URL="sqlite:////home/ubuntu/respaldos-rutas/ARCHIVO.db" .venv/bin/python src/db/db.py copiar "mysql://usuario:clave@127.0.0.1:3306/base_vacia"
```

Nunca subas al repo el `.env`, `src/data/rutas.db` ni los respaldos: tienen contraseñas o datos de las cuentas.
