# Chat Mesh Distribuido (`mesh_node.py`)

Guía paso a paso para conectar el chat P2P entre las computadoras del equipo a
través de internet usando túneles TCP gratuitos con **Pinggy** (puerto 443, sin
instalaciones adicionales ni registro).

> **Archivo de peers correcto:** el programa **no** usa ningún `peers.json`.
> Este proyecto usa **`peers_pinggy.json`** para esta guía (ya viene en el repo;
> también hay `peers_bore.json` para el modo `--bore` y `peers_<nombre>.json`
> para uso local). En `--peers-file` pones la ruta a tu archivo; si lo omites,
> el nodo no arranca (`--peers-file` es obligatorio).

---

## Requisitos previos

* **Python 3.8 o superior.**
  * Linux/macOS: `python3 --version`
  * Windows 10/11: `python --version` (o `python3 --version`; si no funciona,
    instala desde [python.org](https://www.python.org/downloads/) marcando
    *“Add Python to PATH”*, **no** uses la versión de la Microsoft Store).
* **Cliente SSH** (viene instalado por defecto en Linux, macOS y **Windows
  10/11**; en Windows comprueba con `ssh -V` en PowerShell).
* **Git** para clonar el repositorio.
* El proyecto **no tiene dependencias externas**: solo librería estándar de
  Python; no hace falta `pip install` de nada.

---

## Paso 1: Clonar el repositorio

```bash
git clone https://github.com/ANGELO-MENDOZA-GARCIA/distributed-systems.git
cd distributed-systems
```

En **Windows (PowerShell)** usa exactamente los mismos comandos (`git`, `cd`).

### (Opcional) Entorno virtual

* **Linux / macOS:**
  ```bash
  ./setup_env.sh                 # crea .venv e instala (no hay deps externas)
  source .venv/bin/activate
  ```
* **Windows (PowerShell):**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  ```
  Si PowerShell bloquea el script: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
  y repite la activación. Para salir del entorno: `deactivate`.
  (`setup_env.sh` es un script bash; en Windows usa los comandos de arriba.)

---

## Paso 2: Preparar `peers_pinggy.json`

El repositorio ya incluye **`peers_pinggy.json`**. Abre ese archivo (raíz del
proyecto) y **déjalo vacío** por ahora (se llenará sin reiniciar el programa):

* **Contenido inicial:** `{}`
* **Linux / macOS:**
  ```bash
  echo '{}' > peers_pinggy.json
  ```
* **Windows (PowerShell):**
  ```powershell
  Set-Content -Encoding utf8 peers_pinggy.json '{}'
  ```

> Si el archivo ya tiene entradas de ejemplo o de una sesión anterior (por
> ejemplo una dirección `*.pinggy*` vieja), bórralas: una dirección caducada
> solo genera reintentos. Tampoco necesitas incluir tu propia línea: el nodo
> **ignora tu propio nombre** al leer el archivo (pero puedes dejarla).

---

## Paso 3: Iniciar tu nodo local (Terminal 1)

Arranca tu nodo reemplazando `<tu_nombre>` por tu nombre en minúsculas (por
ejemplo `angelo`, `diego` o `jorge`):

* **Linux / macOS:**
  ```bash
  python3 mesh_node.py --name <tu_nombre> --listen-port 9000 --peers-file peers_pinggy.json
  ```
* **Windows (PowerShell o CMD):**
  ```powershell
  python mesh_node.py --name <tu_nombre> --listen-port 9000 --peers-file peers_pinggy.json
  ```

> En Windows también sirve `python3` si está en el PATH; usa `python` si no.
> **Ruta del archivo:** si tu terminal no está en la carpeta del proyecto, pon
> la ruta completa, p. ej. `--peers-file C:\ruta\distributed-systems\peers_pinggy.json`
> (en PowerShell las barras `\` son correctas; si pones comillas `"..."`,
> escápalas o usa `/`).

Deberías ver:

```text
[*] Nodo '<tu_nombre>' escuchando en 0.0.0.0:9000
[*] Peers iniciales: (ninguno)
[*] Escribe un mensaje y Enter. '/quit' para salir.
```

> **Deja esta terminal abierta.** Aquí escribes y lees los mensajes.
> (Cada persona puede usar otro `--listen-port`, p. ej. 9001/9002/9003; entonces
> túnel y peers deben apuntar a ESE puerto.)

---

## Paso 4: Abrir tu túnel público con Pinggy (Terminal 2)

Abre una **segunda terminal** y expone tu puerto local `9000` (el mismo que
pasaste en `--listen-port`) a internet:

```bash
ssh -p 443 -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -R0:127.0.0.1:9000 tcp@free.pinggy.io
```

* **Windows (PowerShell o CMD):** el mismo comando; `ssh` viene incluido en
  Windows 10/11. Comprueba antes con `ssh -V`.
* Si pregunta `Are you sure you want to continue connecting (yes/no...)`,
  responde `yes` (aquí `StrictHostKeyChecking=no` ya lo evita).
* Si pide `password:`, presiona **Enter** sin escribir nada (déjala en blanco).
* En unos segundos Pinggy imprime una dirección pública parecida a:

  ```text
  tcp://rnqxz-189-203-14-5.a.free.pinggy.online:37315
  ```

  (También puede mostrar `http(s)://...`; para este chat **solo sirve la
  dirección `tcp://...`**.)

