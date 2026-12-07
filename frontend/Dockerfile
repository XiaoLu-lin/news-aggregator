# 多源财经快讯聚合 · 前端镜像（构建静态产物 + Nginx 托管与反代）
FROM node:22-alpine AS build

WORKDIR /app

RUN corepack enable

# .npmrc 必须和 package.json 一起 COPY，否则安装时读不到 node-linker 配置
COPY package.json pnpm-lock.yaml .npmrc ./
RUN pnpm install --frozen-lockfile

COPY . .
RUN pnpm build

FROM nginx:1.27-alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
