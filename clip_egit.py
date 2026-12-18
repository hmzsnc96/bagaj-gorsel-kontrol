"""CLIP özellikleri + basit sınıflandırıcı (yerel). YOLO'ya alternatif; az veriyle daha iyi genelleme beklenir.

Kullanım:  .venv/bin/python clip_egit.py
Sonuç:     modeller/clip_sahne.joblib, modeller/clip_etiket.joblib ve test raporu.
"""
import csv
from collections import Counter
from pathlib import Path

import joblib, numpy as np, open_clip, torch
from PIL import Image, ImageOps
from sklearn.linear_model import LogisticRegression

KOK = Path(__file__).resolve().parent
MODEL, AGIRLIK = 'ViT-L-14', 'laion2b_s32b_b82k'
BIRLESTIR = {'etiket': {'cok_yakin': 'yetersiz', 'okunmuyor': 'yetersiz'}}
YER_OK = {'konveyor', 'ucak_apron'}
CIHAZ = 'mps' if torch.backends.mps.is_available() else 'cpu'

_clip = None
def clip():
    global _clip
    if _clip is None:
        m, _, on = open_clip.create_model_and_transforms(MODEL, pretrained=AGIRLIK, device=CIHAZ)
        _clip = (m.eval(), on)
    return _clip


@torch.no_grad()
def ozellik(yollar):
    m, on = clip(); out = []
    for i in range(0, len(yollar), 16):
        x = torch.stack([on(ImageOps.exif_transpose(Image.open(p)).convert('RGB')) for p in yollar[i:i + 16]]).to(CIHAZ)
        e = m.encode_image(x).float(); out.append((e / e.norm(dim=-1, keepdim=True)).cpu().numpy())
    return np.concatenate(out)


def main():
    rows = [r for r in csv.DictReader(open(KOK / 'gorsel_etiketleri.csv', encoding='utf-8-sig'), delimiter=';')
            if Path(r['gorsel_yolu']).suffix.lower() in {'.jpg', '.jpeg', '.png'} and (KOK / r['gorsel_yolu']).exists()]
    X = ozellik([KOK / r['gorsel_yolu'] for r in rows])
    bol = np.array([r['bolum'] for r in rows])
    for gorev in ('sahne', 'etiket'):
        y = np.array([BIRLESTIR.get(gorev, {}).get(r[gorev], r[gorev]) for r in rows])
        tr = np.isin(bol, ['train', 'val'])           # CLIP'te ayar az; val'i de eğitime katıyoruz
        clf = LogisticRegression(C=2.0, max_iter=3000, class_weight='balanced').fit(X[tr], y[tr])
        te = bol == 'test'; p = clf.predict(X[te])
        print(f'\n{gorev.upper()}  test doğruluk: {np.mean(p == y[te]):.1%}  (n={te.sum()})')
        if gorev == 'sahne':
            a, b = np.isin(y[te], list(YER_OK)), np.isin(p, list(YER_OK))
            print(f'  "uçak tarafı mı?" doğruluk: {np.mean(a == b):.1%}   değilken evet: {np.sum(~a & b)}   iken hayır: {np.sum(a & ~b)}')
        cm = Counter(zip(y[te], p))
        for (g, t), n in sorted(cm.items()):
            if g != t: print(f'  hata: {g:16} → {t:16} {n}')
        joblib.dump(clf, KOK / 'modeller' / f'clip_{gorev}.joblib')
    esik_sec(rows, X, bol)


def skorlar(clf_s, clf_e, X):
    """Fotoğraf başına P(uçak tarafı) ve P(etiket bagajla birlikte)."""
    Ps, Pe = clf_s.predict_proba(X), clf_e.predict_proba(X)
    s = Ps[:, [list(clf_s.classes_).index(c) for c in YER_OK]].sum(1)
    e = Pe[:, list(clf_e.classes_).index('bagajla_birlikte')]
    return s, e


def dosya_skor(rows, s, e, maske):
    d = {}
    for r, a, b, m in zip(rows, s, e, maske):
        if m:
            x = d.setdefault(r['dosya_no'], [r['grup'], 0.0, 0.0]); x[1] = max(x[1], a); x[2] = max(x[2], b)
    return list(d.values())


def karar(yer, etk, alt, ust):
    if min(yer, etk) < alt: return 'RED'
    if min(yer, etk) >= ust: return 'KABUL'
    return 'INSAN'


def esik_sec(rows, X, bol):
    """train+val'de dosya bazında 5 katlı çapraz doğrulama → eşik seçimi; sonra test'te ölçüm."""
    import json
    from sklearn.model_selection import GroupKFold
    ys = np.array([r['sahne'] for r in rows]); ye = np.array([BIRLESTIR['etiket'].get(r['etiket'], r['etiket']) for r in rows])
    grp = np.array([r['dosya_no'] for r in rows]); tr = np.isin(bol, ['train', 'val'])
    s_oof, e_oof = np.zeros(len(rows)), np.zeros(len(rows))
    idx = np.where(tr)[0]
    for a, b in GroupKFold(5).split(idx, groups=grp[idx]):
        A, B = idx[a], idx[b]
        cs = LogisticRegression(C=2.0, max_iter=3000, class_weight='balanced').fit(X[A], ys[A])
        ce = LogisticRegression(C=2.0, max_iter=3000, class_weight='balanced').fit(X[A], ye[A])
        s_oof[B], e_oof[B] = skorlar(cs, ce, X[B])
    D = dosya_skor(rows, s_oof, e_oof, tr)
    en_iyi = None
    for alt in np.arange(0.05, 0.6, 0.05):
        for ust in np.arange(alt, 0.96, 0.05):
            k = [(g, karar(y, e, alt, ust)) for g, y, e in D]
            yanlis_kabul = sum(g == 'RED' and x == 'KABUL' for g, x in k)
            yanlis_red = sum(g == 'KABUL' and x == 'RED' for g, x in k)
            insan = sum(x == 'INSAN' for _, x in k)
            maliyet = 10 * yanlis_kabul + 3 * yanlis_red + insan     # yanlış kabul en pahalı hata
            if en_iyi is None or maliyet < en_iyi[0]:
                en_iyi = (maliyet, round(float(alt), 2), round(float(ust), 2))
    _, alt, ust = en_iyi
    json.dump({'alt': alt, 'ust': ust}, open(KOK / 'modeller' / 'esikler.json', 'w'))
    print(f'\nSeçilen eşikler (çapraz doğrulama): RED < {alt} ≤ İNSAN < {ust} ≤ KABUL')
    cs, ce = joblib.load(KOK / 'modeller' / 'clip_sahne.joblib'), joblib.load(KOK / 'modeller' / 'clip_etiket.joblib')
    s, e = skorlar(cs, ce, X)
    for ad, m in (('çapraz doğrulama (train+val)', None), ('TEST', bol == 'test')):
        D2 = D if m is None else dosya_skor(rows, s, e, m)
        c = Counter((g, karar(y, x, alt, ust)) for g, y, x in D2)
        print(f'{ad:30} ' + ' | '.join(f'{g}: ' + ' '.join(f'{k}={c[(g, k)]}' for k in ('KABUL', 'RED', 'INSAN')) for g in ('KABUL', 'RED')))


if __name__ == '__main__':
    main()
