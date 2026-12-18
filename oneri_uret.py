"""Her fotoğraf için yerel bir CLIP modeliyle etiket ÖNERİSİ üretir (internete veri gönderilmez;
sadece ilk çalıştırmada model dosyası indirilir).

Kullanım:
    .venv/bin/python oneri_uret.py "<etiketleme sayfasında seçeceğiniz klasör>" oneriler.json

Çıkan oneriler.json, etiketleme sayfasındaki "Öneri yükle" düğmesiyle yüklenir.
Öneriler eğitim verisi DEĞİLDİR: etiketleyen kişi onaylayınca (Boşluk tuşu) etikete dönüşür.
"""
import json, sys, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import open_clip
import torch
from PIL import Image, ImageOps

MODEL, AGIRLIK = 'ViT-L-14', 'laion2b_s32b_b82k'
GORSEL = {'.jpg', '.jpeg', '.png', '.webp'}

ISTEMLER = {
    'sahne': {
        'konveyor': [
            'a suitcase on a black rubber belt loader conveyor at the airport',
            'luggage on a narrow inclined conveyor belt with metal side rails outdoors',
            'a suitcase on an aircraft belt loader under daylight',
            'a suitcase on a conveyor belt next to an airplane at night',
        ],
        'ucak_apron': [
            'an airplane parked on the airport apron with a suitcase in front',
            'a suitcase on the tarmac next to an aircraft',
            'the open cargo hold door of an aircraft with baggage',
            'a jet engine of an airplane next to luggage',
        ],
        'terminal_bandi': [
            'a suitcase on a baggage claim carousel inside an airport terminal',
            'luggage on a stainless steel baggage carousel with overlapping slats',
            'passengers waiting at the baggage reclaim belt in the arrivals hall',
        ],
        'ic_mekan': [
            'a suitcase standing on a tiled floor inside an office',
            'a suitcase indoors on a shiny terminal floor',
            'luggage in an office room next to a desk',
            'a suitcase on a white table indoors',
        ],
        'belge': [
            'a scanned paper form document',
            'a photo of a filled-in paper form',
            'a printed report with handwriting',
        ],
        'belirsiz': [
            'an extreme close-up of a damaged suitcase surface',
            'a very dark blurry photo',
            'a close-up of a broken suitcase wheel',
        ],
    },
    'etiket': {
        'bagajla_birlikte': [
            'a whole suitcase with an airline baggage tag attached to its handle',
            'a suitcase on a conveyor with a white baggage tag hanging from it',
            'a baggage tag attached to a suitcase, both the tag and the suitcase clearly visible',
        ],
        'cok_yakin': [
            'an extreme close-up of an airline baggage tag held in a hand',
            'a close-up of a printed baggage tag with a barcode filling the whole frame',
            'a baggage tag photographed very closely, the suitcase is not visible',
        ],
        'okunmuyor': [
            'a torn, crumpled, unreadable baggage tag',
            'a blurry baggage tag that cannot be read',
        ],
        'yok': [
            'a damaged suitcase without any tag or label',
            'a close-up of a crack in a suitcase with no tag',
            'a paper form document',
        ],
    },
}


def main(kok, cikti):
    kok = Path(kok).expanduser().resolve()
    cihaz = 'mps' if torch.backends.mps.is_available() else 'cpu'
    model, _, onisle = open_clip.create_model_and_transforms(MODEL, pretrained=AGIRLIK, device=cihaz)
    tok = open_clip.get_tokenizer(MODEL)
    model.eval()

    metin = {}
    with torch.no_grad():
        for gorev, siniflar in ISTEMLER.items():
            vek = []
            for istemler in siniflar.values():
                e = model.encode_text(tok(istemler).to(cihaz)).float()
                e = e / e.norm(dim=-1, keepdim=True)
                v = e.mean(0)
                vek.append(v / v.norm())
            metin[gorev] = (list(siniflar), torch.stack(vek))

    dosyalar = sorted(p for p in kok.rglob('*') if p.suffix.lower() in GORSEL and not p.name.startswith('.') and '.venv' not in p.parts)
    sonuc = {}
    with torch.no_grad():
        for i in range(0, len(dosyalar), 16):
            parti = dosyalar[i:i + 16]
            ims = []
            for p in parti:
                try:
                    ims.append(onisle(ImageOps.exif_transpose(Image.open(p)).convert('RGB')))
                except Exception:
                    ims.append(None)
            gecerli = [(p, im) for p, im in zip(parti, ims) if im is not None]
            if not gecerli:
                continue
            g = model.encode_image(torch.stack([im for _, im in gecerli]).to(cihaz)).float()
            g = g / g.norm(dim=-1, keepdim=True)
            for gorev, (adlar, T) in metin.items():
                olas = (100 * g @ T.T).softmax(-1).cpu()
                for (p, _), o in zip(gecerli, olas):
                    anahtar = unicodedata.normalize('NFC', f'{kok.name}/{p.relative_to(kok).as_posix()}')
                    j = int(o.argmax())
                    sonuc.setdefault(anahtar, {})[gorev] = adlar[j]
                    sonuc[anahtar][gorev + '_guven'] = round(float(o[j]), 2)
            print(f'\r{min(i + 16, len(dosyalar))}/{len(dosyalar)}', end='', flush=True)
    print()
    Path(cikti).write_text(json.dumps(sonuc, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{len(sonuc)} görsel için öneri yazıldı: {cikti}')
    return sonuc


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
