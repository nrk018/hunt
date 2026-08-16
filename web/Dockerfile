FROM node:22-alpine
WORKDIR /app
COPY web/package.json web/package-lock.json* ./
RUN npm install
COPY web .
ENV API_INTERNAL_URL=http://api:8000
EXPOSE 3000
CMD ["npm", "run", "dev"]
