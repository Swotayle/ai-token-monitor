# AI Token Monitor

[Read in English](README.md)

AI Token Monitor, Anthropic ve OpenAI uyumlu API isteklerini yakalayarak token kullanımını, gecikme sürelerini ve tahmini maliyetleri anlık olarak izleyen hafif bir yerel proxy sunucusudur. FastAPI ve SQLite ile geliştirilen proje; canlı grafikler ve tek tıkla JSON/CSV dışa aktarma özelliklerine sahip sade bir web arayüzü sunar.

![AI Token Monitor Dashboard](assets/dashboard.png?v=2)

## Özellikler

- **Asenkron Proxy** — Anthropic (`/v1/messages`) ve OpenAI (`/v1/chat/completions`) uç noktalarını destekleyen, bloklamayan FastAPI + httpx tabanlı proxy.
- **Canlı Token ve Maliyet Takibi** — Giriş/çıkış token sayılarını otomatik çıkarır ve model bazlı tahmini USD maliyetini SQLite (`metrics.db`) veritabanına kaydeder.
- **Canlı Grafikler** — İstek gecikme süresi ve HTTP durum kodu dağılımı için etkileşimli Chart.js grafikleri.
- **Streaming (SSE) Desteği** — Gerçek zamanlı asistan yanıtları için `text/event-stream` akışlarını sorunsuz iletir.
- **JSON ve CSV Dışa Aktarma** — Kaydedilen tüm metrikleri arayüzden veya `/api/export` uç noktasından tek tıkla indirme imkânı.
- **TR / EN Arayüz** — Tarayıcıda `localStorage` ile hatırlanan yerleşik Türkçe ve İngilizce dil desteği.

## Hızlı Başlangıç

### Windows

Proxy sunucusunu `http://127.0.0.1:8090` adresinde başlatmak ve arayüzü otomatik açmak için `start.bat` dosyasına çift tıklayın.

### macOS / Linux (veya Manuel)

```bash
pip install -r requirements.txt
python proxy.py
```

Arayüzü görüntülemek için tarayıcınızda `http://127.0.0.1:8090/` adresini açın.

## Claude Code Bağlantısı

PowerShell üzerinden Claude Code isteklerini AI Token Monitor'a yönlendirmek için:

```powershell
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:8090"
claude
```

> **Not:** `fcc-claude` komutu trafiği `8090` yerine `8082` portuna yönlendirdiği için doğrudan `claude` komutunu kullanın.

## Yapılandırma

`.env.example` dosyasını `.env` olarak kopyalayabilir veya ortam değişkenlerini `proxy.py` başlatılırken doğrudan verebilirsiniz:

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `TARGET_URL` | `http://127.0.0.1:31415` | Hedef LLM API sunucusunun URL adresi |
| `PORT` | `8090` | Yerel proxy ve arayüz portu |
| `HOST` | `127.0.0.1` | Proxy sunucusunun dinleme adresi |
| `DATABASE_PATH` | `metrics.db` | SQLite metrik veritabanı dosya yolu |

## Güvenlik

AI Token Monitor yalnızca **yerel (`127.0.0.1`) kullanım** için tasarlanmıştır. `/api/stats` ve `/api/export` uç noktalarında **kimlik doğrulama yoktur** ve `metrics.db` dosyası kısa istem önizlemelerini (`prompt_preview`) saklar. Kimlik doğrulama ve TLS eklemeden bu servisi internete açmayın. Ayrıntılar için [SECURITY.md](SECURITY.md) dosyasına bakın.

## Lisans

Bu proje [MIT Lisansı](LICENSE) ile lisanslanmıştır.
