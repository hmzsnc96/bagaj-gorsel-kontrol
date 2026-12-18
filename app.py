"""Toplu kontrol için tarayıcı ön yüzü (yerel).

Çalıştırma:  .venv/bin/python app.py      →  tarayıcıda http://127.0.0.1:8765
Mailler (.msg/.eml) veya fotoğraflar sürüklenir, kontrol edilir, Excel indirilir.
Sunucu yalnızca bu bilgisayardan erişilebilir (127.0.0.1); hiçbir veri dışarı gönderilmez.
"""
import re
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory

import toplu_kontrol

KOK = Path(__file__).resolve().parent
CIKTI = KOK / 'cikti'
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 1024 * 1024 * 1024   # 1 GB
KABUL_EDILEN = {'.msg', '.eml', '.jpg', '.jpeg', '.png', '.pdf'}
TS = re.compile(r'^\d{4}-\d{2}-\d{2}_\d{6}$')


@app.get('/')
def sayfa():
    return send_from_directory(KOK, 'arayuz.html')


@app.post('/kontrol')
def kontrol():
    dosyalar = request.files.getlist('dosyalar')
    if not dosyalar:
        return jsonify(hata='Dosya seçilmedi.'), 400
    ts = datetime.now().strftime('%Y-%m-%d_%H%M%S')
    cikti = CIKTI / ts
    gelen = cikti / 'gelen'
    gelen.mkdir(parents=True)
    atlanan = []
    for i, f in enumerate(dosyalar):
        ad = Path(f.filename or f'dosya{i}').name
        if Path(ad).suffix.lower() not in KABUL_EDILEN:
            atlanan.append(ad); continue
        f.save(gelen / f'{i:04d}_{re.sub(r"[^\w.\- ()]", "_", ad)}')
    yol, satirlar = toplu_kontrol.isle(gelen, cikti)
    sonuc = []
    for no, g, karar, gerekce, _ in satirlar:
        sonuc.append({
            'no': no, 'gonderen': g['gonderen'], 'konu': g['konu'], 'karar': karar,
            'gerekce': gerekce, 'foto_sayisi': len(g['fotolar']),
            'fotolar': [f'/foto/{ts}/{p.relative_to(cikti).as_posix()}' for p in g['fotolar'][:5]],
        })
    ozet = {k: sum(s['karar'] == k for s in sonuc) for k in ('KABUL', 'RED', 'INSAN')}
    return jsonify(id=ts, ozet=ozet, satirlar=sonuc, atlanan=atlanan, excel=f'/indir/{ts}')


@app.get('/foto/<ts>/<path:yol>')
def foto(ts, yol):
    if not TS.match(ts):
        abort(404)
    return send_from_directory(CIKTI / ts, yol)


@app.get('/indir/<ts>')
def indir(ts):
    if not TS.match(ts):
        abort(404)
    return send_from_directory(CIKTI / ts, 'kontrol.xlsx', as_attachment=True, download_name=f'bagaj_kontrol_{ts}.xlsx')


if __name__ == '__main__':
    print('Tarayıcıda açın: http://127.0.0.1:8765')
    app.run(host='127.0.0.1', port=8765, debug=False)
