# La configuración se copia a la imagen (sin bind mount) para que funcione
# igual desde el Dev Container con docker-outside-of-docker.
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/nginx.conf
