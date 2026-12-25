---
name: data-integrity
description: Nesne eşleme, listeler, tablolar, iç içe görünümler ve kaydetme işlemlerinde yanlış hedef veya sessiz veri kaybı riskini sına.
---

# Doğru kayıt ve doğru değer

Yalnız etkilenen sınırı seç. Küçük bir örnekte görünen etiketi, kalıcı kimliği, değeri ve geçici sunum durumunu ayrı izle.

**Kimlik ve kapsam**

- Aynı adlı iki ayrı kayıt ile adı değişen tek kaydı karşılaştır. Konumu veya sıra numarasını tek başına kimlik kabul etme. Üst pencere, sekme ve grup yolu gibi bağlamı kontrol et.
- Açık ilişkiyi önce değerlendir. Bir başlık ve salt okunur değer bir satırda gösterilse bile kaynaklarını ayrı sakla. Birden fazla makul hedef varken belirsiz kayda yazma.
- “Var mı?”, “Kaç tane?” ve “Hangisi değiştirilecek?” farklı sorulardır. Aynı koşulu sağlayan iki kayıt varsa ilk sorunun yanıtı evet, ikincinin yanıtı ikidir. Üçüncü soru ayırt edici bilgi gerektirebilir.

**Liste ve durum**

- `101 / Kitap / 8` ve `102 / Kalem / 12` satırlarında “Kitap ve 12 aynı satırda” denetimi başarısız olmalı. Sıralama ve filtre değişince tekrar kontrol et. Kısmi görünümde bulunamadıysa tüm veri için hüküm verme.
- Boş metin, sıfır, yanlış, okunamayan ve desteklenmeyen durumları ayır. Klavye odağını, işaretlenmiş seçimi ve kaydedilmiş değeri ayrı gözlemle. Okunabilen devre dışı bir alanda yazma yapılmamalı.

**Kalıcılık**

Eski biçimde küçük bir örnek aç. Tek alanı değiştir, geçici bir hedefe yaz ve asıl tüketiciyle yeniden oku. Değişen alanla birlikte Türkçe karakterleri, elle verilmiş adı ve korunması gereken bilinmeyen alanları kontrol et. Aynı dönüştürücüyü hem beklentiyi hem sonucu üretmekte kullanma. İptal veya başarısız yazma sonrası eski içeriğin sağlam kaldığını göster.
