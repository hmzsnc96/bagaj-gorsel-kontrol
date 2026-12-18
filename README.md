# Hasarlı bagaj görsel kontrolü

Handling firmalarından mail ile gelen hasarlı bagaj fotoğraflarını otomatik kontrol eder ve tek bir Excel üretir.
Her şey yerelde çalışır; hiçbir fotoğraf harici bir servise gönderilmez.

## Kontrol kuralları

| Kural | Açıklama |
|---|---|
| Uçak tarafı | En az bir fotoğraf konveyörde (belt loader) veya uçak/apronda çekilmiş olmalı. Terminal yolcu bagaj bandı, ofis, iç mekân kabul edilmez. |
| Etiket | En az bir fotoğrafta etiket bagaja takılı ve bagajla aynı karede, bagaj tanınabilir şekilde görünmeli. Bagajın tanınmadığı aşırı yakın etiket çekimi yetmez. |
| ESB / SAW istisnası | Uçak tarafı fotoğrafı yoksa tutanakta havayolu yetkilisi kaşesi aranır *(henüz otomatik değil, insana bırakılır)*. |

Model emin değilse dosya **İNSAN BAKSIN** olarak işaretlenir.

## Kurulum

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Model dosyaları (`modeller/`) depoda yoktur (eğitim verisinden üretilir). Ya ekipten alın ya da aşağıdaki eğitimi çalıştırın.

## Günlük kullanım: toplu kontrol

**Web (kurulum yok):** https://hmzsnc96.github.io/bagaj-gorsel-kontrol/ — fotoğrafları/klasörleri sürükleyin, *Kontrol et* → *Excel'i indir*. Model tarayıcıda çalışır (CLIP ViT-B/16, ilk açılışta ~85 MB iner), **fotoğraflar bilgisayardan çıkmaz.** Sınıflandırıcı ağırlıkları `docs/model.json`.

**En kolay yol (Mac):** Fotoğrafları `FOTOĞRAFLAR` klasörüne atın — her hasar dosyası bir alt klasörde (adında dosya no, ör. `DIYVF17548 AHMET YILMAZ`) ya da dosya no fotoğraf adında olacak şekilde. Sonra **`Kontrol Et.command`** dosyasına çift tıklayın; Excel kendiliğinden açılır.

**Tarayıcı ön yüzü:** `.venv/bin/python app.py` → tarayıcıda http://127.0.0.1:8765 açın, mailleri sürükleyin, *Kontrol et* → *Excel'i indir*.

**Komut satırı:**

1. Outlook'ta hasar maillerini seçip bir klasöre sürükleyin (`.msg` / `.eml`).
2. Çalıştırın:
   ```bash
   .venv/bin/python toplu_kontrol.py "<mail klasörü>"
   ```
3. `cikti/<tarih-saat>/kontrol.xlsx` açın:
   - **İNSAN BAKSIN** satırları en üstte ve sarı: `KULLANICI KARARI` sütununu (KABUL/RED) doldurun.
   - KABUL / RED satırları model tarafından doldurulmuştur; `Handling'e mesaj` sütununda yeniden çekim talimatı hazırdır.
   - `Aç` bağlantısı dosyanın fotoğraf klasörünü açar.

Hasar dosyası numarası (ör. `DIYVF17548`) mail konusundan, yoksa ek adından okunur; bulunamazsa satır insana düşer.

## Dosyalar

| Dosya | Görev |
|---|---|
| `app.py` + `arayuz.html` | Sade tarayıcı ön yüzü (yalnızca bu bilgisayardan erişilir) |
| `toplu_kontrol.py` | Mailleri okur, dosya no'ya göre gruplar, kontrol eder, Excel yazar |
| `kontrol_et.py` | Tek dosya kontrolü ve karar kuralları; `--test` ile test setinde ölçüm |
| `clip_egit.py` | **Kullanılan yöntem:** CLIP özellikleri + lojistik regresyon; eşikleri çapraz doğrulamayla seçer |
| `egit.py` | Alternatif: YOLO sınıflandırma eğitimi (testte daha zayıf kaldı) |
| `etiketleme.html` | Tarayıcıda çalışan etiketleme aracı (eğitim verisi üretmek / düzeltmek için) |
| `oneri_uret.py` | Etiketleme için yerel CLIP önerileri üretir |
| `yolo_veri_hazirla.py` | Etiket CSV'sini train/val/test klasör yapısına çevirir |

## Eğitim (yeni veriyle)

1. `etiketleme.html` ile fotoğrafları etiketleyin → **Görsel CSV** indirin (`gorsel_etiketleri.csv`, `bolum` sütunu train/val/test).
2. `.venv/bin/python clip_egit.py` → `modeller/clip_*.joblib` ve `modeller/esikler.json`.
3. `.venv/bin/python kontrol_et.py --test` → dosya bazında başarı.

## İlk sonuçlar (2026-12-18, 225 dosya / 737 fotoğraf)

Test setinde (34 dosya, eğitimde hiç görülmemiş):

| Gerçek | Model: Kabul | Model: Red | İnsan baksın |
|---|---|---|---|
| Kabul (30) | 23 | 0 | 7 |
| Red (4) | 1 | 0 | 3 |

Bilinen eksikler: terminal bagaj bandı örneği yok; red örneği az; ESB/SAW kaşe kuralı otomatik değil.

## KVKK

Fotoğraflar, etiket dosyaları, Excel çıktıları ve modeller `.gitignore` ile depodan hariç tutulur — **bu depoya kişisel veri eklemeyin.**
Çalıştırma kurum içi bir sunucuda yapılmalıdır.

## Lisans notu

`egit.py` Ultralytics YOLO (AGPL-3.0) kullanır. Canlı kullanımda varsayılan yöntem CLIP'tir (`open_clip`, MIT); YOLO kullanılacaksa lisans IT/hukuk onayı gerekir.

## Sunucu (ör. Oracle Cloud Always Free)

> Sunucu kurum dışındaysa KVKK onayı olmadan gerçek yolcu fotoğrafı işlemeyin.

1. Ubuntu sunucuda: `curl -fsSL https://raw.githubusercontent.com/hmzsnc96/bagaj-gorsel-kontrol/main/deploy/sunucu_kurulum.sh | bash`
2. Mac'ten modelleri kopyalayın:
   ```bash
   scp -i <anahtar> modeller/clip_sahne.joblib modeller/clip_etiket.joblib modeller/esikler.json ubuntu@<IP>:~/bagaj/modeller/
   ssh -i <anahtar> ubuntu@<IP> sudo systemctl restart bagaj
   ```
3. Kullanım (SSH tüneli, sunucu internete açılmaz): `ssh -i <anahtar> -L 8765:127.0.0.1:8765 ubuntu@<IP>` → tarayıcıda http://localhost:8765
