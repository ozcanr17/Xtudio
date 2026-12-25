---
name: performance
description: Yavaşlık, donma, geciken geri bildirim, kaynak artışı veya iş yükü büyüdükçe bozulan davranış için ölçüm yaparak darboğazı belirle.
---

# Kullanıcının beklediği süreyi ölç

**Sınırı belirle.** Başlangıç kullanıcının eylemi, bitiş kullanabileceği doğru sonuç olsun. İlk geri bildirim ile işlemin bitişini ayrı ölç. Arayüz donuyorsa iptale veya başka bir seçime ne zaman yanıt geldiğini de izle.

**Karşılaştırma kur.** Sürüm, ortam, veri boyutu ve önemli ayarları sabitle. İlk açılışı sonraki çalışmalardan ayır. Küçük ve gerçekçi büyük bir girdi seç. Değişkenlik varsa birkaç tekrar yap, ölçüm sayısı, ortanca ve aralığı bildir. Tekrarlanması pahalı bir işi bir kez ölçtüysen bunu açıkça yaz.

**Süreyi ayır.** Kuyrukta bekleme, okuma, dönüştürme ve gösterme sınırlarını ölç. Gereksiz tam tarama, tekrarlı çağrı veya ana iş parçacığında bekleme var mı? En pahalı bölümü geçici olarak ayırarak hipotezini sına. Ölçümün kendisi süreyi değiştirebilir.

**Tek değişiklik dene.** Aynı işi iki kere yapmayı kaldırmak mümkün mü? Önbellek kullanıyorsan hangi olayın sonucu geçersiz kıldığını göster. Arka planda çalışan işin geç gelen yanıtının yeni seçimi bozmadığını kontrol et.

**Sonucu denetle.** Önce ve sonra aynı sayıda doğru kayıt, aynı sıralama ve aynı hata davranışı olmalı. Bir sayfayı hızlı göstermek tam veri yükleme süresini kısaltmayabilir. Fark doğal dalgalanma içindeyse kazanç iddia etme. Gereksiz ölçüm kodunu çıkar.
