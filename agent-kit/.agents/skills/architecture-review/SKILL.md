---
name: architecture-review
description: Birden çok modüle yayılan değişiklikte, yinelenen durumda, bağımlılık karmaşasında veya geniş yeniden düzenleme kararında kullan.
---

# Tasarımı tek bir davranış üzerinden değerlendir

Bir kullanıcı işlemini girişten sonuca izle. Her sınırda kimin kararı verdiğini, veriyi kimin sakladığını ve hata bilgisinin nerede kaybolabileceğini belirle. Tüm depoyu haritalama.

**Değişmemesi gerekenler.** Dışarıya sunulan sözleşme, eski dosya uyumu, bir kaydın tek kimliği veya işlem sırası gibi önemli garantileri seç. Mevcut davranışı küçük bir dış örnekle sabitle. Bilinen bir hatayı istenen davranış olarak dondurma.

**Basit seçenekten başla.** Gereksiz adımı silme, mevcut işlevi kullanma, kararı gerçek sahibine taşıma ve yeni bir sınır ekleme seçeneklerinden makul olanları karşılaştır. Her biri için hangi tüketicinin değişeceğini, hangi bağımlılığın ortadan kalkacağını ve geri dönüş maliyetini sor. Henüz var olmayan gereksinime göre katman ekleme.

**Örnek.** Liste ve ayrıntı paneli seçili satırı ayrı ayrı tutuyor. Filtre sonrasında uyuşmuyorlar. Seçimin kalıcı kimliğini tek yerde tutup iki görünümü oradan türetmeyi dene. Kaydedilmemiş düzenleme, salt görüntüden farklı bir durum olabilir. Onu yanlışlıkla silme.

**Geçiş.** En dar tüketiciden başla, aynı davranışı doğrula ve kalan kullanımları kontrol et. Eski yolu yalnız bağımlıları kalmadığında kaldır. Büyük geçişte çalışan bir geri dönüş noktası bırak. İnceleme istendiyse öneri ve kanıtla bitir.
