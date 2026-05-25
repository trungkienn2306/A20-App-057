# syntax=docker/dockerfile:1.7

ARG NODE_IMAGE=node:22.13.1-alpine3.21

FROM ${NODE_IMAGE} AS base
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
RUN apk add --no-cache libc6-compat

FROM base AS deps
COPY package.json package-lock.json ./
RUN npm ci

FROM base AS builder
ARG NEXT_PUBLIC_API_BASE_URL
ARG NEXT_PUBLIC_STUDENT_CHAT_API_URL
ARG NEXT_PUBLIC_STUDENT_CHAT_WS_URL
ARG NEXT_PUBLIC_ADMIN_CHAT_API_URL
ARG NEXT_PUBLIC_ADMIN_CHAT_WS_URL
ENV NODE_ENV=production \
    NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL} \
    NEXT_PUBLIC_STUDENT_CHAT_API_URL=${NEXT_PUBLIC_STUDENT_CHAT_API_URL} \
    NEXT_PUBLIC_STUDENT_CHAT_WS_URL=${NEXT_PUBLIC_STUDENT_CHAT_WS_URL} \
    NEXT_PUBLIC_ADMIN_CHAT_API_URL=${NEXT_PUBLIC_ADMIN_CHAT_API_URL} \
    NEXT_PUBLIC_ADMIN_CHAT_WS_URL=${NEXT_PUBLIC_ADMIN_CHAT_WS_URL}
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN test -n "$NEXT_PUBLIC_API_BASE_URL" \
    && test -n "$NEXT_PUBLIC_STUDENT_CHAT_API_URL" \
    && test -n "$NEXT_PUBLIC_STUDENT_CHAT_WS_URL" \
    && test -n "$NEXT_PUBLIC_ADMIN_CHAT_API_URL" \
    && test -n "$NEXT_PUBLIC_ADMIN_CHAT_WS_URL" \
    && npm run build

FROM ${NODE_IMAGE} AS runner
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000
RUN apk add --no-cache libc6-compat wget \
    && addgroup -S nodejs -g 1001 \
    && adduser -S nextjs -u 1001

USER nextjs

COPY --from=builder --chown=nextjs:nodejs /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD wget -qO- http://127.0.0.1:3000/ >/dev/null || exit 1

CMD ["node", "server.js"]
