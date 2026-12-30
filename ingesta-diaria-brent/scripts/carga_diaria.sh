#!/usr/bin/env bash
#
# Ejecucion diaria del pipeline, pensada para cron.
#
# Para programarla todos los dias a las 7:15 de la manana:
#
#   crontab -e
#   15 7 * * * /ruta/al/proyecto/scripts/carga_diaria.sh
#
# Elegi el minuto 15 y no en punto a proposito: a las 7:00 en punto se
# ejecuta medio mundo.

set -euo pipefail   # cortar ante cualquier error, variable sin definir
                    # o fallo dentro de una tuberia

PROYECTO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIR_LOGS="${PROYECTO}/logs"
LOG="${DIR_LOGS}/carga_$(date +%Y-%m-%d).log"
BLOQUEO="${DIR_LOGS}/.ejecucion.lock"

mkdir -p "${DIR_LOGS}"

# Un solo proceso a la vez. Si la carga de ayer sigue corriendo (porque
# el origen esta lento, por ejemplo), la de hoy no arranca encima: dos
# procesos escribiendo la misma base al mismo tiempo la corrompen.
exec 9>"${BLOQUEO}"
if ! flock -n 9; then
    echo "$(date '+%F %T')  Ya hay una carga en curso, no arranco otra" >> "${LOG}"
    exit 0
fi

{
    echo "========================================================"
    echo "Inicio: $(date '+%F %T')"
    echo "========================================================"
} >> "${LOG}"

cd "${PROYECTO}"

if python3 main.py >> "${LOG}" 2>&1; then
    echo "Fin OK: $(date '+%F %T')" >> "${LOG}"
    CODIGO=0
else
    CODIGO=$?
    echo "FALLO (codigo ${CODIGO}): $(date '+%F %T')" >> "${LOG}"

    # Aqui iria el aviso real: un correo, un mensaje a Slack, lo que sea.
    # Lo dejo apuntado y no inventado, porque enviar notificaciones de
    # verdad es trabajo del proyecto de orquestacion, no de este.
    echo "AVISO: la carga del $(date +%F) fallo. Revisar ${LOG}" >&2
fi

# Los logs de mas de 30 dias se borran, si no la carpeta crece sin fin.
find "${DIR_LOGS}" -name 'carga_*.log' -type f -mtime +30 -delete

exit "${CODIGO}"
