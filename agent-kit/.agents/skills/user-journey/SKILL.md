---
name: user-journey
description: Gerçek kullanıcı görevinin normal girişten tamamlanıp tamamlanmadığını ve hata sonrası toparlanmayı dene. Masaüstü, web, komut satırı ve kütüphaneler için kullan.
---

# Ürünü kullanan kişinin yolunu izle

**Giriş.** Bir kişi, bir amaç ve gerçekçi bir başlangıç durumu seç. Projenin izin verdiği test ortamında zararsız veri kullan. Kullanıcının açık işini ve ayarlarını koru.

1. Ürünü kullanıldığı noktadan başlat. Masaüstünde normal başlatıcıyı, komut satırında belgelenmiş komutu, kütüphanede dışarıya açılan işlevi kullan. Dahili yardımcıya doğrudan erişim, kullanıcının aynı sonuca ulaşabildiğini göstermez.
2. İlk kez kullanan biri gibi ilerle. İlk eylem bulunabiliyor mu? Doğru kayıt seçildiğini nereden anlıyor? İşlem sürerken ne yapabilir? Akışı tamamlamak için geliştiricinin bildiği gizli bir adıma ihtiyaç var mı?
3. En olası sapmayı seç. Boş sonuç, hızlı seçim değişimi, beklerken iptal, yanlış dosya veya geri dönüş. Her görevde bütün kombinasyonları yineleme.
4. Sonucun kalıcı etkisini bağımsız gözle. Kaydı kapatıp aç, üretilen dosyayı tüketicide kullan veya işlem iptalinden sonra geç yanıtın durumu değiştirmediğini gör. Yalnız başarı bildirimi yeterli olmaz.
5. Sorun varsa kısa tekrar yolunu koru. Düzeltme yetkin varsa aynı yolu düzeltme sonrasında tekrar dene. Kendi test kaynaklarını kapat ve testten önceki ayarları geri getir.

**Örnek.** Arama sonucunu klavyeyle vurgula. Seçimi onayla ve başka sayfaya git. Geri dönünce seçili kaydın ayrıntısını kontrol et. Bir satırın ekranda renk değiştirmesiyle gerçek seçimin değişmesi farklı olaylar olabilir.

Grafik oturumu veya etkileşim aracı yoksa erişebildiğin düzeyi sına. Kullanıcının ekranını görmüş gibi anlatma. Eksik kalan akışı tek bir tekrar edilebilir denemeyle tarif et.
