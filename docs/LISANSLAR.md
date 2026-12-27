# Lisanslar

Pakette Xtudio ile birlikte gelen parçalar ve lisansları. Lisans metinleri paketin içinde, parçanın kendi klasöründedir.

## Python kitaplıkları (`dependencies`)

| Parça | Sürüm | Lisans | Kaynağı |
| --- | --- | --- | --- |
| PySide6 Essentials (Qt), shiboken6 | 6.10.3 | **LGPL-3.0**, GPL-2.0 veya GPL-3.0 | https://code.qt.io/cgit/pyside/pyside-setup.git |
| Playwright | 1.66.1 | Apache-2.0 | https://github.com/microsoft/playwright-python |
| OpenCV (headless) | 4.13.0.92 | Apache-2.0; içindeki FFmpeg kitaplığı **LGPL-2.1** | https://github.com/opencv/opencv-python |
| NumPy | 2.5.5 | BSD-3-Clause ve uyumlu lisanslar | https://github.com/numpy/numpy |
| pywinauto | 0.6.9 | BSD-3-Clause | https://github.com/pywinauto/pywinauto |
| pywin32 | 312 | PSF | https://github.com/mhammond/pywin32 |
| comtypes | 1.5.1 | MIT | https://github.com/enthought/comtypes |
| pycaw | 20251023 | MIT | https://github.com/AndreMiras/pycaw |
| mss | 10.1.0 | MIT | https://github.com/BoboTiG/python-mss |
| psutil | 7.2.2 | BSD-3-Clause | https://github.com/giampaolo/psutil |
| greenlet | 3.5.6 | MIT ve PSF-2.0 | https://github.com/python-greenlet/greenlet |
| six | 1.17.0 | MIT | https://github.com/benjaminp/six |

## Programlar (`runtime`)

| Parça | Lisans | Kaynağı |
| --- | --- | --- |
| CPython 3.13 | PSF-2.0 | https://www.python.org |
| Chromium | BSD-3-Clause ve bileşenlerinin lisansları (`chrome://credits`) | https://www.chromium.org |
| Playwright'ın FFmpeg'i | **LGPL-2.1** | https://github.com/microsoft/playwright |
| Tesseract | Apache-2.0 | https://github.com/tesseract-ocr/tesseract |
| Tesseract'ın yanındaki DLL'ler | Çoğu BSD, MIT veya Apache-2.0. **libiconv LGPL**, **libjbig (JBIG-KIT) GPL-2.0**, libgcc ve libstdc++ GPL-3.0 (GCC Runtime Library Exception ile) | https://packages.msys2.org |

## Yazı tipleri ve örnek site

| Parça | Lisans |
| --- | --- |
| Figtree, Inter, Noto Sans, Noto Sans Mono, Roboto, Source Sans 3 | SIL OFL 1.1 (`app/assets/fonts/OFL-*.txt`) |
| React (yalnız örnek sitede) | MIT (`examples/demo_web_app/vendor/LICENSE-react.txt`) |

## Dikkat edilecekler

- **Şirket içinde kullanmak** için bu lisansların hiçbiri engel değildir.
- **Paketi başkasına veriyorsan** lisans dosyalarını silme ve bu belgeyi yanında ver. LGPL parçalar ayrı dosyalar olarak durur, değiştirilebilirler; Xtudio'nun kendi kodunu açmayı gerektirmezler.
- **Satmayı düşünürsen** önce `libjbig-0.dll` ele alınmalı: GPL-2.0 lisanslıdır ve Tesseract'ın TIFF desteğiyle gelir. Tesseract'ın JBIG desteği olmayan bir derlemesiyle değiştirilebilir.
- Xtudio'nun **kendi lisansı henüz seçilmedi**. Depo herkese açık olsa da bir `LICENSE` dosyası eklenene kadar başkalarının kodu kullanma veya dağıtma izni yoktur.

DLL lisansları genel bilgiye dayanır, dosya dosya hukuki inceleme yapılmadı.
