# 🤖 Benim Arduino Dünyam — KidArduino Studio
### Çocuklar İçin Yapay Zeka Destekli Görsel Arduino Stüdyosu

8-14 yaş arası çocuklar için web tabanlı bir Arduino stüdyosu. Çocuk ne yapmak istediğini Türkçe yazar (*"Odam kararınca gece lambam yansın"*). Yapay zeka, çocuğun elindeki parçalara göre devreyi ve Arduino kodunu tasarlar. Uygulama kabloların breadboard'a nasıl takılacağını adım adım gösterir, kodun mantığını akış diyagramıyla anlatır ve kodu Arduino Uno'ya yükler.

Kaynak kodlar `kid-arduino-studio/` klasöründedir. Ayrıntılı mimari, kurulum ve kullanım için [kid-arduino-studio/README.md](kid-arduino-studio/README.md), Docker için [kid-arduino-studio/README.Docker.md](kid-arduino-studio/README.Docker.md) dosyalarına bakın.

---

## ⚡ 4 Adımda Mucit Serüveni

### 💭 1. Hayal Et
Hayalindeki projeyi yaz ya da **💡 Fikirler** atölyesinden elindeki malzemelere uygun bir proje seç. **Devreyi ve Kodu Tasarla!** butonuna basınca yapay zekanın yanıtı canlı akar ve bulunan parçalar anında ekrana gelir.

![1. Hayal Et ekranı](kid-arduino-studio/docs/screenshots/01-hayal-et.png)

### 🔌 2. Devreyi Kur
Arduino Uno ve breadboard üzerinde kablolar tek tek gösterilir: hangi renk kablo, nereden çıkıp nereye takılacak ve ne işe yarıyor. **Sonraki Kablo** ile adım adım ilerlenir. Üstteki şerit kablolama, akış diyagramı ve kodun birbiriyle uyumlu olduğunu doğrular. **✨ Projeyi Geliştir** ile mevcut projeye yeni istek eklenebilir (ör. "sarı ikaz lambası ekle").

![2. Devreyi Kur ekranı](kid-arduino-studio/docs/screenshots/02-devreyi-kur.png)

### 🧠 3. Nasıl Çalışacak?
Arduino kodundan türetilen akış diyagramı; başlangıç, sensör okuma, karar (Evet/Hayır), eylem ve döngü adımlarını, her adımda kullanılan parça ve pinlerle birlikte gösterir. Meraklılar **</> Perde Arkasındaki Kodu Gör** ile C++ kodunu inceleyebilir.

![3. Nasıl Çalışacak? ekranı](kid-arduino-studio/docs/screenshots/03-nasil-calisacak.png)

### 🚀 4. Çalıştır
**Devreyi Kurdum, Çalıştır!** kodu derleyip Arduino Uno'ya yükler. Karttan gelen veriler Serial Monitor'de akar ve sayılar otomatik olarak canlı göstergeye ve grafiğe dönüşür. Kart takılı değilken de seri monitöre test satırı yazarak (ör. `LDR Degeri: 420`) ya da kaydırıcıyla sensörü deneyebilirsin. Aşağıdaki görüntü bu şekilde, kart takılı değilken alınmıştır.

![4. Çalıştır ekranı](kid-arduino-studio/docs/screenshots/04-calistir.png)

---

## 🧰 Diğer Ekranlar

| 📂 Projelerim | 💡 Proje Fikirleri Atölyesi |
|---|---|
| ![Projelerim](kid-arduino-studio/docs/screenshots/05-projelerim.png) | ![Proje Fikirleri](kid-arduino-studio/docs/screenshots/06-fikirler.png) |
| Kaydedilen projeler; tek tıkla devreye ya da akışa dönülür. | Çantadaki parçalara göre "Hemen Yap" / "1 Parça Eksik" diye ayrılan fikirler. |
| **🧰 Malzeme Çantam** | **🤖 AI Paneli** |
| ![Malzeme Çantam](kid-arduino-studio/docs/screenshots/07-cantam.png) | ![AI Paneli](kid-arduino-studio/docs/screenshots/08-ai-modeli.png) |
| Çocuğun elindeki parçalar; yapay zeka devreyi bunlara göre tasarlar. | Yerel (Ollama) ya da bulut (Gemini, OpenAI, Claude) model seçimi ve API anahtarları. |

---

## ✨ Öne Çıkanlar

- **Yerel ve bulut yapay zeka:** LiteLLM ile Ollama, Google Gemini, OpenAI ve Anthropic Claude modelleri.
- **Çocuk güvenliği filtresi:** Tehlikeli (patlayıcı, silah, elektroşok vb.) ya da Arduino ile ilgisiz istekler yapay zekaya gitmeden reddedilir ve çocuğa uygun proje önerileri gösterilir.
- **Doğrulanmış devreler:** Yapay zekanın çıktısı devre ve kod uyumu, kısa devre ve pin kontrollerinden geçer. Eksik dirençler otomatik eklenir.
- **Tarayıcıdan karta yükleme:** Kod sunucuda `arduino-cli` ile derlenir. Sunucu kartı göremiyorsa (ör. Docker) Chrome/Edge, **Web Serial** ile kartı doğrudan programlar.
- **Eksik kütüphaneler otomatik kurulur:** Derleme hatasında eksik bulunan Arduino kütüphaneleri `arduino-cli` ile kurulup derleme yeniden denenir.
- **Çocuk modu / Admin modu:** Sol üstteki avatara (👦 / 👑) tıklanarak geçilir. Admin modunda yapay zeka istek/yanıt logları görülebilir.

---

## 🚀 Hızlı Başlatma

### Seçenek A: Yerelde Geliştirme (Önerilen)

```bash
# 1. Backend (Terminal 1)
cd kid-arduino-studio/backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1    # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # Linux/macOS: cp .env.example .env
python -m uvicorn main:app --port 8001 --reload

# 2. Frontend (Terminal 2)
cd kid-arduino-studio/frontend
npm install
npm run dev
```

Tarayıcınızda açın: **`http://localhost:5173`**

### Seçenek B: Docker ile Çalıştırma

```bash
cd kid-arduino-studio
docker compose up -d --build
```

İlk çalıştırmadan önceki küçük hazırlık için [README.Docker.md](kid-arduino-studio/README.Docker.md) dosyasına bakın.

> ⚠️ Docker ve yerel geliştirme modunu aynı anda çalıştırmayın; ikisi de 5173 ve 8001 portlarını kullanır.

> 💡 Proje üretmek için bir yapay zeka modeli gerekir: bilgisayarınızda Ollama ya da `backend/.env` içinde bir bulut API anahtarı (ör. `GEMINI_API_KEY`). Kodu karta yüklemek için backend'in çalıştığı makinede `arduino-cli` ve `arduino:avr` çekirdeği kurulu olmalıdır. Ayrıntılar [kid-arduino-studio/README.md](kid-arduino-studio/README.md) dosyasında.

---

## 📚 Dokümantasyon

- [kid-arduino-studio/README.md](kid-arduino-studio/README.md): kurulum, yapay zeka seçenekleri, doğrulama katmanları, testler ve dizin yapısı
- [kid-arduino-studio/README.Docker.md](kid-arduino-studio/README.Docker.md): Docker ile çalıştırma
- [kid-arduino-studio/AGENTS.md](kid-arduino-studio/AGENTS.md): geliştiriciler ve yapay zeka ajanları için mimari ve kod kuralları
- [kid-arduino-studio/docs/DESIGN_SYSTEM.md](kid-arduino-studio/docs/DESIGN_SYSTEM.md): arayüz tasarım sistemi
