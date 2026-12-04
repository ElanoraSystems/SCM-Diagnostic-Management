# Build the React app, then serve it from an unprivileged nginx that also proxies /api to the backend.
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build
# Files copied from a developer machine can be owner-only; nginx runs unprivileged and must be able to read them.
RUN chmod -R a+rX dist

FROM nginxinc/nginx-unprivileged:1.27-alpine
# Where the API lives. Docker Compose uses these defaults; on Render the blueprint sets them from the API service.
ENV BACKEND_HOST=backend BACKEND_PORT=8000
# The nginx image fills ${BACKEND_HOST} and ${BACKEND_PORT} into this template each time the container starts.
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --chmod=755 docker/15-resolver.sh /docker-entrypoint.d/15-resolver.sh
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD wget -qO- http://127.0.0.1:8080/ >/dev/null || exit 1
