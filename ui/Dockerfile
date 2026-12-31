FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build \
 && chown -R node:node /app

# In docker compose the API is the `api` service on the compose network.
ENV API_PROXY_TARGET=http://api:8000
EXPOSE 18026

USER node
CMD ["npx", "vite", "preview", "--host", "0.0.0.0", "--port", "18026"]
