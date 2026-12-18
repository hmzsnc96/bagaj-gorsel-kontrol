#!/bin/bash
# Çift tıklayın: FOTOĞRAFLAR klasöründeki fotoğrafları kontrol eder ve Excel'i açar.
cd "$(dirname "$0")" || exit 1
.venv/bin/python toplu_kontrol.py "FOTOĞRAFLAR" 2>&1 | grep -v -i warn
echo
read -n 1 -s -r -p "Kapatmak için bir tuşa basın…"
