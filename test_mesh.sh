#!/usr/bin/env bash
set -u

# ==============================================================================
# test_mesh.sh - Suite de prueba y diagnóstico local para mesh_node.py (Ubuntu)
# Genera un reporte consolidado (mesh_diagnostic_report.log) listo para analizar
# ==============================================================================

TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
LOG_DIR="test_logs_${TIMESTAMP}"
REPORT_FILE="mesh_diagnostic_report.log"
MAX_LINES_PER_NODE=2000

mkdir -p "$LOG_DIR"

# Detectar Python (.venv prioritario, si no python3 del sistema)
if [ -x ".venv/bin/python" ]; then
    PYTHON_BIN=".venv/bin/python"
else
    PYTHON_BIN="$(command -v python3)"
fi

PID_ANGELO=""
PID_DIEGO=""
PID_JORGE=""

ts_log() {
    local outfile="$1"
    local count=0
    while IFS= read -r line; do
        count=$((count + 1))
        if [ "$count" -le "$MAX_LINES_PER_NODE" ]; then
            printf '[%s] %s\n' "$(date +%H:%M:%S.%3N)" "$line" >> "$outfile"
        elif [ "$count" -eq $((MAX_LINES_PER_NODE + 1)) ]; then
            printf '[%s] [TEST_GUARD] LIMITE DE %d LINEAS ALCANZADO (posible broadcast storm)\n' \
                "$(date +%H:%M:%S.%3N)" "$MAX_LINES_PER_NODE" >> "$outfile"
        fi
    done
}

