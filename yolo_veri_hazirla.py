"""Etiketleme sayfasının 'Görsel CSV' çıktısını YOLO sınıflandırma klasör yapısına çevirir.

Kullanım:
    python3 yolo_veri_hazirla.py gorsel_etiketleri.csv <seçilen klasörün bulunduğu üst klasör> <çıktı klasörü>

Örnek:
    python3 yolo_veri_hazirla.py ~/Downloads/gorsel_etiketleri.csv "~/Downloads/GÖRSEL ÖRNEKLERİ" ~/yolo_veri

Çıktı (iki ayrı model için):
    <çıktı>/sahne/train/konveyor/...      <çıktı>/sahne/val/...
    <çıktı>/etiket/train/bagajla_birlikte/...  <çıktı>/etiket/val/...

CSV'de "bolum" sütunu (train/val/test) varsa ona uyulur; yoksa ayırma otomatik yapılır.
Aynı dosyanın (dosya_no) görselleri hep aynı tarafa düşer; böylece
model, test edildiği dosyanın bir fotoğrafını eğitimde görmüş olmaz.
Eğitim:  yolo classify train data=<çıktı>/sahne model=yolo11n-cls.pt epochs=50 imgsz=320
"""
import csv, hashlib, shutil, sys, unicodedata
from collections import Counter
from pathlib import Path

GORSEL = {'.jpg', '.jpeg', '.png', '.webp'}   # PDF ve HEIC atlanır
# Az örnekli sınıflar birleştirilir: "okunmuyor" (4 görsel) ile "cok_yakin" aynı sonucu doğurur
# (etiket bagajla birlikte kullanılabilir değil), eğitimde tek sınıf olarak öğrenilir.
BIRLESTIR = {'etiket': {'cok_yakin': 'yetersiz', 'okunmuyor': 'yetersiz'}}


def main(csv_yolu, kok, cikti, val_orani=0.2):
    kok, cikti = Path(kok).expanduser(), Path(cikti).expanduser()
    sayac, atlanan = Counter(), Counter()
    with open(Path(csv_yolu).expanduser(), encoding='utf-8-sig', newline='') as fh:
        for r in csv.DictReader(fh, delimiter=';'):
            kaynak = kok / unicodedata.normalize('NFC', r['gorsel_yolu'])
            if not kaynak.exists():
                kaynak = kok / unicodedata.normalize('NFD', r['gorsel_yolu'])
            if kaynak.suffix.lower() not in GORSEL:
                atlanan['pdf/heic'] += 1; continue
            if not kaynak.exists():
                atlanan['bulunamadı'] += 1; continue
            bolum = (r.get('bolum') or '').strip() or \
                ('val' if int(hashlib.md5(r['dosya_no'].encode()).hexdigest(), 16) % 100 < val_orani * 100 else 'train')
            ad = hashlib.md5(r['gorsel_yolu'].encode()).hexdigest()[:12] + kaynak.suffix.lower()
            for gorev in ('sahne', 'etiket'):
                sinif = r[gorev].strip()
                sinif = BIRLESTIR.get(gorev, {}).get(sinif, sinif)
                if not sinif:
                    atlanan[f'{gorev} boş'] += 1; continue
                hedef = cikti / gorev / bolum / sinif
                hedef.mkdir(parents=True, exist_ok=True)
                shutil.copy2(kaynak, hedef / ad)
                sayac[(gorev, bolum, sinif)] += 1
    for gorev in ('sahne', 'etiket'):
        print(f'\n{gorev.upper()}')
        for (g, b, s), n in sorted(sayac.items()):
            if g == gorev:
                print(f'  {b:5} {s:20} {n}')
    if atlanan:
        print('\nAtlanan:', dict(atlanan))


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
