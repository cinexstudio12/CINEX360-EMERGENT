# Cinex360 website: React production build, served by Caddy, which also does HTTPS and passes /api
# to the backend (config in deploy/Caddyfile, mounted by deploy/docker-compose.prod.yml).

FROM node:22-slim AS build
WORKDIR /app
RUN corepack enable
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
COPY package.json yarn.lock ./
# The optional build secret "extra_ca" adds a CA certificate, only for machines whose antivirus intercepts HTTPS
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/extra_ca; fi; \
    yarn install --frozen-lockfile --network-timeout 600000
COPY . .
# The API is on the same domain under /api, so no backend URL is baked in
ENV REACT_APP_BACKEND_URL="" GENERATE_SOURCEMAP=false DISABLE_ESLINT_PLUGIN=true
RUN yarn build

FROM caddy:2.11.9-alpine
# Security updates for the Alpine packages (OpenSSL, musl, zlib...) released since the base image was built
# (the optional extra_ca is used only during this step; update-ca-certificates rebuilds the bundle without it)
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then cat /run/secrets/extra_ca >> /etc/ssl/certs/ca-certificates.crt; fi; \
    apk upgrade --no-cache && update-ca-certificates 2>/dev/null
COPY --from=build /app/build /srv