cleanup() {
    echo "[TEST] Limpiando procesos y descriptores..."
    for pid in "$PID_ANGELO" "$PID_DIEGO" "$PID_JORGE"; do
        if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null || true
            sleep 0.3
            kill -9 "$pid" 2>/dev/null || true
        fi
    done
    exec 3>&- 4>&- 5>&- 2>/dev/null || true
    rm -f "$LOG_DIR"/fifo_* 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "============================================================"
echo " Iniciando pruebas de mesh_node.py"
echo " Logs individuales: $LOG_DIR/"
echo " Reporte final:     $REPORT_FILE"
echo "============================================================"

# Verificar archivos requeridos
for f in mesh_node.py peers_angelo.json peers_diego.json peers_jorge.json; do
    if [ ! -f "$f" ]; then
        echo "[ERROR] Falta el archivo requerido: $f"
        exit 1
    fi
done

# Crear FIFOs para inyectar comandos a stdin sin cerrar el pipe
mkfifo "$LOG_DIR/fifo_angelo" "$LOG_DIR/fifo_diego" "$LOG_DIR/fifo_jorge"
exec 3<>"$LOG_DIR/fifo_angelo"
exec 4<>"$LOG_DIR/fifo_diego"
exec 5<>"$LOG_DIR/fifo_jorge"

touch "$LOG_DIR/angelo.log" "$LOG_DIR/diego.log" "$LOG_DIR/jorge.log"

# ---------------- FASE 1: Arranque de los 3 nodos ----------------
echo "[FASE 1] Levantando nodos angelo (9001), diego (9002) y jorge (9003)..."
"$PYTHON_BIN" -u mesh_node.py --name angelo --listen-port 9001 --peers-file peers_angelo.json <&3 \
    > >(ts_log "$LOG_DIR/angelo.log") 2>&1 &
PID_ANGELO=$!

"$PYTHON_BIN" -u mesh_node.py --name diego  --listen-port 9002 --peers-file peers_diego.json  <&4 \
    > >(ts_log "$LOG_DIR/diego.log") 2>&1 &
PID_DIEGO=$!

"$PYTHON_BIN" -u mesh_node.py --name jorge  --listen-port 9003 --peers-file peers_jorge.json  <&5 \
    > >(ts_log "$LOG_DIR/jorge.log") 2>&1 &
PID_JORGE=$!

echo "[FASE 1] Esperando 6s para establecimiento inicial de conexiones..."
sleep 6

SOCKETS_FASE1="$(ss -tnp 2>/dev/null | grep -E ':(9001|9002|9003)\b' || echo '(ss sin resultados o no disponible)')"
ESTAB_COUNT="$(echo "$SOCKETS_FASE1" | grep -c 'ESTAB' || true)"

# ---------------- FASE 2: Envío de mensaje desde angelo ----------------
echo "[FASE 2] Enviando TEST_MSG_01 desde angelo..."
printf '%s\n' "TEST_MSG_01_DESDE_ANGELO" >&3
sleep 3

# ---------------- FASE 3: Envío de mensaje desde diego ----------------
echo "[FASE 3] Enviando TEST_MSG_02 desde diego..."
printf '%s\n' "TEST_MSG_02_DESDE_DIEGO" >&4
sleep 2

# ---------------- FASE 4: Desconexión y reconexión de jorge ----------------
echo "[FASE 4] Simulando caída de jorge (kill $PID_JORGE)..."
kill "$PID_JORGE" 2>/dev/null || true
wait "$PID_JORGE" 2>/dev/null || true
sleep 2

echo "[FASE 4] Relanzando jorge y esperando 7s para reconexión..."
"$PYTHON_BIN" -u mesh_node.py --name jorge --listen-port 9003 --peers-file peers_jorge.json <&5 \
    > >(ts_log "$LOG_DIR/jorge.log") 2>&1 &
PID_JORGE=$!
sleep 7

printf '%s\n' "TEST_MSG_03_POST_RECONEXION" >&5
sleep 2

# ---------------- FASE 5: Cierre con /quit ----------------
echo "[FASE 5] Enviando /quit a los 3 nodos..."
printf '/quit\n' >&3
printf '/quit\n' >&4
printf '/quit\n' >&5
sleep 2

# ---------------- FASE 6: Análisis y reporte consolidado ----------------
echo "[FASE 6] Generando $REPORT_FILE ..."

count_hits() {
    grep -c "$1" "$2" 2>/dev/null || true
}

A_M1=$(count_hits "TEST_MSG_01_DESDE_ANGELO" "$LOG_DIR/angelo.log")
D_M1=$(count_hits "TEST_MSG_01_DESDE_ANGELO" "$LOG_DIR/diego.log")
J_M1=$(count_hits "TEST_MSG_01_DESDE_ANGELO" "$LOG_DIR/jorge.log")

A_M2=$(count_hits "TEST_MSG_02_DESDE_DIEGO" "$LOG_DIR/angelo.log")
D_M2=$(count_hits "TEST_MSG_02_DESDE_DIEGO" "$LOG_DIR/diego.log")
J_M2=$(count_hits "TEST_MSG_02_DESDE_DIEGO" "$LOG_DIR/jorge.log")

A_M3=$(count_hits "TEST_MSG_03_POST_RECONEXION" "$LOG_DIR/angelo.log")
D_M3=$(count_hits "TEST_MSG_03_POST_RECONEXION" "$LOG_DIR/diego.log")
J_M3=$(count_hits "TEST_MSG_03_POST_RECONEXION" "$LOG_DIR/jorge.log")

LINES_A=$(wc -l < "$LOG_DIR/angelo.log")
LINES_D=$(wc -l < "$LOG_DIR/diego.log")
LINES_J=$(wc -l < "$LOG_DIR/jorge.log")

dump_log_excerpt() {
    local title="$1"
    local file="$2"
    local total
    total=$(wc -l < "$file")
    echo "------------------------------------------------------------"
    echo " LOG: $title (Total líneas: $total)"
    echo "------------------------------------------------------------"
    if [ "$total" -le 120 ]; then
        cat "$file"
    else
        echo ">>> PRIMERAS 80 LÍNEAS:"
        head -n 80 "$file"
        echo ""
        echo "... [OMITIDAS $((total - 120)) LÍNEAS] ..."
        echo ""
        echo ">>> ÚLTIMAS 40 LÍNEAS:"
        tail -n 40 "$file"
    fi
    echo ""
}

{
    echo "============================================================"
    echo " REPORTE DE DIAGNÓSTICO - mesh_node.py"
    echo "============================================================"
    echo "Fecha:        $(date -Iseconds)"
    echo "Sistema:      $(uname -srm)"
    echo "Python:       $($PYTHON_BIN --version 2>&1) ($PYTHON_BIN)"
    echo "Directorio:   $(pwd)"
    echo ""
    echo "=== 1. RESUMEN DE MÉTRICAS (Esperado: 1 aparición por mensaje en cada nodo) ==="
    printf "%-30s | %-8s | %-8s | %-8s\n" "Métrica / Mensaje" "angelo" "diego" "jorge"
    printf "%-30s-+-%-8s-+-%-8s-+-%-8s\n" "------------------------------" "--------" "--------" "--------"
    printf "%-30s | %-8s | %-8s | %-8s\n" "TEST_MSG_01 (desde angelo)" "$A_M1" "$D_M1" "$J_M1"
    printf "%-30s | %-8s | %-8s | %-8s\n" "TEST_MSG_02 (desde diego)"  "$A_M2" "$D_M2" "$J_M2"
    printf "%-30s | %-8s | %-8s | %-8s\n" "TEST_MSG_03 (post-reconn)"  "$A_M3" "$D_M3" "$J_M3"
    printf "%-30s | %-8s | %-8s | %-8s\n" "Total líneas en log"        "$LINES_A" "$LINES_D" "$LINES_J"
    echo ""
    echo "Conexiones TCP ESTAB en Fase 1 (puertos 9001-9003): $ESTAB_COUNT"
    echo "(Nota: en 3 nodos sin duplicados son 6 extremos ESTAB = 3 conexiones;"
    echo "       con conexiones duplicadas bidireccionales serán 12 extremos ESTAB)"
    echo ""
    echo "=== 2. ESTADO DE SOCKETS TCP (FASE 1) ==="
    echo "$SOCKETS_FASE1"
    echo ""
    echo "=== 3. CONFIGURACIONES JSON USADAS ==="
    for f in peers_angelo.json peers_diego.json peers_jorge.json; do
        echo "--- $f ---"
        cat "$f"
        echo ""
    done
    echo "=== 4. LOGS DE LAS TERMINALES ==="
    dump_log_excerpt "angelo (9001)" "$LOG_DIR/angelo.log"
    dump_log_excerpt "diego (9002)"  "$LOG_DIR/diego.log"
    dump_log_excerpt "jorge (9003)"  "$LOG_DIR/jorge.log"
} > "$REPORT_FILE"

echo "[OK] Prueba finalizada. Revisa o comparte: $REPORT_FILE"