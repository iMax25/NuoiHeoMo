FROM node:20-alpine

WORKDIR /app

ENV NODE_OPTIONS=--dns-result-order=ipv4first

COPY package.json ./
RUN npm install --no-audit --no-fund

COPY . .

EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173"]