> **Deja esta terminal abierta** mientras dure el chat. Si la cierras, los
> demás pierden la conexión contigo.

---

## Paso 5: Qué compartir con el equipo

Copia la dirección `tcp://...` que imprimió Pinggy **quitando el prefijo
`tcp://`** y envíala al grupo con el formato `"tu_nombre": "host:puerto"`.
Copia el `host` y el `puerto` **exactos** (el puerto cambia en cada sesión).

**Ejemplo de lo que mandas al grupo:**

```json
"angelo": "rnqxz-189-203-14-5.a.free.pinggy.online:37315"
```

---

## Paso 6: Dónde pegar las direcciones de los demás

Cuando tus compañeros compartan sus direcciones, edita **tu**
`peers_pinggy.json` (carpeta del proyecto) y pon **una entrada por persona
dentro de `{}`**. Ejemplo de `peers_pinggy.json` completo:

```json
{
  "angelo": "rnqxz-189-203-14-5.a.free.pinggy.online:37315",
  "diego": "mklpq-201-145-88-12.a.free.pinggy.online:41280",
  "jorge": "xztuv-187-190-22-91.a.free.pinggy.online:50912"
}
```

Reglas para que **no falle**:

* **No es `peers.json`:** el archivo es `peers_pinggy.json`.
* **Clave** = el `--name` con que arrancó esa persona (minúsculas, sin espacios).
* **Valor** = `host:puerto` **sin** `tcp://`, con **comillas dobles `"`**.
* **Sin `REEMPLAZAR_...`**, sin texto extra, sin comentarios (JSON no admite `//`).
* **Comas:** `,` después de cada línea **excepto la última**. Sin coma final.
* **Tu propia línea** se puede incluir; se ignora. **No incluyas a nadie que no
  exista** (una dirección vieja solo genera reintentos `Reintento 5s`).
* **Guarda el archivo.** No reinicies el nodo: se relee cada **10 segundos**.
  **Codificación UTF-8**, sin BOM. En Windows, guarda desde un editor normal
  (Notepad++, VS Code); `Set-Content -Encoding utf8` funciona.
* **Ruta:** el `--peers-file peers_pinggy.json` debe apuntar a ESTE archivo;
  ejecuta desde la carpeta del proyecto o usa ruta absoluta.

---

## Paso 7: Chatear y salir

1. Vuelve a la **Terminal 1**. En máximo ~10 s verás, p. ej.:
   ```text
   [~] Nuevo peer en config: diego = ...
   [+] Conectado a diego(...)
   *** diego se unió ***
   ```
2. Escribe cualquier mensaje + **Enter**; aparece como `tu_nombre: mensaje` en
   las terminales de todo el equipo (también la tuya).
3. **Salir limpio:** escribe `/quit` + Enter en la Terminal 1 (`[*] Saliendo.`),
   luego cierra la **Terminal 2** (Pinggy): `Ctrl + C`. En Windows `Ctrl + C`
   funciona igual en PowerShell/CMD. `Ctrl + C` en Terminal 1 también detiene
   el nodo (`[*] Detenido.`).

---

## (Alternativa) Modo bore sin Pinggy

Si prefieres no usar SSH/Pinggy, `mesh_node.py` puede abrir el túnel **bore**
él mismo: instala `bore`, usa `--peers-file peers_bore.json --bore`
(`--bore-server`, default `bore.pub`), comparte la línea que imprime
`[*] Comparte: "nombre": "host:puerto"`. Si sale
`[!] 'bore' no está en PATH...`, instala bore o añade su carpeta al PATH.
**En esta guía se usa Pinggy, no bore.**

---

## Solución de problemas rápidos

* **Error `JSON inválido en peers_pinggy.json`:** comillas dobles, sin coma
  final, sin comentarios, sin BOM; valida en un validador JSON. El nodo sigue
  con la última config válida; corrige y guarda (relee en 10 s).
* **`[!] No existe peers_pinggy.json, créalo con {}`:** crea el archivo
  (**`{}`**) en la carpeta desde donde ejecutas, o pasa ruta absoluta en
  `--peers-file`. No se llama `peers.json`.
* **`addr inválida` / `puerto inválido`:** valor `host:puerto` sin `tcp://`;
  puerto numérico.
* **No se conecta (`Reintento 5s` / `no disponible`):**
  * quitaste `tcp://`;
  * tu compañero tiene abiertas **Terminal 1 y Terminal 2**;
  * dirección/ puerto **actuales** (Pinggy reasigna al reiniciar; recomparte);
  * `host`/`puerto` bien copiados, sin espacios;
  * **Windows:** firewall no bloquea `ssh`/Python saliente; `ssh -V` funciona;
  * tu nombre en la clave coincide con su `--name`.
* **Límite de ~60 min de Pinggy (gratis):** el túnel se cierra; repite el
  **Paso 4**, comparte tu **nueva** dirección y actualicen `peers_pinggy.json`
  (no hace falta reiniciar `mesh_node.py`; reconecta solo en 5 s).
* **Windows `python` no encontrado:** usa `python3`, reinstala Python con
  *Add to PATH*, o usa `.\.venv\Scripts\python.exe`.
* **Salir:** `/quit`, `Ctrl + C`; no dejes la Terminal 2 (Pinggy) colgada.
