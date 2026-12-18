"""Outlook'tan kaydedilen hasar maillerini toplu kontrol eder ve tek bir Excel üretir.

Kullanım:
    1) Outlook'ta mailleri seçip bir klasöre sürükleyin (.msg veya .eml olarak kaydolur).
       Fotoğrafları doğrudan da koyabilirsiniz (dosya adında hasar dosyası no olmalı).
    2) .venv/bin/python toplu_kontrol.py "<mail klasörü>"
    3) cikti/<tarih-saat>/kontrol.xlsx açılır:
       - "İNSAN BAKSIN" satırları en üstte, sarı; "Kullanıcı kararı" sütununu doldurun.
       - KABUL / RED satırları model tarafından doldurulmuştur, isterseniz değiştirin.
       - "Fotoğraflar" sütunundaki bağlantı, o dosyanın fotoğraf klasörünü açar.

Hiçbir veri internete gönderilmez.
"""
import email, re, sys
from datetime import datetime
from email import policy
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

import kontrol_et

ID = re.compile(r'([A-Z]{3}\s?V[A-Z]?\s?\d{5})', re.I)
GORSEL = {'.jpg', '.jpeg', '.png'}
KOK = Path(__file__).resolve().parent


def dosya_no(*metinler):
    for t in metinler:
        m = ID.search(t or '')
        if m:
            return re.sub(r'\s', '', m.group(1)).upper()
    return None


def mailleri_oku(klasor):
    """(dosya_no, gönderen, konu, tarih, [(ek_adı, bayt)], atlanan_ekler) üretir."""
    for p in sorted(Path(klasor).expanduser().iterdir()):
        ext = p.suffix.lower()
        if p.is_dir():
            # Alt klasör = bir hasar dosyası (klasör adında dosya no olmalı)
            fotolar = sorted(f for f in p.rglob('*') if f.is_file() and f.suffix.lower() in GORSEL | {'.pdf'})
            yield p.name, '', p.name, '', [(f.name, f.read_bytes()) for f in fotolar]
        elif ext == '.eml':
            m = email.message_from_bytes(p.read_bytes(), policy=policy.default)
            ekler = [(a.get_filename() or 'ek', a.get_content()) for a in m.iter_attachments()]
            yield p.name, str(m['from'] or ''), str(m['subject'] or ''), str(m['date'] or ''), ekler
        elif ext == '.msg':
            import extract_msg
            m = extract_msg.Message(str(p))
            ekler = [(a.longFilename or a.shortFilename or 'ek', a.data) for a in m.attachments if isinstance(a.data, bytes)]
            yield p.name, str(m.sender or ''), str(m.subject or ''), str(m.date or ''), ekler
            m.close()
        elif ext in GORSEL:
            yield p.name, '', '', '', [(p.name, p.read_bytes())]


def main(klasor):
    klasor = Path(klasor)
    klasor.mkdir(exist_ok=True)
    if not any(p.is_dir() or p.suffix.lower() in GORSEL | {'.msg', '.eml'} for p in klasor.iterdir()):
        print(f'"{klasor.name}" klasörü boş. Fotoğrafları oraya atıp tekrar çalıştırın.'); return
    print('Kontrol ediliyor, lütfen bekleyin…')
    yol, satirlar = isle(klasor, KOK / 'cikti' / datetime.now().strftime('%Y-%m-%d_%H%M%S'))
    say = {k: sum(s[2] == k for s in satirlar) for k in ('KABUL', 'RED', 'INSAN')}
    print(f'{len(satirlar)} dosya: {say["KABUL"]} kabul, {say["RED"]} red, {say["INSAN"]} insan baksın\nExcel: {yol}')
    if sys.platform == 'darwin':                      # Excel'i kendiliğinden aç
        import subprocess; subprocess.run(['open', str(yol)])
    elif sys.platform == 'win32':
        import os; os.startfile(yol)


