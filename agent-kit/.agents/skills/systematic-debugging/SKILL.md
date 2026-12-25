---
name: systematic-debugging
description: Tekrarlayan, nedeni bilinmeyen veya katmanlar arasında ortaya çıkan hatayı ayırt edici deneyle teşhis et. Sonuçsuz denemelerde aynı çözümün çevresinde dönmeyi önle.
---

# İlk yanlış sonucu bul

1. **Belirti.** Beklenen ve gerçekleşeni aynı girdiyle karşılaştır. Hatanın görüldüğü sürümü, ortamı ve tekrar koşulunu belirle. Son çalışma ile ilk hata arasındaki ilgili farkı ara. Üretemiyorsan hangi gözlemin eksik olduğunu kaydet.
2. **İzi daralt.** Girdiden kullanıcıya kadar tek bir örneği izle. Örneğin kaynak, dönüşüm, kayıt ve görünüm sınırlarında aynı kimlik için küçük gözlemler al. Hassas içeriği günlüğe dökme. İlk tutarsızlık hangi iki adım arasında?
3. **Varsayımı sına.** Olası nedenlerden en az ikisi hâlâ makulse farklı sonuç öngördükleri en ucuz deneyi seç. Önceden hangi sonucun hangisini eleyeceğini belirle. Bir defada yalnız bir önemli değişkeni değiştir.
4. **Düzeltme.** İlk yanlış kararı veren katmanı düzelt. Aynı senaryoyu ve en yakın çalışan örneği tekrar dene. Geçici teşhis kodunu temizle.

**Örnek.** Filtre kaldırılınca aynı ürün iki kez görünüyor. Kaynakta iki ayrı kayıt varsa yalnız ada göre birleştirmek veri kaybettirir. Kaynakta tek kayıt, bellekte iki kayıt varsa birleştirme aşamasına bak. Bellekte tek, ekranda iki kayıt varsa görünümün eski satırları nasıl bıraktığını kontrol et.

**Döngüyü kes.** Son deneme yeni kanıt üretmediyse önceki varsayıma dön. Art arda yerel düzeltmeler başka yerlerde hata yaratıyorsa hangi katmanın durumun sahibi olduğunu incele. Bekleme süresini uzatmak, hata mesajını gizlemek veya testi gevşetmek tek başına teşhis değildir. Yeniden deneme gerekiyorsa koşul ve sınır belirle.
