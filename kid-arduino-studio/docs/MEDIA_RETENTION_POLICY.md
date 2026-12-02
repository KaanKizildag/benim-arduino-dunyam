# Kid Arduino Studio — KVKK Veli Rızası, Medya Güvenliği ve Silme Politikası

## 1. Veri Minimizasyonu ve Amaç
- Öğrencilerden e-posta, telefon numarası, ev adresi veya T.C. kimlik numarası **toplanmaz** (`users` tablosunda veritabanı seviyesinde `ck_users_student_no_email` kısıtı mevcuttur).
- Fotoğraf ve video içerikleri yalnızca öğrencinin hazırladığı Arduino devresinin eğitim amaçlı belgelenmesi ve velisiyle paylaşılması amacıyla yüklenebilir.

## 2. Açık Rıza ve Erişim Kontrolü
1. **Ön Koşul:** Eşleşmiş veli (`parent_students`) açık rıza metnini onaylamadan (`consents.is_active = true`) hiçbir öğretmen veya kurum yöneticisi o öğrenciye ait projeye medya yükleyemez (`HTTP 403`).
2. **Kayıt Altına Alınan Rıza Bilgileri:** Rıza metni, versiyonu (`kvkk-v1.0`), onay tarihi (`accepted_at`), geri çekme tarihi (`revoked_at`) ve istemci IP adresi (`ip_address`) hem `consents` hem de `audit_log` tablosunda saklanır.
3. **Erişim Yetkisi Olanlar:** Yalnızca öğrencinin atandığı sınıfın öğretmen(ler)i, ilgili kurumun müdürü/müdür yardımcısı ve eşleşmiş velisi medyayı görüntüleyebilir. `super_admin` ve diğer öğrenciler medya içeriklerine erişemez (`HTTP 403`). Başka kurum kullanıcılarına varlık sızdırmamak adına `HTTP 404` dönülür.
4. **Herkese Açık Link Yasağı:** Medya dosyaları web kök dizini dışında (`MEDIA_STORAGE_DIR`), rastgele UUID adlarıyla saklanır ve yalnızca oturum + rol + aktif rıza kontrolü yapan `/api/media/{media_id}/stream` uç noktası üzerinden sunulur.

## 3. Teknik Güvenlik Önlemleri
- **Gerçek MIME (Magic-Byte) Doğrulaması:** Yalnızca dosya imzası doğrulanmış `image/jpeg`, `image/png` (maks. 10 MB) ve `video/mp4`, `video/webm` (maks. 50 MB) kabul edilir.
- **EXIF ve Konum (GPS) Temizliği:** Yüklenen tüm görseller sunucuda Pillow ile piksel düzeyinde yeniden kodlanarak GPS koordinatları, cihaz bilgisi ve tüm EXIF meta verilerinden arındırılır.

## 4. Rıza Geri Çekme ve Silme Politikası
- **Anında Erişim Kapatma:** Veli rızasını geri çektiği anda (`POST /api/parent/consents/{student_id}/revoke`), `consents.is_active = false` olur ve öğrenciye ait mevcut tüm medya kayıtlarına erişim **saniyesinde** (`HTTP 403`) kapatılır.
- **Saklama ve İmha Süresi:**
  - Rızası geri çekilen medyalar erişime kapalı karantina durumunda **en fazla 7 gün** tutulur (hatalı tıklama durumlarında velinin yeniden onay verebilmesi için); 7. gün sonunda fiziksel dosyalar diskten kalıcı olarak silinir ve `media.is_deleted = true` olarak işaretlenir.
  - Eğitim-öğretim yılı sonunda veya öğrencinin kurumdan ayrılması halinde, kuruma ait medya dosyaları en geç **30 gün** içerisinde kalıcı olarak imha edilir.
