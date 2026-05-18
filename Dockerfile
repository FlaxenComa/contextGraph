# Imagen base ligera con Python 3.11
FROM python:3.11-slim

# Buenas prácticas: sin .pyc y sin buffer en stdout/err (logs en tiempo real)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

# Usuario no root para evitar ejecutar como root dentro del contenedor
RUN useradd --create-home --uid 1000 mia

WORKDIR /app

# Si alguna rueda falla por falta de toolchain, descomenta la línea siguiente.
# Por defecto python:3.11-slim ya trae lo necesario para requests, networkx, pyvis,
# matplotlib y unidecode (todas con ruedas precompiladas para linux/amd64 y arm64).
# RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
#     && rm -rf /var/lib/apt/lists/*

# Instalación de dependencias Python (el código se monta como volumen, no se copia aquí)
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# El WORKDIR pertenece al usuario no root para que pueda escribir en los volúmenes montados
RUN chown -R mia:mia /app
USER mia

# Entrypoint genérico: permite `docker compose run --rm app src/scrapping.py`
ENTRYPOINT ["python"]
CMD ["--version"]
