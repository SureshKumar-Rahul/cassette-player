# ─── Build stage ───
FROM node:22-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# ─── Serve stage ───
FROM nginx:alpine

RUN apk add --no-cache tini && \
    addgroup -g 1000 -S appuser && adduser -u 1000 -S appuser -G appuser

# Remove default nginx config
RUN rm /etc/nginx/conf.d/default.conf

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

RUN chown -R appuser:appuser /var/cache/nginx /var/log/nginx /var/run && \
    sed -i 's/listen\s*80/listen 8080/' /etc/nginx/conf.d/default.conf

USER appuser
EXPOSE 8080

ENTRYPOINT ["/sbin/tini", "--"]
CMD ["nginx", "-g", "daemon off;"]
