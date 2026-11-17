# PartsPilot Node Runner Image
# Isolated, non-root runner for JavaScript/TypeScript test & build execution
FROM node:20-slim

# Install common testing utilities globally
RUN npm install -g jest vitest mocha --ignore-scripts

# Create workspace directory owned by the built-in non-root node user (uid 1000)
RUN mkdir -p /workspace /tmp/sandbox && \
    chown -R node:node /workspace /tmp/sandbox

WORKDIR /workspace
USER node

ENV HOME=/tmp/sandbox \
    NODE_ENV=test \
    CI=true

CMD ["npm", "test"]
