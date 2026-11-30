FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:stable-alpine
COPY --from=build /app/dist/ausubel-edu/browser /usr/share/nginx/html
RUN rm /etc/nginx/conf.d/default.conf
COPY --from=nginx_config default.conf /etc/nginx/conf.d/site.conf
COPY --from=nginx_config site.inc institutional.conf /etc/nginx/ausubel/
EXPOSE 8080 8443
