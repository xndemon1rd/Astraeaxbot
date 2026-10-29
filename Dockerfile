# --- PO-token generator (bgutil provider; needs Node 22) -----------------------
FROM node:22-bookworm-slim AS bgutil
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 --branch 2.0.0 https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git /opt/bgutil-ytdlp-pot-provider
WORKDIR /opt/bgutil-ytdlp-pot-provider/server
RUN npm install --ignore-scripts && npx tsc

# --- the bot ---------------------------------------------------------------------
FROM nikolaik/python-nodejs:python3.10-nodejs20
RUN apt-get update -y && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends ffmpeg \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*
# yt-dlp needs a JavaScript runtime for YouTube (deno preferred, node 20+ as backup)
RUN npm install -g deno
# Node 22 is kept in its own folder so the image's Node 20 (used by yt-dlp) is untouched
COPY --from=bgutil /opt/bgutil-ytdlp-pot-provider /opt/bgutil-ytdlp-pot-provider
COPY --from=bgutil /usr/local/bin/node /opt/node22/bin/node
COPY . /app/
WORKDIR /app/
RUN pip3 install --no-cache-dir --upgrade --requirement requirements.txt
RUN pip3 install --no-cache-dir "pymongo==4.6.3"
RUN /opt/node22/bin/node --version \
    && test -f /opt/bgutil-ytdlp-pot-provider/server/build/main.js \
    && python3 -c "import importlib.metadata as m; print('bgutil-ytdlp-pot-provider=' + m.version('bgutil-ytdlp-pot-provider'))"
CMD bash start
