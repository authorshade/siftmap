# siftmap

[English](README.md)

siftmap seçtiğin klasördeki dosyaları tarar, birbirine benzeyenleri bir harita üzerinde gösterir.
Aynı dosyanın kopyalarını, boyutu değişmiş fotoğrafları ve aynı konudaki belgeleri bulur. Fazla
kopyaları çöpe atabilir, ilişkili dosyaları tek klasörde toplayabilirsin.

Dosyaların bilgisayarından çıkmaz. Hesap açman gerekmez.

![Örnek bir klasörün haritası](docs/screenshot.png)

## Kurulum

Python 3.11 veya üstü gerekir.

```
git clone https://github.com/authorshade/siftmap
cd siftmap
pip install ".[semantic]"
siftmap download-model
siftmap
```

Son komut tarayıcıda siftmap'i açar.

`siftmap download-model` yaklaşık 230 MB'lık dil modelini indirir. Bunu bir kez yapman yeterli,
sonrasında internet gerekmez. Modeli indirmezsen metinler ortak kelimelerine göre karşılaştırılır.
Tarama hızlanır ama aynı şeyi farklı kelimelerle anlatan belgeler gözden kaçar.

HEIC fotoğraflar için: `pip install ".[heic]"`

Kendi dosyalarından önce örnek dosyalarda denemek istersen `python tools/make_demo.py demo` komutunu
çalıştır, sonra oluşan `demo` klasörünü tara.

## Kullanım

- Önizlemesini ve ilişkili dosyalarını görmek için bir dosyaya tıkla.
- Birden fazla dosya seçmek için Shift ile tıkla ya da Shift'e basılı tutup alan çiz.
- Aynı dosyanın kopyalarını **Kopyalar** sekmesinde bulursun. Hangisini tutacağını da önerir.
- Bir kümenin dosyalarını toplamak için kümeyi açıp **Yeni klasöre taşı**'ya bas. **Taşımayı geri al**
  dosyaları eski yerine koyar, programı kapatıp açsan da çalışır.
- İlgisiz dosyalar aynı kümeye düşüyorsa benzerlik ayarını yükselt, ilgili dosyalar ayrı kalıyorsa
  düşür.

## Dosyaların güvende mi?

- Silinen dosyalar çöp kutusuna gider. Windows bazı dosyaları çöp kutusuna koymadan kalıcı siler
  (USB ve ağ sürücüleri, çok büyük dosyalar, kapalı geri dönüşüm kutusu). siftmap bu durumlarda
  dosyayı silmez.
- Bir dosyanın bütün kopyalarını seçtiysen silmeden önce tekrar sorar.
- Taramadan sonra değişen dosyalara dokunmaz, önce yeniden taraman gerekir.
- Taşırken başka bir dosyanın üzerine yazmaz.
- Sistem klasörlerini taramaz. Git depolarını, `node_modules` gibi klasörleri ve yalnızca bulutta
  duran OneDrive dosyalarını atlar.
- siftmap'in sayfası yalnızca kendi bilgisayarında, terminalde yazan bağlantıyla açılır.

siftmap yeniden taramayı hızlandırmak için her belgeden kısa bir parçayı kullanıcı klasöründe saklar.
Silmek için `siftmap clear-cache` komutunu çalıştır.

## Nasıl çalışıyor

| | |
|---|---|
| Kopyalar | Boyutu aynı olan dosyaların SHA-256 özetleri karşılaştırılır |
| Metinler | PDF, DOCX, PPTX, XLSX, ODF, RTF, HTML, düz metin ve kod okunur, `paraphrase-multilingual-MiniLM-L12-v2` modeliyle karşılaştırılır |
| Görseller | pHash ve dHash ile karşılaştırılır. Küçültülmüş, yeniden sıkıştırılmış ve hafif kırpılmış halleri bulunur |
| Kümeler | Louvain algoritmasıyla ayrılır |

Model yaklaşık 50 dili tanır. Türkçe bir kira sözleşmesiyle İngilizcesini eşleştirebilir.

3.000 metin ve 600 görsellik bir deneme klasörü modelle 2 dk 45 sn, modelsiz 20 sn sürdü. Aynı klasörü
ikinci kez taramak bir saniyeden kısa sürüyor. Model açıkken yaklaşık 900 MB bellek kullanılıyor.

## Eksikler

- Taranmış PDF'leri okuyamaz, OCR yok.
- Görsellerin içeriğini anlamaz. Aynı köpeğin iki ayrı fotoğrafını eşleştirmez.
- Çok kısa metinlerde yanılabilir.
- Haritada en fazla 1.500 dosya gösterir, büyük kümelere öncelik verir.
- Şimdiye kadar yalnızca Windows'ta denendi.

## Lisans

MIT
