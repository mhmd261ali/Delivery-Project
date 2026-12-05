FROM node:22-alpine AS build
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx/nginx.prod.conf /etc/nginx/conf.d/default.conf
COPY nginx/nginx.ssl.conf /etc/nginx/ssl.conf.available
COPY nginx/docker-entrypoint.sh /docker-entrypoint.d/40-optional-ssl.sh
COPY --from=build /src/dist /usr/share/nginx/html
RUN chmod +x /docker-entrypoint.d/40-optional-ssl.sh
