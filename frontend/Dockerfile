# Stage 1: Prepare static assets
FROM alpine:3.20 AS builder
WORKDIR /build
COPY src/ ./dist/

# Stage 2: Nginx runtime
FROM nginx:1.27-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /build/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