def isle(klasor, cikti):
    """Klasördeki mailleri/fotoğrafları kontrol eder; (excel_yolu, satırlar) döndürür.
    Satır: (dosya_no, grup_bilgisi, karar, gerekçeler, tahminler)."""
    gruplar = {}
    for kaynak, gonderen, konu, tarih, ekler in mailleri_oku(klasor):
        for ad, veri in ekler:
            no = dosya_no(konu, ad, kaynak) or f'NUMARASIZ - {konu or kaynak}'[:60]
            g = gruplar.setdefault(no, {'gonderen': gonderen, 'konu': konu, 'tarih': tarih, 'fotolar': [], 'atlanan': []})
            if Path(ad).suffix.lower() not in GORSEL:
                g['atlanan'].append(ad); continue
            hedef = cikti / 'fotograflar' / re.sub(r'[^\w\- ]', '_', no) / f'{len(g["fotolar"]) + 1:02d}_{Path(ad).name}'
            hedef.parent.mkdir(parents=True, exist_ok=True)
            hedef.write_bytes(veri)
            g['fotolar'].append(hedef)

    satirlar = []
    for no, g in gruplar.items():
        if not g['fotolar']:
            karar, gerekce, tah = 'INSAN', ['Fotoğraf yok' + (f' (ekler: {", ".join(g["atlanan"])})' if g['atlanan'] else '')], []
        else:
            tah = kontrol_et.tahmin(g['fotolar'])
            karar, gerekce = kontrol_et.karar(tah)
            if no.startswith('NUMARASIZ'):
                karar, gerekce = 'INSAN', ['Hasar dosyası numarası bulunamadı'] + gerekce
            if g['atlanan']:
                gerekce = gerekce + [f'Okunmayan ekler (PDF vb.): {", ".join(g["atlanan"])}']
        satirlar.append((no, g, karar, gerekce, tah))
    sira = {'INSAN': 0, 'RED': 1, 'KABUL': 2}
    satirlar.sort(key=lambda s: (sira[s[2]], s[0]))
    return excel_yaz(cikti, satirlar), satirlar


