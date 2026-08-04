FROM node:20-alpine AS build

WORKDIR /app

COPY yamly_frontend/package.json yamly_frontend/package-lock.json ./
RUN npm ci

COPY yamly_frontend/ ./

ARG VITE_API_BASE_URL=/
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
