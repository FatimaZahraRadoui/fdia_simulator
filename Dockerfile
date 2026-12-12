# Image utilisée par Render (gratuit, 512 Mo) ou tout hébergeur Docker pour héberger le simulateur.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
# scikit-learn 1.9.1 = même version que le cache .cache/ fourni (pas de ré-entraînement au démarrage)
RUN pip install --no-cache-dir -r requirements.txt scikit-learn==1.9.1 gunicorn
COPY . .
RUN mkdir -p /app/.cache && chmod -R a+rwX /app/.cache
ENV FDIA_WARMUP=1 PORT=7860 OMP_NUM_THREADS=1 MALLOC_ARENA_MAX=2
EXPOSE 7860
# 1 worker + threads : les détecteurs sont chargés une seule fois en mémoire
CMD ["sh","-c","gunicorn -b 0.0.0.0:${PORT} --workers 1 --threads 2 --timeout 180 app:app"]