def excel_yaz(cikti, satirlar):
    wb = Workbook(); ws = wb.active; ws.title = 'Kontrol'
    basliklar = ['Dosya no', 'Gönderen', 'Klasör / mail konusu', 'Mail tarihi', 'Foto sayısı', 'Model kararı',
                 'Model gerekçesi / eksik', 'KULLANICI KARARI', "Handling'e mesaj", 'Not', 'Fotoğraflar']
    ws.append(basliklar)
    for c in ws[1]:
        c.font = Font(bold=True, color='FFFFFF'); c.fill = PatternFill('solid', fgColor='1F2937')
        c.alignment = Alignment(vertical='center', wrap_text=True)
    renk = {'INSAN': 'FFF4CC', 'RED': 'FBE3E1', 'KABUL': 'E3F2E6'}
    ad = {'INSAN': 'İNSAN BAKSIN', 'RED': 'RED', 'KABUL': 'KABUL'}
    for no, g, karar, gerekce, _ in satirlar:
        kullanici = '' if karar == 'INSAN' else karar
        mesaj = ' '.join(gerekce) if karar == 'RED' else ''
        ws.append([no, g['gonderen'], g['konu'], g['tarih'], len(g['fotolar']), ad[karar],
                   '; '.join(gerekce), kullanici, mesaj, '', 'Aç' if g['fotolar'] else ''])
        r = ws.max_row
        for c in ws[r]:
            c.fill = PatternFill('solid', fgColor=renk[karar]); c.alignment = Alignment(vertical='top', wrap_text=True)
        if g['fotolar']:
            link = ws.cell(r, 11); link.hyperlink = g['fotolar'][0].parent.as_uri(); link.font = Font(color='1F4FD1', underline='single')
        if karar == 'INSAN':
            ws.cell(r, 8).fill = PatternFill('solid', fgColor='FFD54F')
    dv = DataValidation(type='list', formula1='"KABUL,RED"', allow_blank=True, showDropDown=False)
    ws.add_data_validation(dv); dv.add(f'H2:H{max(ws.max_row, 2)}')
    for col, w in zip('ABCDEFGHIJK', [16, 26, 36, 20, 9, 15, 60, 18, 60, 25, 11]):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = 'B2'; ws.auto_filter.ref = ws.dimensions

    fs = wb.create_sheet('Fotoğraf detayı')
    fs.append(['Dosya no', 'Fotoğraf', 'Yer (model)', 'Güven', 'Etiket (model)', 'Güven',
               'DOĞRU YER (yanlışsa seçin)', 'DOĞRU ETİKET (yanlışsa seçin)', 'P(uçak tarafı)', 'P(etiket bagajla)', 'Kaynak yol'])
    for c in fs[1]:
        c.font = Font(bold=True); c.alignment = Alignment(wrap_text=True, vertical='center')
    duzeltme = PatternFill('solid', fgColor='E8F0FE')
    for col in ('G', 'H'):
        fs[f'{col}1'].fill = PatternFill('solid', fgColor='1F4FD1'); fs[f'{col}1'].font = Font(bold=True, color='FFFFFF')
    for no, g, _, _, tah in satirlar:
        for f, t in zip(g['fotolar'], tah):
            fs.append([no, f.name, t['sahne'][0], round(t['sahne'][1], 2), t['etiket'][0], round(t['etiket'][1], 2),
                       '', '', round(t.get('p_yer', 0), 3), round(t.get('p_etiket', 0), 3), str(f)])
            r = fs.max_row
            fs.cell(r, 2).hyperlink = f.as_uri(); fs.cell(r, 2).font = Font(color='1F4FD1', underline='single')
            fs.cell(r, 7).fill = duzeltme; fs.cell(r, 8).fill = duzeltme
    son = max(fs.max_row, 2)
    dv_yer = DataValidation(type='list', formula1='"konveyor,ucak_apron,terminal_bandi,ic_mekan,belge,belirsiz"', allow_blank=True)
    dv_etk = DataValidation(type='list', formula1='"bagajla_birlikte,cok_yakin,okunmuyor,yok"', allow_blank=True)
    fs.add_data_validation(dv_yer); dv_yer.add(f'G2:G{son}')
    fs.add_data_validation(dv_etk); dv_etk.add(f'H2:H{son}')
    for col, w in zip('ABCDEFGHIJK', [16, 40, 15, 7, 17, 7, 22, 24, 11, 11, 30]):
        fs.column_dimensions[col].width = w
    fs.column_dimensions['K'].hidden = True                # eğitim için tam yol; kullanıcı görmez
    fs.freeze_panes = 'C2'; fs.auto_filter.ref = fs.dimensions

    ac = wb.create_sheet('Nasıl doldurulur')
    for satir in [
        ['NASIL DOLDURULUR'],
        [''],
        ['1) Kontrol sayfası'],
        ['   • Sarı "İNSAN BAKSIN" satırlarında KULLANICI KARARI sütununu seçin: KABUL veya RED.'],
        ['   • Model yanlış karar verdiyse (ör. KABUL demiş ama RED olmalı) KULLANICI KARARI\'nı değiştirin.'],
        ['   • Not sütununa kısa sebep yazabilirsiniz (ör. "terminal bandı", "etiket başka bagajın").'],
        [''],
        ['2) Fotoğraf detayı sayfası  →  modele öğretmek için'],
        ['   • Sadece modelin YANLIŞ bildiği fotoğraflarda mavi sütunları doldurun; doğruysa boş bırakın.'],
        ['   • DOĞRU YER:    konveyor | ucak_apron | terminal_bandi | ic_mekan | belge | belirsiz (yakın çekim)'],
        ['   • DOĞRU ETİKET: bagajla_birlikte | cok_yakin (bagaj tanınmıyor) | okunmuyor | yok'],
        ['   • Fotoğraf adına tıklayınca fotoğraf açılır.'],
        [''],
        ['3) Doldurduğunuz Excel\'i gönderin; düzeltmeler eğitim verisine eklenir ve model yeniden eğitilir.'],
        ['   Yeni model, sabit test setinde eskisinden iyi değilse devreye alınmaz.'],
        [''],
        ['En değerli düzeltmeler: yanlışlıkla KABUL edilen dosyalar, terminal bandı ve ofis fotoğrafları.'],
    ]:
        ac.append(satir)
    ac['A1'].font = Font(bold=True, size=14); ac.column_dimensions['A'].width = 110
    for r in (3, 8, 14, 17):
        ac.cell(r, 1).font = Font(bold=True)

    oz = wb.create_sheet('Özet', 0)
    oz.append(['', 'Model', 'Kullanıcı kararı sonrası'])
    for i, (k, etiket) in enumerate([('KABUL', 'Kabul'), ('RED', 'Red'), ('İNSAN BAKSIN', 'İnsan baksın / karar bekleyen')], start=2):
        hedef = f'=COUNTIF(Kontrol!H:H,"{k}")' if k != 'İNSAN BAKSIN' else '=COUNTIFS(Kontrol!A:A,"<>",Kontrol!H:H,"")'
        oz.append([etiket, f'=COUNTIF(Kontrol!F:F,"{k}")', hedef])
    for c in oz[1]:
        c.font = Font(bold=True)
    oz.column_dimensions['A'].width = 30; oz.column_dimensions['C'].width = 26

    yol = cikti / 'kontrol.xlsx'; yol.parent.mkdir(parents=True, exist_ok=True); wb.save(yol)
    return yol


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else KOK / 'FOTOĞRAFLAR')
