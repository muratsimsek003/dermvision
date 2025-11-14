# DermaVision AI - Coolify Deployment Guide

Bu rehber, DermaVision AI uygulamasını Coolify kullanarak kendi VPS'inize deploy etmeniz için gerekli adımları içerir.

## Ön Gereksinimler

- Coolify yüklü bir VPS (minimum 4GB RAM önerilir)
- GitHub hesabı
- Domain adı (opsiyonel ama önerilir)

## Adım 1: GitHub Repository Hazırlığı

1. Tüm Docker dosyalarının GitHub'a push edildiğinden emin olun:
   - `/backend/Dockerfile`
   - `/frontend/Dockerfile`
   - `/docker-compose.yml`
   - `/.env.example`

2. `.gitignore` dosyasının `.env` dosyasını içerdiğinden emin olun

## Adım 2: Coolify'da Proje Oluşturma

1. Coolify dashboard'unuza giriş yapın
2. **"New Resource"** → **"Docker Compose"** seçin
3. **Source** olarak GitHub repository'nizi seçin
   - Repository: `https://github.com/muratsimsek003/dermavision`
   - Branch: `main`
   - Docker Compose Location: `docker-compose.yml`

## Adım 3: Environment Variables

Coolify'da **Environment Variables** sekmesine gidin ve şu değişkenleri ekleyin:

```env
# MongoDB
MONGO_ROOT_USERNAME=admin
MONGO_ROOT_PASSWORD=<GÜÇLÜ_BİR_ŞİFRE>
DB_NAME=dermavision_db

# Backend
BACKEND_PORT=8001
JWT_SECRET=<32_KARAKTER_RASTGELE_STRING>

# Frontend
FRONTEND_PORT=80
REACT_APP_BACKEND_URL=https://api.yourdomain.com

# Iyzico (Production için production keys kullanın)
IYZICO_API_KEY=<YOUR_IYZICO_API_KEY>
IYZICO_SECRET_KEY=<YOUR_IYZICO_SECRET_KEY>
IYZICO_BASE_URL=https://api.iyzipay.com
```

### Önemli Notlar:
- `JWT_SECRET`: En az 32 karakter, rastgele bir string olmalı
- `MONGO_ROOT_PASSWORD`: Güçlü bir şifre seçin
- `REACT_APP_BACKEND_URL`: Backend API'nizin public URL'i
- Iyzico keys: Production'da sandbox yerine production keys kullanın

## Adım 4: Domain Ayarları

### Backend API için:
1. Coolify'da backend service'i seçin
2. **Domains** sekmesinden domain ekleyin
   - Örnek: `api.yourdomain.com`
3. SSL sertifikası otomatik oluşturulacak (Let's Encrypt)

### Frontend için:
1. Frontend service'i seçin
2. **Domains** sekmesinden domain ekleyin
   - Örnek: `app.yourdomain.com` veya `yourdomain.com`
3. SSL otomatik aktif olacak

## Adım 5: Model Dosyalarını Yükleme

AI model dosyaları (328MB) GitHub'a push edilemeyecek kadar büyük. İki seçenek:

### Seçenek 1: Volume Mount (Önerilen)
1. VPS'e SSH ile bağlanın
2. Model dosyalarını sunucuya yükleyin:
```bash
scp backend/models/vit_b16_skin_state_dict.pth root@your-vps:/opt/dermavision/models/
scp backend/models/vit_b16_skin_meta.json root@your-vps:/opt/dermavision/models/
```
3. Coolify'da backend container için volume ekleyin:
   - Host path: `/opt/dermavision/models`
   - Container path: `/app/models`

### Seçenek 2: Git LFS
```bash
cd backend
git lfs install
git lfs track "models/*.pth"
git add .gitattributes
git add models/
git commit -m "Add model files via LFS"
git push
```

## Adım 6: Deploy

1. Coolify'da **"Deploy"** butonuna tıklayın
2. Build process'i izleyin
3. Tüm container'lar (mongodb, backend, frontend) başarıyla başladığında deploy tamamlanmış demektir

## Adım 7: İlk Konfigürasyon

1. Backend API'ye erişim testi:
```bash
curl https://api.yourdomain.com/health
# Response: {"status":"healthy","service":"dermavision-backend","model_loaded":true}
```

2. Frontend'e tarayıcıdan erişin: `https://app.yourdomain.com`

3. Admin kullanıcı oluşturun:
   - Email: `muratsimsek003@gmail.com`
   - İstediğiniz şifreyi kullanın

## Troubleshooting

### Backend başlamıyor
```bash
# Coolify logs'u kontrol edin veya SSH ile:
docker logs dermavision-backend
```

### Model yüklenemiyor
- Volume mount'un doğru yapıldığından emin olun
- Model dosyalarının doğru yolda olduğunu kontrol edin
- Dosya izinlerini kontrol edin: `chmod -R 755 /opt/dermavision/models`

### MongoDB bağlantı hatası
- Environment variables'ların doğru olduğundan emin olun
- MongoDB container'ın sağlıklı olduğunu kontrol edin:
```bash
docker ps | grep mongodb
docker logs dermavision-mongodb
```

### Frontend backend'e erişemiyor
- `REACT_APP_BACKEND_URL` değişkeninin doğru olduğundan emin olun
- CORS ayarlarını kontrol edin
- Her iki service'in de aynı network'te olduğunu doğrulayın

## Güvenlik Önerileri

1. **Firewall**: Sadece 80, 443 ve SSH portlarını açık tutun
2. **MongoDB**: Public access'i kapatın (sadece internal network)
3. **Secrets**: Environment variables'ları Coolify'ın secret management'ı ile yönetin
4. **Backup**: MongoDB için düzenli backup alın
5. **SSL**: Her zaman HTTPS kullanın (Coolify otomatik halleder)
6. **Rate Limiting**: Nginx veya reverse proxy seviyesinde rate limiting ekleyin

## Monitoring

Coolify otomatik olarak şunları monitor eder:
- Container health status
- Resource usage (CPU, Memory)
- Logs

Ek monitoring için:
- Sentry entegre edebilirsiniz
- Prometheus + Grafana kurabilirsiniz

## Güncellemeler

Yeni bir versiyon deploy etmek için:
1. GitHub'a yeni commit push edin
2. Coolify'da **"Redeploy"** butonuna tıklayın
3. Otomatik olarak yeni image build edilir ve deploy edilir

## Backup

MongoDB backup almak için:
```bash
docker exec dermavision-mongodb mongodump --out /backup
```

Coolify'da otomatik backup schedule'ı da kurabilirsiniz.

---

**İyi Deploylar! 🚀**

Sorun yaşarsanız Coolify documentation'ına bakın: https://coolify.io/docs
