FROM node:20-alpine
WORKDIR /web
COPY package.json package-lock.json* /web/
RUN if [ -f package-lock.json ]; then npm ci; else npm i; fi
COPY . /web/
RUN npm run build
CMD ["sh", "-lc", "ls -la dist && sleep 2 && echo done"]
