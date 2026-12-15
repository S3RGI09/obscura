
#!/usr/bin/env bash
set -Eeuo pipefail
export LC_ALL=C
umask 077

# ============================================================
# CONFIGURACIÓN
# ============================================================

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

SOURCE_DIR="/home/USER/Imágenes/"
OUT_DIR="$SCRIPT_DIR/fotos"
EXTRACT_DIR="$SCRIPT_DIR/fotos_recuperadas"

ARCHIVE_NAME="fotos.7z"
VOLUME_SIZE="3900m"

# ============================================================
# CONTRASEÑA
# ============================================================
# Sustituye el texto siguiente por tu contraseña OBLIGATORIO 64 CARACTERES.
# No añadas comillas adicionales dentro de la contraseña.
#
# El heredoc permite utilizar caracteres como $, ', ", \ y !
# sin que Bash los interprete.

PASSWORD="$(cat <<'OBSCURA_PASSWORD'
TU_CONTRASEÑA_AQUI
OBSCURA_PASSWORD
)"

if [[ ${#PASSWORD} -ne 64 ]]; then
    echo "ERROR: La contraseña debe tener exactamente 64 caracteres."
    unset PASSWORD
    exit 1
fi

# Evita mostrar accidentalmente la contraseña al salir.
trap 'unset PASSWORD' EXIT

# ============================================================
# DETECTAR 7-ZIP
# ============================================================

if command -v 7zz >/dev/null 2>&1; then
    ZIP="$(command -v 7zz)"
elif command -v 7z >/dev/null 2>&1; then
    ZIP="$(command -v 7z)"
else
    echo "ERROR: No se encuentra 7-Zip."
    exit 1
fi

for cmd in sha256sum python3 find sort mktemp; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "ERROR: Falta el programa: $cmd"
        exit 1
    fi
done

# ============================================================
# EJECUTAR 7-ZIP
# ============================================================
# La contraseña se pasa mediante -pCONTRASEÑA.
# No se utiliza stdin ni se depende de una petición interactiva.

run_7z() {
    "$ZIP" "$@" "-p${PASSWORD}"
}

# ============================================================
# PRUEBA PREVIA DE CONTRASEÑA Y CIFRADO
# ============================================================

test_password() {
    local test_dir
    local test_archive

    echo
    echo "Realizando prueba previa de cifrado..."
    echo "No se tocarán todavía las fotografías."

    test_dir="$(mktemp -d "$SCRIPT_DIR/.obscura-test.XXXXXX")"
    test_archive="$test_dir/prueba.7z"

    printf 'Prueba de cifrado Obscura\n' > "$test_dir/prueba.txt"

    echo
    echo "Creando archivo de prueba..."

    if ! run_7z a \
        -t7z \
        -m0=Copy \
        -mhe=on \
        "$test_archive" \
        "$test_dir/prueba.txt"; then

        echo "ERROR: No se ha podido crear el archivo de prueba."
        rm -rf -- "$test_dir"
        return 1
    fi

    echo
    echo "Verificando archivo de prueba..."

    if ! run_7z t "$test_archive"; then
        echo "ERROR: La contraseña o el cifrado no han superado la prueba."
        rm -rf -- "$test_dir"
        return 1
    fi

    rm -rf -- "$test_dir"

    echo
    echo "PRUEBA PREVIA SUPERADA."
    return 0
}

# ============================================================
# UTILIDADES
# ============================================================

pause() {
    echo
    read -r -p "Pulsa ENTER para continuar..."
}

preserve_stage() {
    echo
    echo "Los archivos temporales se conservan para investigar el fallo:"
    echo "$1"
}

get_parts() {
    local directory="$1"

    PARTS=()

    mapfile -t PARTS < <(
        find "$directory" -maxdepth 1 -type f \
            -name "$ARCHIVE_NAME.[0-9]*" -print |
        sort -V
    )
}

check_parts() {
    local expected=1
    local suffix
    local number
    local part

    if [[ ${#PARTS[@]} -eq 0 ]]; then
        echo "ERROR: No se han encontrado volúmenes."
        return 1
    fi

    for part in "${PARTS[@]}"; do
        suffix="${part##*.}"

        if [[ ! "$suffix" =~ ^[0-9]{3,}$ ]]; then
            echo "ERROR: Nombre de volumen incorrecto: $part"
            return 1
        fi

        number=$((10#$suffix))

        if (( number != expected )); then
            printf 'ERROR: Falta el volumen %03d.\n' "$expected"
            return 1
        fi

        ((expected += 1))
    done

    echo "Volúmenes encontrados: ${#PARTS[@]}"
}

# ============================================================
# SHA-256
# ============================================================

create_sha() {
    local directory="$1"
    local -a names=()
    local part

    for part in "${PARTS[@]}"; do
        names+=("${part##*/}")
    done

    (
        cd "$directory"
        sha256sum -- "${names[@]}" > SHA256SUMS
    )
}

verify_sha() {
    local directory="$1"

    if [[ ! -f "$directory/SHA256SUMS" ]]; then
        echo "ERROR: No existe SHA256SUMS."
        return 1
    fi

    (
        cd "$directory"
        sha256sum --check --strict SHA256SUMS
    )
}

# ============================================================
# HMAC-SHA256
# ============================================================

hmac_manifest() {
    local mode="$1"
    local directory="$2"

    printf '%s\n' "$PASSWORD" |
    python3 -c '
import sys
import os
import hmac
import hashlib

mode = sys.argv[1]
directory = sys.argv[2]

key = sys.stdin.buffer.readline().rstrip(b"\n")

if len(key) != 64:
    print("ERROR: Contraseña incorrecta.")
    sys.exit(1)

source = os.path.join(directory, "SHA256SUMS")
destination = os.path.join(directory, "HMAC-SHA256SUMS")

if not os.path.isfile(source):
    print("ERROR: No existe SHA256SUMS.")
    sys.exit(1)

with open(source, "rb") as f:
    data = f.read()

digest = hmac.new(
    key,
    b"Obscura-HMAC-SHA256-v1" + data,
    hashlib.sha256
).hexdigest()
legacy_digest = hmac.new(
    key,
    b"FotoVault-HMAC-SHA256-v1" + data,
    hashlib.sha256
).hexdigest()

if mode == "create":
    with open(destination, "w", encoding="ascii") as f:
        f.write(digest + "  SHA256SUMS\n")
    print("HMAC-SHA256 generado.")

elif mode == "verify":
    if not os.path.isfile(destination):
        print("ERROR: No existe HMAC-SHA256SUMS.")
        sys.exit(1)

    with open(destination, "r", encoding="ascii") as f:
        fields = f.read().strip().split()

    if len(fields) != 2 or fields[1] != "SHA256SUMS":
        print("ERROR: Formato HMAC incorrecto.")
        sys.exit(1)

    if not (hmac.compare_digest(fields[0], digest) or
            hmac.compare_digest(fields[0], legacy_digest)):
        print("ERROR: HMAC incorrecto.")
        sys.exit(1)

    print("HMAC-SHA256 correcto.")

else:
    sys.exit(1)
' "$mode" "$directory"
}

# ============================================================
# VERIFICACIÓN COMPLETA
# ============================================================

verify_all() {
    local directory="$1"

    echo
    echo "Comprobando volúmenes..."

    get_parts "$directory"

    if ! check_parts; then
        return 1
    fi

    echo
    echo "Comprobando HMAC-SHA256..."

    if ! hmac_manifest verify "$directory"; then
        return 1
    fi

    echo
    echo "Comprobando SHA-256..."

    if ! verify_sha "$directory"; then
        return 1
    fi

    echo
    echo "Probando archivo cifrado..."

    if ! run_7z t "${PARTS[0]}"; then
        echo "ERROR: 7-Zip no ha podido verificar el archivo."
        return 1
    fi

    echo
    echo "VERIFICACIÓN COMPLETADA CORRECTAMENTE."
}

# ============================================================
# CREACIÓN
# ============================================================

create_archive() {
    local stage
    local source_parent
    local source_name

    echo
    echo "=== CREACIÓN DEL ARCHIVO CIFRADO ==="

    if [[ ! -d "$SOURCE_DIR" ]]; then
        echo "ERROR: No existe la carpeta de origen:"
        echo "$SOURCE_DIR"
        return 1
    fi

    if [[ -e "$OUT_DIR" || -L "$OUT_DIR" ]]; then
        echo "ERROR: Ya existe la carpeta de salida:"
        echo "$OUT_DIR"
        return 1
    fi

    # No empezar con 68 GB sin comprobar antes la contraseña.
    if ! test_password; then
        echo "La creación principal queda cancelada."
        return 1
    fi

    stage="$(mktemp -d "$SCRIPT_DIR/.obscura.XXXXXX")"

    source_parent="$(dirname "$SOURCE_DIR")"
    source_name="$(basename "$SOURCE_DIR")"

    echo
    echo "Origen: $SOURCE_DIR"
    echo "Destino: $OUT_DIR"
    echo "Cifrado: AES-256"
    echo "Cifrado de nombres: activado"
    echo "Compresión: desactivada"
    echo "Volúmenes: $VOLUME_SIZE"
    echo

    echo "Creando archivo..."

    if ! (
        cd "$source_parent"

        run_7z a \
            -t7z \
            -m0=Copy \
            -mx=0 \
            -mhe=on \
            "-v$VOLUME_SIZE" \
            "$stage/$ARCHIVE_NAME" \
            "$source_name/"
    ); then
        echo "ERROR: Falló la creación."
        preserve_stage "$stage"
        return 1
    fi

    echo
    echo "Buscando volúmenes..."

    get_parts "$stage"

    if ! check_parts; then
        preserve_stage "$stage"
        return 1
    fi

    echo
    echo "Generando SHA-256..."

    if ! create_sha "$stage"; then
        echo "ERROR: No se pudo crear SHA256SUMS."
        preserve_stage "$stage"
        return 1
    fi

    echo
    echo "Generando HMAC-SHA256..."

    if ! hmac_manifest create "$stage"; then
        echo "ERROR: No se pudo crear HMAC."
        preserve_stage "$stage"
        return 1
    fi

    echo
    echo "Verificando archivo cifrado..."

    if ! run_7z t "${PARTS[0]}"; then
        echo "ERROR: La prueba de 7-Zip ha fallado."
        preserve_stage "$stage"
        return 1
    fi

    echo
    echo "Verificando manifiestos..."

    if ! hmac_manifest verify "$stage"; then
        preserve_stage "$stage"
        return 1
    fi

    if ! verify_sha "$stage"; then
        preserve_stage "$stage"
        return 1
    fi

    echo
    echo "Publicando archivos..."

    if ! mv -- "$stage" "$OUT_DIR"; then
        echo "ERROR: No se pudo publicar la carpeta."
        preserve_stage "$stage"
        return 1
    fi

    echo
    echo "CREACIÓN COMPLETADA."
    echo "Archivos guardados en: $OUT_DIR"
}

# ============================================================
# EXTRACCIÓN
# ============================================================

extract_archive() {
    local stage

    echo
    echo "=== EXTRACCIÓN ==="

    if [[ ! -d "$OUT_DIR" ]]; then
        echo "ERROR: No existe $OUT_DIR."
        return 1
    fi

    if [[ -e "$EXTRACT_DIR" || -L "$EXTRACT_DIR" ]]; then
        echo "ERROR: Ya existe $EXTRACT_DIR."
        echo "No se sobrescribirán archivos."
        return 1
    fi

    echo
    echo "Verificando archivos antes de extraer..."

    if ! verify_all "$OUT_DIR"; then
        echo "ERROR: No se extraerá nada."
        return 1
    fi

    get_parts "$OUT_DIR"

    stage="$(mktemp -d "$SCRIPT_DIR/.obscura-extract.XXXXXX")"

    echo
    echo "Extrayendo..."

    if ! run_7z x "${PARTS[0]}" "-o$stage" -y; then
        echo "ERROR: Extracción fallida."
        preserve_stage "$stage"
        return 1
    fi

    if ! mv -- "$stage" "$EXTRACT_DIR"; then
        echo "ERROR: No se pudo publicar la extracción."
        preserve_stage "$stage"
        return 1
    fi

    echo
    echo "EXTRACCIÓN COMPLETADA."
    echo "Archivos recuperados en: $EXTRACT_DIR"
}

# ============================================================
# MENÚ
# ============================================================

while true; do
    echo
    echo "======================================"
    echo "              OBSCURA"
    echo "======================================"
    echo
    echo "1) Crear archivo cifrado"
    echo "2) Extraer archivo"
    echo "3) Verificar archivo"
    echo "4) Salir"
    echo

    read -r -p "Selecciona una opción: " option

    case "$option" in
        1)
            create_archive
            pause
            ;;
        2)
            extract_archive
            pause
            ;;
        3)
            if [[ -d "$OUT_DIR" ]]; then
                verify_all "$OUT_DIR"
            else
                echo "ERROR: No existe la carpeta de archivos."
            fi
            pause
            ;;
        4)
            echo "Saliendo..."
            exit 0
            ;;
        *)
            echo "Opción no válida."
            pause
            ;;
    esac
done
