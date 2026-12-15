# Obscura

**Copias de seguridad cifradas con AES-256, 7-Zip y volúmenes independientes.**

Obscura es una herramienta escrita en Bash para crear copias de seguridad cifradas de colecciones de fotografías y otros archivos personales.

Utiliza 7-Zip para cifrar los datos, ocultar los nombres de archivos y directorios y dividir las copias de seguridad en volúmenes de tamaño configurable.

Su objetivo es sencillo: poder utilizar servicios de almacenamiento en la nube sin tener que confiarles el acceso a nuestros archivos personales.

## Características

- **Cifrado AES-256** mediante el formato 7z.
- **Cifrado de nombres y estructura de directorios** mediante `-mhe=on`.
- **Sin compresión**, evitando procesamiento innecesario de fotografías y vídeos.
- **División en volúmenes** de tamaño configurable.
- **Verificación SHA-256** para detectar corrupción accidental.
- **Autenticación HMAC-SHA256** para detectar modificaciones del manifiesto de comprobación.
- **Prueba automática del archivo cifrado** antes de publicar la copia.
- **Extracción de copias de seguridad** con comprobaciones de integridad.
- Los archivos originales nunca se modifican ni se eliminan.

## Requisitos

Obscura está pensado para sistemas Linux y necesita:

- Bash.
- 7-Zip (`7zz` o `7z`).
- Python 3.
- `sha256sum`.
- `find`.
- `sort`.
- `mktemp`.
- **Contraseña de 64 caracteres**

En distribuciones basadas en Debian:

```bash
sudo apt update
sudo apt install python3 coreutils findutils
```

También necesitarás instalar una versión compatible de 7-Zip que proporcione `7zz` o `7z`.

## Instalación

Clona el repositorio:

```bash
git clone https://github.com/S3RGI09/obscura.git
cd Obscura
```

Dale permisos de ejecución al script:

```bash
chmod 700 obscura.sh
```

Ejecuta la herramienta:

```bash
./obscura.sh
```

## Configuración

Antes de utilizar Obscura, hay que modificar algunos parámetros al principio de `obscura.sh`.

### 1. Directorio de origen

Indica la carpeta que contiene las fotografías y archivos que quieres respaldar:

```bash
SOURCE_DIR="/home/USER/Imágenes/"
```
Sustituye el texto por tu ruta a tus fotos.

Obscura utilizará esta carpeta para crear el archivo cifrado, sin modificar los originales.

### 2. Directorio de salida

```bash
OUT_DIR="$SCRIPT_DIR/fotos"
```

Indica dónde se guardarán los volúmenes cifrados y los manifiestos de integridad.

Por defecto, se crea una carpeta llamada `fotos` junto al script.

### 3. Directorio de extracción

```bash
EXTRACT_DIR="$SCRIPT_DIR/fotos_recuperadas"
```

Aquí se colocarán los archivos recuperados durante la extracción.

### 4. Nombre del archivo

```bash
ARCHIVE_NAME="fotos.7z"
```

Permite modificar el nombre base del archivo generado.

### 5. Tamaño de los volúmenes

```bash
VOLUME_SIZE="3900m"
```

Determina el tamaño máximo aproximado de cada volumen.

| Parámetro | Tamaño aproximado |
|---|---:|
| `500m` | 500 MiB |
| `1000m` | 1 GiB |
| `2000m` | 2 GiB |
| `3900m` | 3,81 GiB |
| `4000m` | 3,91 GiB |

El valor predeterminado es `3900m`, manteniendo cada volumen por debajo de 4 GiB.

### 6. Contraseña

La implementación actual utiliza una contraseña de 64 caracteres:

```bash
PASSWORD="$(cat <<'OBSCURA_PASSWORD'
TU_CONTRASEÑA_AQUI
OBSCURA_PASSWORD
)"
```

Sustituye el texto de ejemplo por una contraseña aleatoria generada con un gestor de contraseñas **de 64 caracteres**.

**Advertencia de seguridad:**

- La implementación actual pasa la contraseña a 7-Zip mediante un argumento de línea de comandos. Puede ser visible temporalmente para otros procesos con permisos suficientes.
- Guarda una copia segura de la contraseña. Sin ella no podrás recuperar tus archivos.

## Funcionamiento

Obscura sigue un proceso de creación y verificación antes de publicar una copia de seguridad.

### 1. Prueba previa

