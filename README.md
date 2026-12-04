# Chat Mesh Distribuido (`mesh_node.py`)

Guía paso a paso para conectar el chat P2P entre las computadoras del equipo a través de internet usando túneles TCP gratuitos con **Pinggy** (puerto 443, sin instalaciones adicionales ni registro).

---

## Requisitos previos

* **Python 3.8 o superior** (`python3` en Linux/macOS o `python` en Windows).
* **Cliente SSH** (viene instalado por defecto en Linux, macOS y Windows 10/11).
* **Git** para clonar el repositorio.

---

## Paso 1: Clonar el repositorio y preparar el entorno

Abre una terminal y ejecuta:

```bash
git clone https://github.com/ANGELO-MENDOZA-GARCIA/distributed-systems.git
cd distributed-systems
```

Crea un archivo `peers.json` vacío en la raíz del proyecto (se llenará más adelante sin necesidad de reiniciar el programa):

* **Linux / macOS:**
  ```bash
  echo '{}' > peers.json
  ```
* **Windows (PowerShell):**
  ```powershell
  '{}' | Out-File -Encoding utf8 peers.json
  ```

---

## Paso 2: Iniciar tu nodo local (Terminal 1)

En esa misma terminal, arranca tu nodo reemplazando `<tu_nombre>` por tu nombre en minúsculas (por ejemplo: `angelo`, `diego` o `jorge`):

* **Linux / macOS:**
  ```bash
  python3 mesh_node.py --name <tu_nombre> --listen-port 9000 --peers-file peers.json
  ```
* **Windows:**
  ```powershell
  python mesh_node.py --name <tu_nombre> --listen-port 9000 --peers-file peers.json
  ```

Deberías ver un mensaje indicando que tu nodo está escuchando:
```text
[*] Nodo '<tu_nombre>' escuchando en 0.0.0.0:9000
[*] Peers iniciales: (ninguno)
[*] Escribe un mensaje y Enter. '/quit' para salir.
```

> **Deja esta terminal abierta.** Aquí es donde escribirás y leerás los mensajes del chat.

---

## Paso 3: Abrir tu túnel público con Pinggy (Terminal 2)

Abre una **segunda terminal** y ejecuta el siguiente comando para exponer tu puerto local `9000` a internet:

```bash
ssh -p 443 -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -R0:127.0.0.1:9000 tcp@free.pinggy.io
```

* Si te pide una contraseña (`password:`), simplemente presiona **Enter** (déjala en blanco).
* En unos segundos, Pinggy imprimirá una dirección pública similar a esta:
  ```text
  tcp://rnqxz-189-203-14-5.a.free.pinggy.online:37315
  ```

> **Deja esta terminal abierta** mientras dure la sesión de chat. Si la cierras, los demás perderán conexión contigo.

---

## Paso 4: Qué compartir con el equipo

Copia la dirección que te dio Pinggy **quitando el prefijo `tcp://`** y envíala al grupo (WhatsApp, Discord, etc.) con el formato `"tu_nombre": "host:puerto"`.

**Ejemplo de lo que debes mandar al grupo:**
```json
"angelo": "rnqxz-189-203-14-5.a.free.pinggy.online:37315"
```

---

## Paso 5: Dónde pegar las direcciones de los demás

Cuando tus compañeros compartan sus direcciones en el grupo, abre tu archivo **`peers.json`** (en la carpeta del proyecto) y pega las entradas de todos dentro de las llaves `{}`.

**Ejemplo de cómo debe quedar `peers.json`:**
```json
{
  "angelo": "rnqxz-189-203-14-5.a.free.pinggy.online:37315",
  "diego": "mklpq-201-145-88-12.a.free.pinggy.online:41280",
  "jorge": "xztuv-187-190-22-91.a.free.pinggy.online:50912"
}
```

> **Notas importantes:**
> * **No te preocupes si incluyes tu propia línea:** `mesh_node.py` ignora automáticamente tu propio nombre al leer el archivo.
> * **Cuida las comas:** Todas las líneas llevan coma `,` al final **excepto la última**.
> * **No reinicies el nodo:** Solo guarda el archivo `peers.json`. El programa revisa cambios cada **10 segundos** y se conectará automáticamente.

---

## Paso 6: Chatear y salir

1. Vuelve a la **Terminal 1**. En máximo 10 segundos verás mensajes como:
   ```text
   [~] Nuevo peer en config: diego = ...
   [+] Conectado a diego(...)
   ```
2. Escribe cualquier mensaje y presiona **Enter**; aparecerá en las terminales de todo el equipo.
3. Para salir de forma limpia, escribe `/quit` y presiona **Enter** en la Terminal 1, y luego presiona `Ctrl + C` en la Terminal 2 (Pinggy).

---

## Notas y solución de problemas rápidos

* **Límite de 60 minutos de Pinggy:** El plan gratuito de Pinggy cierra el túnel automáticamente después de 1 hora. Si se desconecta, vuelve a ejecutar el comando del **Paso 3**, comparte tu nueva dirección y actualicen `peers.json` (no hace falta reiniciar `mesh_node.py`).
* **Error `JSON inválido en peers.json`:** Revisa que no haya una coma sobrante en la última línea y que todas las claves y valores tengan comillas dobles `"`.
* **El nodo no se conecta (`Reintento 5s`):** Verifica que quitaste `tcp://` de la dirección en `peers.json` y que la otra persona tiene abiertas tanto la Terminal 1 como la Terminal 2.