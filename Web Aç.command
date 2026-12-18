#!/bin/bash
# Çift tıklayın: web sürümünü bu bilgisayardan açar (github.io engelli ağlar için).
# Fotoğraflar yine hiçbir yere gönderilmez; model tarayıcıda çalışır.
cd "$(dirname "$0")/docs" || exit 1
PORT=8000
( sleep 1; open "http://localhost:$PORT/" ) &
echo "Sayfa açılıyor: http://localhost:$PORT/   (kapatmak için bu pencereyi kapatın)"
python3 -m http.server $PORT --bind 127.0.0.1
