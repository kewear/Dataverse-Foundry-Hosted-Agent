FROM python:3.12-slim

WORKDIR /app

COPY . user_agent/
WORKDIR /app/user_agent

RUN pip install --no-input --upgrade pip && \
    if [ -f requirements.txt ]; then \
    pip install --no-input -r requirements.txt; \
    else \
    echo "No requirements.txt found"; \
    fi

# Note: mcp-config.json is rendered at container start from
# mcp-config.template.json by main.py (so $DATAVERSE_URL is interpolated
# after env vars are injected, not baked into the image).

EXPOSE 8088

CMD ["python", "main.py"]

