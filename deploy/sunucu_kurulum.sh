#!/bin/bash
# Ubuntu sunucuya (ör. Oracle Cloud Always Free, Ampere A1) kurulum.
# Kullanım (sunucuda):  curl -fsSL https://raw.githubusercontent.com/hmzsnc96/bagaj-gorsel-kontrol/main/deploy/sunucu_kurulum.sh | bash
# Sonra modelleri Mac'ten kopyalayın (README'deki "Sunucu" bölümü) ve servis kendiliğinden başlar.
set -euo pipefail
DIZIN="$HOME/bagaj"

sudo apt-get update -y
sudo apt-get install -y python3-venv python3-pip git libgl1 libglib2.0-0

if [ -d "$DIZIN/.git" ]; then git -C "$DIZIN" pull -q; else git clone -q https://github.com/hmzsnc96/bagaj-gorsel-kontrol.git "$DIZIN"; fi
cd "$DIZIN"
python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
mkdir -p modeller cikti

# Ön yüz servisi: yalnızca sunucunun kendisinden erişilebilir (127.0.0.1); dışarıdan SSH tüneliyle açılır.
sudo tee /etc/systemd/system/bagaj.service >/dev/null <<UNIT
[Unit]
Description=Bagaj fotograf kontrol on yuzu
After=network.target

[Service]
User=$USER
WorkingDirectory=$DIZIN
ExecStart=$DIZIN/.venv/bin/python app.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable bagaj.service

if ls modeller/clip_sahne.joblib modeller/clip_etiket.joblib modeller/esikler.json >/dev/null 2>&1; then
  sudo systemctl restart bagaj.service; echo "Kurulum tamam, servis çalışıyor."
else
  echo "Kurulum tamam. Şimdi modelleri Mac'ten kopyalayın, sonra: sudo systemctl restart bagaj"
fi
