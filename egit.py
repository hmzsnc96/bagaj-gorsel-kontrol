"""Sahne ve etiket sınıflandırma modellerini eğitir (yerel, internete veri gitmez;
ilk çalıştırmada sadece önceden eğitilmiş YOLO ağırlığı indirilir).

Kullanım:  .venv/bin/python egit.py            (ikisini de eğitir)
           .venv/bin/python egit.py sahne      (sadece biri)
Sonuç:     modeller/<gorev>/weights/best.pt
"""
import sys
from pathlib import Path

import torch
from ultralytics import YOLO

KOK = Path(__file__).resolve().parent
CIHAZ = 'mps' if torch.backends.mps.is_available() else 'cpu'

for gorev in (sys.argv[1:] or ['sahne', 'etiket']):
    model = YOLO('yolo11s-cls.pt')
    model.train(data=str(KOK / 'yolo_veri' / gorev), epochs=40, imgsz=384, batch=32,
                device=CIHAZ, project=str(KOK / 'modeller'), name=gorev, exist_ok=True,
                patience=12, seed=0, plots=True, verbose=False)
    sonuc = YOLO(KOK / 'modeller' / gorev / 'weights' / 'best.pt').val(
        data=str(KOK / 'yolo_veri' / gorev), split='test', imgsz=384, device=CIHAZ,
        project=str(KOK / 'modeller'), name=f'{gorev}_test', exist_ok=True)
    print(f'\n=== {gorev}: test top-1 doğruluk = {sonuc.top1:.3f} ===\n')
