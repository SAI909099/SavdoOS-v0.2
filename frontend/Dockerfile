# Frontend dev server image. Compose mounts the source for live reload.
FROM node:20-alpine

WORKDIR /app

# Dependency layer first so code changes don't reinstall packages.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .

ENV HOST=0.0.0.0
EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
