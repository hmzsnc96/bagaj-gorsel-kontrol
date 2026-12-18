"""Bir hasar dosyasının fotoğraflarını kontrol eder: KABUL / RED / INSAN (insan baksın) + kullanıcıya mesaj.

Kullanım:
    .venv/bin/python kontrol_et.py <foto1> <foto2> ...          # tek dosyayı kontrol et
    .venv/bin/python kontrol_et.py --test                        # test setinde dosya bazında başarıyı ölç

Kurallar (uzman, 2026-12-18):
  * En az bir fotoğraf konveyörde (belt loader) veya uçak/apronda çekilmiş olmalı.
  * En az bir fotoğrafta etiket, bagajla aynı karede ve bagaj tanınabilir şekilde görünmeli.
  * Model emin değilse (güven < ESIK) karar insana bırakılır.
"""
import csv, sys
from collections import defaultdict
from pathlib import Path

import torch
from ultralytics import YOLO

KOK = Path(__file__).resolve().parent
CIHAZ = 'mps' if torch.backends.mps.is_available() else 'cpu'
ESIK = 0.70          # bu güvenin altındaki "olumlu" tahminler kesin sayılmaz
YER_OK = {'konveyor', 'ucak_apron'}

YONTEM = 'clip'     # 'clip' (CLIP özellikleri + sınıflandırıcı, testte daha iyi) veya 'yolo'

_modeller = {}
def model(gorev):
    if gorev not in _modeller:
        if YONTEM == 'clip':
            import joblib
            _modeller[gorev] = joblib.load(KOK / 'modeller' / f'clip_{gorev}.joblib')
        else:
            _modeller[gorev] = YOLO(KOK / 'modeller' / gorev / 'weights' / 'best.pt')
    return _modeller[gorev]


def tahmin(fotolar):
    """Her fotoğraf için {sahne: (sınıf, güven), etiket: (sınıf, güven)}."""
    out = [{} for _ in fotolar]
    if YONTEM == 'clip':
        from clip_egit import ozellik
        X = ozellik(list(fotolar))
        for gorev in ('sahne', 'etiket'):
            clf = model(gorev); P = clf.predict_proba(X)
            for i, p in enumerate(P):
                out[i][gorev] = (clf.classes_[p.argmax()], float(p.max()))
                c = list(clf.classes_)
                if gorev == 'sahne':
                    out[i]['p_yer'] = float(sum(p[c.index(k)] for k in YER_OK))
                else:
                    out[i]['p_etiket'] = float(p[c.index('bagajla_birlikte')])
        return out
    for gorev in ('sahne', 'etiket'):
        for i, r in enumerate(model(gorev).predict([str(f) for f in fotolar], imgsz=384, device=CIHAZ, verbose=False)):
            out[i][gorev] = (r.names[r.probs.top1], float(r.probs.top1conf))
    return out


def karar(tahminler):
    if 'p_yer' in tahminler[0]:
        return karar_olasilik(tahminler)
    yer =[g for t in tahminler for s, g in [t['sahne']] if s in YER_OK]
    etk = [g for t in tahminler for s, g in [t['etiket']] if s == 'bagajla_birlikte']
    mesaj, belirsiz = [], []
    if not yer:
        mesaj.append('Uçak tarafında (konveyör/apron) çekilmiş fotoğraf yok. Bagajı konveyör üzerinde çekip tekrar gönderin.')
    elif max(yer) < ESIK:
        belirsiz.append('uçak tarafı fotoğrafından emin değil')
    if not etk:
        if any(t['etiket'][0] == 'yetersiz' for t in tahminler):
            mesaj.append('Etiket çok yakından çekilmiş veya okunmuyor; hangi bagaja ait olduğu anlaşılmıyor. Etiketi bagaja takılıyken, bagajla aynı karede çekin.')
        else:
            mesaj.append('Hiçbir fotoğrafta bagaj etiketi görünmüyor. Etiketi bagajla aynı karede çekin.')
    elif max(etk) < ESIK:
        belirsiz.append('etiket fotoğrafından emin değil')
    if mesaj:
        return 'RED', mesaj
    if belirsiz:
        return 'INSAN', belirsiz
    return 'KABUL', []


def karar_olasilik(tahminler):
    """Dosyadaki en iyi fotoğrafın olasılığına bakar; eşikler çapraz doğrulamayla seçildi (modeller/esikler.json)."""
    import json
    e = json.load(open(KOK / 'modeller' / 'esikler.json'))
    yer = max(t['p_yer'] for t in tahminler)
    etk = max(t['p_etiket'] for t in tahminler)
    mesaj = []
    if yer < e['alt']:
        mesaj.append('Uçak tarafında (konveyör/apron) çekilmiş fotoğraf yok. Bagajı konveyör üzerinde çekip tekrar gönderin.')
    if etk < e['alt']:
        if any(t['etiket'][0] == 'yetersiz' for t in tahminler):
            mesaj.append('Etiket çok yakından çekilmiş veya okunmuyor; hangi bagaja ait olduğu anlaşılmıyor. Etiketi bagaja takılıyken, bagajla aynı karede çekin.')
        else:
            mesaj.append('Hiçbir fotoğrafta bagaj etiketi görünmüyor. Etiketi bagajla aynı karede çekin.')
    if mesaj:
        return 'RED', mesaj
    if min(yer, etk) < e['ust']:
        neden = []
        if yer < e['ust']: neden.append(f'uçak tarafı fotoğrafından emin değil (%{yer*100:.0f})')
        if etk < e['ust']: neden.append(f'etiket+bagaj fotoğrafından emin değil (%{etk*100:.0f})')
        return 'INSAN', neden
    return 'KABUL', []


def test():
    dosyalar = defaultdict(list)
    with open(KOK / 'gorsel_etiketleri.csv', encoding='utf-8-sig') as fh:
        for r in csv.DictReader(fh, delimiter=';'):
            p = KOK / r['gorsel_yolu']
            if r['bolum'] == 'test' and p.suffix.lower() in {'.jpg', '.jpeg', '.png'} and p.exists():
                dosyalar[(r['dosya_no'], r['grup'])].append(p)
    tablo = defaultdict(int)
    for (no, grup), fotolar in sorted(dosyalar.items()):
        k, m = karar(tahmin(fotolar))
        tablo[(grup, k)] += 1
        if (grup == 'KABUL' and k == 'RED') or (grup == 'RED' and k == 'KABUL'):
            print(f'  YANLIŞ  {no:22} gerçek={grup:5} model={k:5}  {"; ".join(m)}')
    print('\nDosya bazında (gerçek → model):')
    for g in ('KABUL', 'RED'):
        print(f'  {g:5}: ' + '  '.join(f'{k}={tablo[(g, k)]}' for k in ('KABUL', 'RED', 'INSAN')))


if __name__ == '__main__':
    if sys.argv[1:] == ['--test']:
        test()
    elif sys.argv[1:]:
        fotolar = [Path(a) for a in sys.argv[1:]]
        tah = tahmin(fotolar)
        for f, t in zip(fotolar, tah):
            print(f'{f.name:40} sahne={t["sahne"][0]}({t["sahne"][1]:.2f})  etiket={t["etiket"][0]}({t["etiket"][1]:.2f})')
        k, m = karar(tah)
        print(f'\nKARAR: {k}' + ''.join(f'\n  • {x}' for x in m))
    else:
        sys.exit(__doc__)
