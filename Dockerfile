FROM node:22-alpine AS frontend
WORKDIR /src
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web .
RUN npm run build

FROM golang:1.25-alpine AS backend
WORKDIR /src
COPY api/go.* ./
RUN go mod download
COPY api/*.go ./
RUN go test ./... && CGO_ENABLED=0 go build -trimpath -o /neurosim .

FROM alpine:3.22
COPY --from=backend /neurosim /usr/local/bin/neurosim
COPY --from=frontend /src/dist /web
ENV WEB_DIR=/web
USER 65534:65534
CMD ["neurosim"]
