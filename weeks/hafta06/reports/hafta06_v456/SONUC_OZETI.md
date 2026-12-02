# Sonuc ozeti — V4-V6 ve ek modeller

- 120 secilmis model-tohum testi, 485,160 tahmin satiri, 2,076 kaydedilmis dogrulama adayi; bagimsiz hesaplamayla kontrol edildi.
- En yuksek retrospektif ortalama: `L_event_ensemble`, F1 72.64%, FPR 4.14%, recall 74.98%, precision 70.45%. 5 tohumun hicbiri iki hedefi birlikte karsilamadi.
- Ozgun B2 V3: 54.60% F1; V4/V5: 54.52% F1. Adaptif adaylar sabit secenegi gecemedi.
- B2+L V6: 71.54% F1, 4.65% FPR (etiketli ek model; ozgun B2 degil).
- 74/74 Python testi gecti. Canli servis/Locust, Y ve Biblio gercek kaynak testleri yapilmadi.
- Ortak, onceden gorulmus test donemi; zayif YAML etiketleri. Nihai bagimsiz dogrulama ve %80 hedefi acik.
