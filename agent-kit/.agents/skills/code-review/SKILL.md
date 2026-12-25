---
name: code-review
description: Bir farkı, düzeltmeyi veya önerilen değişikliği hata, gerileme ve eksik test açısından incele. Yalnız inceleme istenmişse dosya değiştirme.
---

# Etkisi gösterilebilen sorunları bul

İstenen davranışı ve değişiklik sınırını belirle. Önce değişen satırları, sonra gerektiği kadar çağıranları ve testleri oku. Üzerinde çalışılan sürümle karşılaştırılan sürümü karıştırma.

| Bakış | Ayırt edici soru |
|---|---|
| Doğruluk | Hangi geçerli girdi artık yanlış sonuç verir? |
| Kullanıcı ve uyum | Eski bir kayıt, klavye yolu veya tüketici nerede bozulur? |
| Güven ve bütünlük | Hatalı giriş, yetki eksikliği veya yarım yazma neyi etkiler? |
| Performans ve eşzamanlılık | Veri büyürse veya yanıtlar ters sırada gelirse ne olur? |
| Bakım ve kanıt | İki yerdeki karar ayrışabilir mi? Test, hatalı sürümde gerçekten başarısız olur mu? |

En önemli şüpheyi küçük girdide veya izinli, yan etkisiz bir denemede sınamaya çalış. Farkın neden olduğu sorunu önceden var olan sorundan ayır. Aynı kök nedenden gelen belirtileri tek bulguda topla.

**Bulgu biçimi** — önem, dosya ve konum, tetikleyen koşul, yanlış sonuç, en küçük doğrulama. Örneğin “Yüksek · kayıt işlevi · aynı adla iki kayıt varsa ikincisini düzenlemek ilkini değiştiriyor. Farklı kimlikli iki satırla tekrar ediliyor.”

En ciddi ve kanıtlı bulguyu önce ver. Varsayımı soru veya sınır olarak etiketle. Somut sorun yoksa hangi alanı incelediğini ve kalan önemli test boşluğunu yaz. Biçem tercihini hata gibi sunma.
