# 設定檔打包進映像，不從 runner 的工作目錄掛載：工作目錄的檔案消失時，
# Docker 會以 root 建出同名目錄，曾讓之後每次 checkout 都失敗（#750）。
ARG STACK_VERSION
FROM docker.elastic.co/beats/filebeat:${STACK_VERSION}
COPY --chown=root:root filebeat.yml /usr/share/filebeat/filebeat.yml
