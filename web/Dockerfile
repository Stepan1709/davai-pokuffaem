FROM node:24-alpine AS base
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# Local development: the source is mounted over /app, the server reloads on changes.
FROM base AS dev
COPY . .
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS build
COPY . .
RUN npm run build

FROM node:24-alpine AS prod
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev
COPY --from=build /app/build build
# Photos come through this service: the default limit of 512 KB is too small.
ENV NODE_ENV=production PORT=8000 HOST=0.0.0.0 BODY_SIZE_LIMIT=40M
USER node
CMD ["node", "build"]
