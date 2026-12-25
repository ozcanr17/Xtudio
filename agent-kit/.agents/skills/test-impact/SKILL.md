---
name: test-impact
description: Değişikliğin etkisine göre hızlı ve yeterli testleri seç. Önceki kanıtı ne zaman kullanacağını ve tam regresyona ne zaman geçeceğini belirle.
---

# Etkiye göre test seç

Kullanıcının göreceği sonucu izleyerek değişen katmandan en yakın tüketiciye git. Beklenen sonucu mevcut kodun ürettiği değerden bağımsız tanımla.

| Etki | Önce dene | Genişletme nedeni |
|---|---|---|
| Metin veya belge | Değişen örnek, bağlantı, çeviri ve gerekiyorsa ekrandaki yerleşim | Kurulum adımı değiştiyse temiz ortamda o adım |
| Tek işlev | Hatayı yakalayan davranış ve benzer geçerli örnek | Yardımcı başka tüketicilerin anlamını değiştiriyorsa onlar da |
| Görünüm veya odak | Gerçek giriş yöntemi ve en riskli ekran durumu | Ortak bileşense başka bir kullanım yeri |
| Kalıcı veri veya arayüz sözleşmesi | Eski girdi, yeni çıktı, tüketicide yeniden açma | Etkilenen üreticiler, sürümler ve geri dönüş yolu |
| Eşzamanlılık | Yanıtları ters sırada bitir, iptali sına | Paylaşılan durum ve diğer tüketiciler |
| Geniş kapsam veya yayın | Kritik kullanıcı yolu ve proje kontrolleri | Etki bilinmiyorsa ya da yayın gerektiriyorsa tam küme ve paket kontrolleri |

**Hata düzeltmesinde** önce mevcut testlerden ilgili olanı çalıştır. Kapsam eksikse yanlış davranışta başarısız olan küçük bir örnek ekle. İlk davranışı düzeltip testi geçir. Sonra gerekiyorsa ikinci davranışa geç. İç işlev adlarına, gereksiz çağrı sayılarına veya metin değişikliklerine hassas testler yazma. Tam yazı kullanıcı gereksinimiyse o yazıyı denetle.

**Önceki koşumu kullanırken** ilgili dosyalar, bağımlılıklar, yerel farklar, test verisi, ayarlar ve çalışan çıktının aynı kaldığını kontrol et. Aynı sürüm etiketi tek başına yeterli olmaz. Eski sonuç yalnız etkilenmeyen alan için geçmiş kanıttır. Değişen akışta güncel gözlem al.

**Durma kararı.** Dar test ve en yakın risk geçtiyse, zorunlu kontroller tamamlandıysa ve yeni etki bulunmadıysa dur. Dar test geçip ürün bozuluyorsa kapsamı aradaki bağlantıya taşı. Tüm hızlı testleri tek süreçte yürütmek daha ucuzsa bunu seç. Kararsız hatada bir kez geçmeyi çözüm sayma.
