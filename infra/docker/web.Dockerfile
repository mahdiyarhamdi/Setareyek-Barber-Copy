FROM node:20-alpine
RUN apk add --no-cache curl
WORKDIR /app

COPY apps/web/package*.json ./
RUN npm ci --omit=dev --ignore-scripts
COPY apps/web/public/ ./public/
COPY apps/web/server.mjs ./

ENV HOST=0.0.0.0 PORT=3000 BARBER_API_ORIGIN=http://api:8000
USER node
EXPOSE 3000
CMD ["npm", "start"]
