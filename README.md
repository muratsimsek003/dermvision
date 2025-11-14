# DermaVision AI - Yapay Zeka Destekli Cilt Analizi

DermaVision AI, yapay zeka teknolojisi kullanarak cilt analizi yapan, kişiselleştirilmiş bakım önerileri sunan full-stack web uygulamasıdır.

## 🌟 Özellikler

- ✅ **AI Destekli Cilt Analizi**: PyTorch Vision Transformer (ViT-B16) modeli ile cilt tipi tespiti
- ✅ **Türkçe Karakter Desteği**: PDF raporlarında tam Türkçe karakter desteği
- ✅ **Modern PDF Raporları**: Renkli, profesyonel tasarımlı analiz raporları
- ✅ **Kullanıcı Yönetimi**: JWT tabanlı güvenli authentication
- ✅ **Kredi Sistemi**: Demo, Standard ve Premium paket seçenekleri
- ✅ **Ödeme Entegrasyonu**: Iyzico payment gateway
- ✅ **Admin Panel**: Kullanıcı ve ürün yönetimi
- ✅ **Ürün Önerileri**: Cilt tipine göre kişiselleştirilmiş ürün önerileri
- ✅ **Analiz Geçmişi**: Kullanıcıların geçmiş analizlerini görüntüleme

## 🛠️ Teknoloji Stack

### Backend
- **Framework**: FastAPI 0.110.1
- **Database**: MongoDB (Motor 3.3.1)
- **AI/ML**: PyTorch 2.8.0, TorchVision 0.23.0
- **Authentication**: JWT (PyJWT 2.10.1)
- **PDF Generation**: ReportLab 4.4.4
- **Payment**: Iyzipay 1.0.45

### Frontend
- **Framework**: React 19.0.0
- **Routing**: React Router DOM 7.5.1
- **UI Components**: Radix UI, Shadcn/UI
- **Styling**: TailwindCSS 3.4.17
- **HTTP Client**: Axios 1.12.2
- **Form Handling**: React Hook Form 7.56.2

## 🐳 Docker Deployment

### Coolify / VPS Deployment

Coolify kullanarak production deployment için detaylı rehber:
👉 **[DEPLOYMENT.md](DEPLOYMENT.md)** dosyasına bakın

### Docker Compose ile Local Test

```bash
# .env dosyasını oluşturun
cp .env.example .env
# .env dosyasını düzenleyip gerekli değerleri girin

# Tüm servisleri başlatın
docker-compose up -d

# Logları takip edin
docker-compose logs -f

# Servisleri durdurun
docker-compose down
```

**Erişim:**
- Frontend: http://localhost:80
- Backend API: http://localhost:8001
- MongoDB: localhost:27017 (internal)

## 📋 Gereksinimler

- Python 3.11+
- Node.js 18+
- MongoDB 5.0+
- Yarn 1.22+

## 🚀 Kurulum

### Local Development

#### Backend Kurulumu

```bash
cd backend

# Virtual environment oluştur
python -m venv venv

# Virtual environment'i aktive et
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# Bağımlılıkları yükle
pip install -r requirements.txt

# .env dosyasını oluştur ve düzenle
MONGO_URL=mongodb://localhost:27017
DB_NAME=dermavision_db
JWT_SECRET=your_jwt_secret_key_here
JWT_ALGORITHM=HS256
IYZICO_API_KEY=your_iyzico_api_key
IYZICO_SECRET_KEY=your_iyzico_secret_key
IYZICO_BASE_URL=https://sandbox-api.iyzipay.com

# Serveri başlat
uvicorn server:app --host 0.0.0.0 --port 8001 --reload
```

### Frontend Kurulumu

```bash
cd frontend

# Bağımlılıkları yükle
yarn install

# .env dosyasını oluştur ve düzenle
REACT_APP_BACKEND_URL=http://localhost:8001

# Development server'ı başlat
yarn start
```

## 📦 AI Model

Uygulama, cilt analizi için Vision Transformer (ViT-B16) modelini kullanır:
- Model dosyası: `backend/models/vit_b16_skin_state_dict.pth` (328MB)
- Metadata: `backend/models/vit_b16_skin_meta.json`

Model şu cilt tiplerini tespit eder:
- **Kuru Cilt** (Dry)
- **Yağlı Cilt** (Oily)
- **Normal Cilt** (Normal)

## 👥 Kullanıcı Rolleri

### Demo Kullanıcı
- 5 ücretsiz analiz hakkı
- Temel özellikler

### Standard Paket
- 30 analiz hakkı
- Fiyat: 450 TL

### Premium Paket
- 100 analiz hakkı
- Fiyat: 1000 TL

### Admin
- Admin email: `muratsimsek003@gmail.com`
- Kullanıcı yönetimi, ürün yönetimi, sistem logları

## 📄 API Endpoints

### Authentication
- `POST /api/register` - Yeni kullanıcı kaydı
- `POST /api/login` - Kullanıcı girişi
- `GET /api/me` - Kullanıcı bilgileri

### Skin Analysis
- `POST /api/analyze-skin` - Cilt analizi yap
- `GET /api/analysis-history` - Analiz geçmişi
- `GET /api/analysis/{id}/pdf` - PDF rapor indir

### Admin
- `GET /api/admin/users` - Kullanıcı listesi
- `GET /api/admin/recommendations` - Ürün listesi
- `POST /api/admin/recommendations` - Yeni ürün ekle

## 📝 Lisans

Bu proje özel mülkiyettir. Tüm hakları saklıdır.

---

**Not**: Bu uygulama sadece bilgilendirme amaçlıdır ve profesyonel tıbbi tavsiye yerine geçmez.
