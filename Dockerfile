FROM nikolaik/python-nodejs:python3.10-nodejs20
RUN apt-get update -y && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends ffmpeg \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*
# yt-dlp needs a JavaScript runtime for YouTube (deno preferred, node 20+ as backup)
RUN npm install -g deno
COPY . /app/
WORKDIR /app/
RUN pip3 install --no-cache-dir --upgrade --requirement requirements.txt
RUN pip3 install --no-cache-dir "pymongo==4.6.3"
CMD bash start
