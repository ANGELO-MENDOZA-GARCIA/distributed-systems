# Guía de uso del equipo — mesh_node.py

Nodo de chat mesh con reconexión automática. Cada integrante corre su propio
nodo, abre un túnel TCP público con **bore** y comparte su dirección
`host:puerto` con los demás, que la pegan en su archivo `peers_<nombre>.json`.

## 1. Instalación del proyecto

```bash
./setup_env.sh                 # crea .venv e instala dependencias
source .venv/bin/activate
```

El proyecto solo usa la librería estándar de Python. El túnel remoto usa
**bore** (ver abajo); para uso **local** en una misma máquina no hace falta bore.

## 2. Instalar bore

**bore** (<https://github.com/ekzhang/bore>) es un túnel TCP gratuito,
sin cuenta ni tarjeta. El programa lo lanza por ti con `--bore`; lo único
que necesitas es tener el binario `bore` en tu `PATH`.

- **Cargo (Linux/macOS/Windows):**
  ```bash
  cargo install bore-cli
  ```
- **macOS (Homebrew):**
  ```bash
  brew install bore-cli
  ```
- **Binario precompilado:** descarga el archivo de tu plataforma desde
  <https://github.com/ekzhang/bore/releases>, dale permisos y muévelo a un
  directorio en tu `PATH`, por ejemplo:
  ```bash
  chmod +x bore
  mkdir -p ~/.local/bin
  mv bore ~/.local/bin/          # asegúrate de que ~/.local/bin esté en PATH
  ```
  En Windows, descarga `bore.exe` y agrégalo al `PATH`.
- **Verificar instalación:**
  ```bash
  bore --version
  ```
  Si el nodo imprime `[!] 'bore' no está en PATH. Instálalo o añade ~/.local/bin.`,
  bore no está instalado o no está en el `PATH`.

## 3. Levantar tu nodo con bore

```bash
# tu nombre (clave en los JSON de los demás)
# puerto local; cada quien puede usar uno distinto
# tu archivo de peers (peers_<nombre>.json)
# abre el túnel TCP con bore
python mesh_node.py \
    --name angelo \
    --listen-port 9000 \
    --peers-file peers_angelo.json \
    --bore
```

El servidor público por defecto es `bore.pub`. Si tu equipo tiene un servidor
propio (`bore server` en algún host), agrégalo:

```bash
    --bore-server mi.servidor.com:7835
```

## 3.b Prueba local en 3 terminales (sin bore, sin internet)

Los `peers_angelo.json`, `peers_diego.json` y `peers_jorge.json` incluidos ya
apuntan a `127.0.0.1` con los puertos locales `9001/9002/9003`. En una misma
máquina, abre 3 terminales y ejecuta (sin `--bore`):

```bash
# Terminal 1
source .venv/bin/activate
python mesh_node.py --name angelo --listen-port 9001 --peers-file peers_angelo.json

# Terminal 2
source .venv/bin/activate
python mesh_node.py --name diego  --listen-port 9002 --peers-file peers_diego.json

# Terminal 3
source .venv/bin/activate
python mesh_node.py --name jorge  --listen-port 9003 --peers-file peers_jorge.json
```

Espera ~10 s (recarga de peers) y escribe un mensaje + Enter en cualquiera de
las 3 terminales; los otros dos lo reciben. `/quit` para salir.

## 4. Cómo saber tu URL pública para compartirla

Al iniciar con `--bore`, bore imprime una línea como:

```
Listening at bore.pub:XXXXX
```

y el nodo la reimprime en un formato listo para copiar:

```
[*] bore TCP: bore.pub:XXXXX
[*] Comparte:  "angelo": "bore.pub:XXXXX"
```

**Tu URL para compartir es `bore.pub:XXXXX`** (o `host:puerto` de tu servidor
bore propio): la parte `host:puerto` de la línea `Listening at`, **no** tu
puerto local. Copia exactamente ese texto.

Notas:

- El puerto público **cambia cada vez que reinicias** el nodo/bore. Si reinicias,
  vuelve a compartir tu nueva dirección; los demás la actualizan en su JSON
  (sus nodos la recargan solos, ver abajo).
- Si prefieres verlo por separado, puedes lanzar bore a mano en otra terminal:
  ```bash
  bore local 9000 --to bore.pub      # muestra "Listening at bore.pub:XXXXX"
  ```
  y ejecutar `python mesh_node.py ... --peers-file ...` sin `--bore`, usando el
  mismo puerto local. Entonces compartes la dirección que imprimió `bore`.

## 5. Pegar las URLs en tu peers_<nombre>.json

Cada integrante edita **su propio** `peers_<nombre>.json` (p. ej. Angelo edita
`peers_angelo.json`). Formato:

```json
{
  "diego": "bore.pub:12345",
  "jorge": "bore.pub:23456"
}
```

Reglas:

- La **clave** es el `--name` con que corre el otro integrante (`diego`, `jorge`, ...).
- El **valor** es la dirección `host:puerto` pública que esa persona compartió
  (la línea `[*] Comparte: ...` de su nodo). Reemplaza `REEMPLAZAR_HOST` y
  `REEMPLAZAR_PUERTO`.
- **No incluyas tu propia entrada**; solo los peers a los que quieres conectarte.
- El archivo se **relee cada 10 segundos**: no necesitas reiniciar tu nodo
  cuando un compañero te pasa o actualiza su dirección; edítalo y espera ~10 s.
- Si no incluyes a alguien, simplemente no se conecta a ti/él; se puede agregar
  después sin reiniciar.

### Flujo típico del equipo

1. Cada quien ejecuta su nodo con `--bore` y su `--name` y `--peers-file`.
2. Cada quien copia su línea `[*] Comparte: "nombre": "host:puerto"`.
3. Se intercambian esas direcciones (chat, pizarra, etc.).
4. Cada quien pega en su `peers_<nombre>.json` las direcciones de los **otros**
   integrantes con la clave igual a su `--name`.
5. Esperan ~10 s (o reinician) y la malla se conecta; si un nodo se cae, la
   reconexión es automática cuando vuelve con una dirección nueva actualizada
   en los JSON.

### Archivos de ejemplo incluidos

`peers_angelo.json`, `peers_diego.json`, `peers_jorge.json` ya tienen la
estructura correcta; solo hay que reemplazar `REEMPLAZAR_HOST:REEMPLAZAR_PUERTO`
con las direcciones reales de los demás.
