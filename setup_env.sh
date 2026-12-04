#!/usr/bin/env bash
# Crea un entorno virtual de Python e instala las dependencias del proyecto.
set -euo pipefail

VENV_DIR="${1:-.venv}"
REQUIREMENTS_FILE="requirements.txt"

# Verificar que python3 está disponible
if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 no está instalado." >&2
    exit 1
fi

# Crear el entorno virtual si no existe
if [ ! -d "$VENV_DIR" ]; then
    echo "Creando entorno virtual en '$VENV_DIR'..."
    python3 -m venv "$VENV_DIR"
fi

# Activar el entorno virtual
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

# Actualizar pip
python -m pip install --upgrade pip

# Instalar dependencias (si existe requirements.txt y no está vacío)
if [ -f "$REQUIREMENTS_FILE" ] && grep -qEv '^\s*(#|$)' "$REQUIREMENTS_FILE"; then
    echo "Instalando dependencias desde '$REQUIREMENTS_FILE'..."
    python -m pip install -r "$REQUIREMENTS_FILE"
else
    echo "No hay dependencias externas que instalar (el proyecto usa solo la librería estándar de Python)."
fi

echo ""
echo "Entorno listo. Para activarlo:"
echo "  source $VENV_DIR/bin/activate"
