# Reklam Studio

Telefondan reklam videosu edit sistemi (Azərbaycan və rus dili).

## İşə salmaq
Lazımdır: Python 3.12+, FFmpeg, DejaVu şrifti. Server üçün ən azı 4 CPU və 8 GB RAM tövsiyə olunur.

    pip install -r requirements.txt
    APP_PASSWORD=sizin-parol uvicorn app.main:app --host 0.0.0.0 --port 8000

Docker ilə:

    docker build -t studio .
    docker run -d -p 8000:8000 -e APP_PASSWORD=sizin-parol -v studio-data:/srv/data studio

İlk videoda tanıma modeli (təxminən 1.6 GB) internetdən yüklənir.

## Vacib
- APP_PASSWORD mütləq qoyulmalıdır, əks halda sistem hamıya açıqdır.
- İnternetdə istifadə üçün HTTPS lazımdır (parol və telefonda paylaşma düyməsi üçün).
- WHISPER_MODEL=small: daha sürətli, amma Azərbaycan dilində xeyli zəif.

## Test
    pytest tests/test_timing.py
    python tests/e2e.py http://127.0.0.1:8000 /tmp/e2e   # espeak-ng lazımdır, boş baza ilə

## Səs
- MP3 ilə orijinal səsi əvəz etmək olur; subtitr və şəkillər yeni səsə görə yenidən vaxtlanır.
- Fon musiqisinin səsi 0-100% tənzimlənir və danışıq gedəndə avtomatik alçalır.
- Test: python tests/e2e_audio.py URL QOVLUQ (e2e.py-dən sonra).