Antes de procesar las fotografías, crea un pequeño archivo de prueba cifrado y comprueba que puede abrirse correctamente.

Si la prueba falla, cancela la creación principal.

### 2. Creación del archivo cifrado

Utiliza 7-Zip con los siguientes parámetros:

```bash
-m0=Copy
-mx=0
-mhe=on
-v3900m
```

Su significado:

- `-m0=Copy`: desactiva la compresión.
- `-mx=0`: establece el nivel de compresión a cero.
- `-mhe=on`: cifra también los encabezados, incluidos los nombres.
- `-v3900m`: divide el archivo en volúmenes de 3900 MiB.

El formato 7z utiliza AES-256 para el cifrado.

### 3. Manifiestos de integridad

Una vez creado el archivo, se generan dos manifiestos:

**SHA256SUMS**

Contiene los hashes SHA-256 de todos los volúmenes.

Permite detectar modificaciones o corrupción de los archivos.

**HMAC-SHA256SUMS**

Contiene un código de autenticación HMAC-SHA256 del manifiesto SHA-256, utilizando la contraseña como clave.

Permite detectar modificaciones no autorizadas del manifiesto.

### 4. Verificación

Obscura comprueba:

1. Que todos los volúmenes estén presentes.
2. Que los hashes SHA-256 sean correctos.
3. Que el HMAC sea válido.
4. Que 7-Zip pueda probar el archivo cifrado.

Solo después de superar las comprobaciones mueve los archivos a la carpeta de salida definitiva.

Si algo falla, conserva el directorio temporal para facilitar el diagnóstico.

### 5. Extracción

Durante la recuperación, Obscura:

1. Comprueba que están todos los volúmenes.
2. Verifica el HMAC.
3. Comprueba los hashes SHA-256.
4. Prueba el archivo cifrado con 7-Zip.
5. Extrae los archivos en el directorio configurado.

## Menú principal

Al ejecutar el programa aparece el siguiente menú:

```text
======================================
              OBSCURA
======================================

1) Crear archivo cifrado
2) Extraer archivo
3) Verificar archivo
4) Salir
```

**Crear archivo cifrado:** genera una copia de seguridad desde el directorio de origen.

**Extraer archivo:** verifica la copia y recupera su contenido.

**Verificar archivo:** comprueba los volúmenes, los manifiestos y el archivo cifrado sin extraerlo.

**Salir:** cierra el programa.

## Estructura de salida

Una copia de seguridad puede tener una estructura similar a esta:

```text
fotos/
├── fotos.7z.001
├── fotos.7z.002
├── fotos.7z.003
├── fotos.7z.004
├── ...
├── SHA256SUMS
└── HMAC-SHA256SUMS
```

El número de volúmenes dependerá del tamaño de los archivos originales.

## Consideraciones de seguridad

Obscura está diseñado para proteger archivos almacenados en servicios de nube que no necesariamente consideramos de confianza.

Sin embargo, el cifrado no elimina todos los riesgos:

- Protege la contraseña y conserva una copia independiente.
- No subas la contraseña junto a los volúmenes cifrados.
- Mantén el sistema local protegido frente a malware.
- Conserva copias adicionales de los archivos importantes.
- Ten en cuenta que el tamaño y el número de volúmenes siguen siendo visibles.
- Guarda una copia independiente de los manifiestos si quieres disponer de una referencia de integridad externa.

Obscura no protege frente a un ordenador comprometido mientras se cifran o descifran los archivos.

## Mi experiencia personal

Desarrollé Obscura por una necesidad bastante concreta.

Utilizo este script para subir copias de seguridad de mis fotografías personales a **TeraBox**, aprovechando el terabyte de almacenamiento gratuito que ofrece el servicio.

Sin embargo, no me fío especialmente de TeraBox a la hora de confiarle mis archivos personales. No quería que un proveedor de almacenamiento en la nube tuviese acceso a mis fotografías, nombres de archivos o estructura de directorios.

Por eso decidí cifrarlo todo localmente antes de subirlo.

De esta manera, TeraBox únicamente recibe volúmenes cifrados, sin acceso directo al contenido original.

Esta es la razón principal por la que desarrollé Obscura: **aprovechar el almacenamiento gratuito en la nube sin renunciar al control sobre la privacidad de mis copias de seguridad.**

## Licencia

Este proyecto se distribuye bajo la licencia GPL. Consulta el archivo `LICENSE` para conocer sus condiciones.
