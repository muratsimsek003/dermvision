from fastapi import FastAPI, APIRouter, UploadFile, File, HTTPException, Depends, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse, StreamingResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr
from typing import List, Dict, Optional
import uuid
from datetime import datetime, timedelta, timezone
import torch
import json
import numpy as np
from PIL import Image, ImageOps
from torchvision import transforms
from torchvision.models import vit_b_16
import torch.nn.functional as F
import asyncio
import aiohttp
import aiofiles
from io import BytesIO
import bcrypt
import jwt
from enum import Enum
# PDF generation imports
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as RLImage, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.lib.enums import TA_CENTER, TA_LEFT
import base64

# Import services
from iyzico_service import IyzicoService
from admin_service import AdminService
from recommendation_engine import RecommendationEngine


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# JWT Settings
JWT_SECRET = os.environ.get('JWT_SECRET', 'dermavision-secret-key-2024')
JWT_ALGORITHM = 'HS256'
JWT_EXPIRE_HOURS = 24 * 7  # 7 days

# Create the main app without a prefix
app = FastAPI(title="DermaVision AI", description="AI-Powered Skin Analysis Platform")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Security
security = HTTPBearer(auto_error=False)

# Global variables for model
model = None
meta = None
val_transform = None
idx_to_class = None
device = "cuda" if torch.cuda.is_available() else "cpu"

# Initialize services
admin_service = None
recommendation_engine = None
iyzico_service = None

# Package types
class PackageType(str, Enum):
    DEMO = "demo"
    STANDARD = "standard"
    PREMIUM = "premium"

# Package configurations
PACKAGE_CREDITS = {
    PackageType.DEMO: 5,
    PackageType.STANDARD: 30,
    PackageType.PREMIUM: 100
}

# Skin care recommendations database
SKIN_RECOMMENDATIONS = {
    "dry": {
        "description": "Cildiniz kuru tip bir cilt. Nem kaybının önlenmesi ve derinlemesine nemlendirme ihtiyacınız var.",
        "products": [
            "Hyaluronik asit içeren serum - Yoğun nemlendirme için",
            "Ceramid içeren gece kremi - Bariyer fonksiyonu için",
            "Gentle cleanser - Doğal yağları korumak için",
            "Sunscreen SPF 30+ - Günlük koruma için",
            "Argan yağı - Doğal nemlendirici olarak"
        ],
        "tips": [
            "Günde 2-3 kez nemlendirici kullanın",
            "Sıcak su yerine ılık su kullanın",
            "Alkol içermeyen ürünleri tercih edin",
            "Hava nemlendiricisi kullanmayı düşünün"
        ]
    },
    "oily": {
        "description": "Cildiniz yağlı tip bir cilt. Sebum üretiminin kontrolü ve gözeneklerin temizlenmesi gerekiyor.",
        "products": [
            "Niacinamide serum - Sebum kontrolü için",
            "Salisilik asit içeren temizleyici - Gözenek temizliği için",
            "Oil-free moisturizer - Hafif nemlendirme için",
            "Clay mask (haftada 2 kez) - Derin temizlik için",
            "Retinol (gece) - Hücre yenilenmesi için"
        ],
        "tips": [
            "Günde 2 kez yüzünüzü temizleyin",
            "Yağlı ürünlerden kaçının",
            "Düzenli eksfoliye yapın",
            "Çok fazla temizlemekten kaçının"
        ]
    },
    "normal": {
        "description": "Cildiniz normal tip bir cilt. Mevcut dengeyi korumak ve sağlıklı görünümü sürdürmek önemli.",
        "products": [
            "Vitamin C serumu - Antioksidan koruma için",
            "Hafif nemlendirici - Dengeyi korumak için",
            "Gentle cleanser - Günlük temizlik için",
            "Sunscreen SPF 30+ - Koruma için",
            "Hyaluronik asit - Ekstra nem için"
        ],
        "tips": [
            "Basit bir rutin izleyin",
            "Güneş korumasını ihmal etmeyin",
            "Cildinizi aşırı ürünle yormayın",
            "Düzenli egzersiz yapın"
        ]
    }
}

# Define Models
class UserRegister(BaseModel):
    email: EmailStr
    password: str
    full_name: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: str
    full_name: str
    package_type: PackageType = PackageType.DEMO
    credits_remaining: int = PACKAGE_CREDITS[PackageType.DEMO]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_login: Optional[datetime] = None

class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    package_type: PackageType
    credits_remaining: int
    created_at: datetime
    last_login: Optional[datetime]

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse

class SkinAnalysisResult(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    skin_type: str
    confidence: float
    probabilities: Dict[str, float]
    recommendations: Dict
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    image_data: Optional[str] = None  # Base64 encoded image for PDF
    
    class Config:
        arbitrary_types_allowed = True
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

class DashboardStats(BaseModel):
    total_analyses: int
    credits_remaining: int
    package_type: PackageType
    recent_analyses: List[SkinAnalysisResult]

# New models for payment and admin
class PaymentRequest(BaseModel):
    package_type: str  # 'standard' or 'premium'

class PaymentCallbackRequest(BaseModel):
    token: str

class ProductRecommendationCreate(BaseModel):
    name: str
    description: str
    skin_types: List[str]
    category: str
    brand: Optional[str] = ""
    price_range: Optional[str] = ""
    ingredients: Optional[List[str]] = []
    benefits: Optional[List[str]] = []
    usage_instructions: Optional[str] = ""

class AdminUserUpdate(BaseModel):
    package_type: str
    credits_remaining: int

# Utility functions
def clean_mongo_doc(doc: dict) -> dict:
    """Remove MongoDB ObjectId fields from document for Pydantic serialization"""
    if not doc:
        return doc
    
    # Remove _id field
    if '_id' in doc:
        del doc['_id']
    
    # Convert timestamp strings to datetime if needed
    if 'timestamp' in doc and isinstance(doc['timestamp'], str):
        doc['timestamp'] = datetime.fromisoformat(doc['timestamp'])
    if 'created_at' in doc and isinstance(doc['created_at'], str):
        doc['created_at'] = datetime.fromisoformat(doc['created_at'])
    if 'last_login' in doc and isinstance(doc['last_login'], str):
        doc['last_login'] = datetime.fromisoformat(doc['last_login'])
    
    return doc

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> dict:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Token gerekli")
    
    try:
        token = credentials.credentials
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        email = payload.get("sub")
        if email is None:
            raise HTTPException(status_code=401, detail="Geçersiz token")
        
        user = await db.users.find_one({"email": email})
        if user is None:
            raise HTTPException(status_code=401, detail="Kullanıcı bulunamadı")
        
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token süresi dolmuş")
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Geçersiz token")

def generate_pdf_report(analysis: SkinAnalysisResult, user_name: str) -> BytesIO:
    """Generate PDF report for skin analysis with Turkish character support"""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=A4, 
        topMargin=0.5*inch,
        bottomMargin=0.5*inch,
        leftMargin=0.75*inch,
        rightMargin=0.75*inch
    )
    
    # Register Turkish-compatible fonts (DejaVu Sans)
    try:
        pdfmetrics.registerFont(TTFont('DejaVuSans', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
        pdfmetrics.registerFont(TTFont('DejaVuSans-Bold', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'))
        turkish_font = 'DejaVuSans'
        turkish_font_bold = 'DejaVuSans-Bold'
        logger.info("Turkish fonts loaded successfully")
    except Exception as e:
        logger.error(f"Font loading error: {str(e)}")
        turkish_font = 'Helvetica'
        turkish_font_bold = 'Helvetica-Bold'
    
    # Define modern styles with Turkish font support
    styles = getSampleStyleSheet()
    
    # Title style with gradient effect simulation
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Title'],
        fontName=turkish_font_bold,
        fontSize=28,
        textColor=colors.HexColor('#1e40af'),  # Blue
        alignment=1,  # Center
        spaceAfter=8,
        leading=32
    )
    
    # Subtitle style
    subtitle_style = ParagraphStyle(
        'CustomSubtitle',
        parent=styles['Normal'],
        fontName=turkish_font,
        fontSize=11,
        textColor=colors.HexColor('#6b7280'),  # Gray
        alignment=1,
        spaceAfter=24
    )
    
    # Heading style
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading1'],
        fontName=turkish_font_bold,
        fontSize=16,
        textColor=colors.HexColor('#0ea5e9'),  # Cyan
        spaceAfter=12,
        spaceBefore=20,
        leading=20
    )
    
    # Body text style
    body_style = ParagraphStyle(
        'CustomBody',
        parent=styles['Normal'],
        fontName=turkish_font,
        fontSize=11,
        textColor=colors.HexColor('#1f2937'),  # Dark gray
        alignment=0,
        spaceAfter=8,
        leading=16
    )
    
    # Result badge style
    result_style = ParagraphStyle(
        'ResultBadge',
        parent=styles['Normal'],
        fontName=turkish_font_bold,
        fontSize=18,
        textColor=colors.HexColor('#059669'),  # Green
        alignment=1,
        spaceAfter=8,
        leading=22
    )
    
    story = []
    
    # === HEADER SECTION with colored box ===
    header_data = [
        [Paragraph('<b>DermaVision AI</b>', title_style)],
        [Paragraph('Yapay Zeka Destekli Cilt Analiz Raporu', subtitle_style)]
    ]
    
    header_table = Table(header_data, colWidths=[6.5*inch])
    header_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#eff6ff')),  # Light blue bg
        ('BOX', (0, 0), (-1, -1), 2, colors.HexColor('#3b82f6')),  # Blue border
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 16),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 16),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 0.3*inch))
    
    # === PATIENT INFO SECTION ===
    story.append(Paragraph('📋 Hasta Bilgileri', heading_style))
    
    patient_data = [
        [Paragraph('<b>Hasta Adı:</b>', body_style), Paragraph(user_name, body_style)],
        [Paragraph('<b>Analiz Tarihi:</b>', body_style), 
         Paragraph(analysis.timestamp.strftime('%d.%m.%Y %H:%M'), body_style)],
        [Paragraph('<b>Rapor ID:</b>', body_style), Paragraph(analysis.id, body_style)]
    ]
    
    patient_table = Table(patient_data, colWidths=[2*inch, 4.5*inch])
    patient_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f9fafb')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e5e7eb')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('LEFTPADDING', (0, 0), (-1, -1), 12),
    ]))
    story.append(patient_table)
    story.append(Spacer(1, 0.4*inch))
    
    # === ANALYSIS RESULTS SECTION ===
    story.append(Paragraph('🔬 Analiz Sonuçları', heading_style))
    
    # Skin type mapping in Turkish
    skin_type_turkish = {
        'dry': 'Kuru Cilt',
        'oily': 'Yağlı Cilt',
        'normal': 'Normal Cilt'
    }
    
    # Get skin type in Turkish
    detected_type = skin_type_turkish.get(analysis.skin_type, analysis.skin_type.capitalize())
    
    # Result badge with colored background
    result_box_data = [
        [Paragraph(f'<b>Tespit Edilen Cilt Tipi: {detected_type}</b>', result_style)],
        [Paragraph(f'<b>Güven Oranı: %{int(analysis.confidence * 100)}</b>', result_style)]
    ]
    
    # Color based on skin type
    skin_type_colors = {
        'dry': colors.HexColor('#fef3c7'),  # Yellow tint
        'oily': colors.HexColor('#dbeafe'),  # Blue tint
        'normal': colors.HexColor('#d1fae5')  # Green tint
    }
    bg_color = skin_type_colors.get(analysis.skin_type, colors.HexColor('#f3f4f6'))
    
    result_table = Table(result_box_data, colWidths=[6.5*inch])
    result_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), bg_color),
        ('BOX', (0, 0), (-1, -1), 2, colors.HexColor('#059669')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 16),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 16),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))
    story.append(result_table)
    story.append(Spacer(1, 0.3*inch))
    
    # === DETAILED ANALYSIS SECTION ===
    story.append(Paragraph('📊 Detaylı Analiz Dağılımı', heading_style))
    
    # Create probability data with modern styling
    prob_data = [
        [Paragraph('<b>Cilt Tipi</b>', body_style), Paragraph('<b>Olasılık</b>', body_style)]
    ]
    
    for skin_type, prob in analysis.probabilities.items():
        turkish_name = {
            'dry': 'Kuru Cilt',
            'oily': 'Yağlı Cilt',
            'normal': 'Normal Cilt'
        }.get(skin_type, skin_type)
        
        # Highlight the detected type
        if skin_type == analysis.skin_type:
            name_para = Paragraph(f'<b>{turkish_name} ✓</b>', body_style)
            prob_para = Paragraph(f'<b>%{round(prob * 100)}</b>', body_style)
        else:
            name_para = Paragraph(turkish_name, body_style)
            prob_para = Paragraph(f'%{round(prob * 100)}', body_style)
            
        prob_data.append([name_para, prob_para])
    
    prob_table = Table(prob_data, colWidths=[3.5*inch, 2*inch])
    prob_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0ea5e9')),  # Header bg
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), turkish_font_bold),
        ('FONTNAME', (0, 1), (-1, -1), turkish_font),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('TOPPADDING', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8fafc')),
        ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#ffffff'), colors.HexColor('#f8fafc')])
    ]))
    
    story.append(prob_table)
    story.append(Spacer(1, 0.4*inch))
    
    # === RECOMMENDATIONS SECTION ===
    story.append(Paragraph('💡 Öneriler ve Bakım', heading_style))
    
    # Recommendations based on skin type
    recommendations_text = {
        'dry': 'Cildiniz kuru tip bir cilt. Nemlendirici içerikli ürünler kullanmanız ve bol su tüketmeniz önerilir. Hyalüronik asit ve seramid içeren ürünleri tercih edebilirsiniz.',
        'oily': 'Cildiniz yağlı tip bir cilt. Yağsız, matlaştırıcı ürünler kullanmanız önerilir. Salisilik asit içeren temizleyiciler tercih edebilirsiniz. Gözenek bakımına önem verin.',
        'normal': 'Cildiniz normal tip bir cilt. Mevcut dengeyi korumak ve sağlıklı görünümü sürdürmek önemli. Düzenli nemle ndirme ve güneş koruma kullanımını ihmal etmeyin.'
    }
    
    recommendation_text = recommendations_text.get(analysis.skin_type, 'Cilt bakımınıza özen gösterin.')
    
    rec_data = [[Paragraph(recommendation_text, body_style)]]
    rec_table = Table(rec_data, colWidths=[6.5*inch])
    rec_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#fef3c7')),  # Light yellow
        ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#f59e0b')),  # Orange border
        ('TOPPADDING', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('LEFTPADDING', (0, 0), (-1, -1), 12),
        ('RIGHTPADDING', (0, 0), (-1, -1), 12),
    ]))
    story.append(rec_table)
    story.append(Spacer(1, 0.3*inch))
    
    # === PRODUCT RECOMMENDATIONS (if available) ===
    if 'products' in analysis.recommendations and analysis.recommendations['products']:
        story.append(Paragraph('🌟 Önerilen Ürünler', heading_style))
        
        for i, product in enumerate(analysis.recommendations['products'][:3], 1):
            # Handle both string and dict product formats
            if isinstance(product, dict):
                product_text = f"<b>{i}. {product.get('name', 'Ürün')}</b><br/>{product.get('description', '')}"
            else:
                # Handle string format (from SKIN_RECOMMENDATIONS)
                product_text = f"<b>{i}. {product}</b>"
            story.append(Paragraph(product_text, body_style))
            story.append(Spacer(1, 0.15*inch))
    
    # === PRODUCT RECOMMENDATIONS FROM DATABASE (if available) ===
    if 'product_recommendations' in analysis.recommendations and analysis.recommendations['product_recommendations']:
        story.append(Paragraph('🌟 Önerilen Ürünler (Veritabanı)', heading_style))
        
        for i, product in enumerate(analysis.recommendations['product_recommendations'][:3], 1):
            # These should be dict format from database
            if isinstance(product, dict):
                product_text = f"<b>{i}. {product.get('name', 'Ürün')}</b><br/>{product.get('description', '')}"
                story.append(Paragraph(product_text, body_style))
                story.append(Spacer(1, 0.15*inch))
    
    story.append(Spacer(1, 0.4*inch))
    
    # === FOOTER / DISCLAIMER ===
    disclaimer_style = ParagraphStyle(
        'Disclaimer',
        parent=styles['Normal'],
        fontName=turkish_font,
        fontSize=9,
        textColor=colors.HexColor('#6b7280'),
        alignment=1,
        leading=12
    )
    
    disclaimer_data = [[
        Paragraph('📝 <b>Önemli Not:</b> Bu rapor yapay zeka destekli bir analiz sonucudur. '
                  'Kesin teşhis için mutlaka bir dermatoloji uzmanına danışınız. '
                  'DermaVision AI, medikal tavsiye yerine geçmez.', disclaimer_style)
    ]]
    
    disclaimer_table = Table(disclaimer_data, colWidths=[6.5*inch])
    disclaimer_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#fef2f2')),  # Light red
        ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#ef4444')),  # Red border
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('LEFTPADDING', (0, 0), (-1, -1), 12),
        ('RIGHTPADDING', (0, 0), (-1, -1), 12),
    ]))
    story.append(disclaimer_table)
    
    # Build PDF
    doc.build(story)
    buffer.seek(0)
    return buffer

async def download_file(url: str, destination: Path) -> None:
    """Download file from URL to destination"""
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            if response.status == 200:
                async with aiofiles.open(destination, 'wb') as f:
                    async for chunk in response.content.iter_chunked(8192):
                        await f.write(chunk)
            else:
                raise HTTPException(status_code=500, detail=f"Failed to download file: {response.status}")

async def load_skin_model():
    """Load the skin analysis model and metadata"""
    global model, meta, val_transform, idx_to_class
    
    try:
        # Create models directory
        models_dir = ROOT_DIR / "models"
        models_dir.mkdir(exist_ok=True)
        
        meta_path = models_dir / "vit_b16_skin_meta.json"
        model_path = models_dir / "vit_b16_skin_state_dict.pth"
        
        # Download files if they don't exist
        if not meta_path.exists():
            logger.info("Downloading metadata file...")
            await download_file(
                "https://customer-assets.emergentagent.com/job_dermavision/artifacts/ddujbajp_vit_b16_skin_meta.json",
                meta_path
            )
        
        if not model_path.exists():
            logger.info("Downloading model file (this may take a while)...")
            await download_file(
                "https://customer-assets.emergentagent.com/job_dermavision/artifacts/o2vspe0s_vit_b16_skin_state_dict.pth",
                model_path
            )
        
        # Load metadata
        with open(meta_path, "r") as f:
            meta = json.load(f)
        
        # Setup model architecture
        model = vit_b_16(weights=None)
        in_ftrs = model.heads.head.in_features
        model.heads.head = torch.nn.Linear(in_ftrs, len(meta["class_to_idx"]))
        
        # Load model weights
        state = torch.load(model_path, map_location=device)
        model.load_state_dict(state)
        model.to(device).eval()
        
        # Setup transform
        val_transform = transforms.Compose([
            transforms.ToPILImage(),
            transforms.Resize((meta["img_size"], meta["img_size"]),
                              interpolation=transforms.InterpolationMode.BICUBIC),
            transforms.ToTensor(),
            transforms.Normalize(mean=meta["normalize_mean"], std=meta["normalize_std"]),
        ])
        
        # Create idx to class mapping
        idx_to_class = {int(k): v for k, v in meta["idx_to_class"].items()}
        
        logger.info("Skin analysis model loaded successfully")
        
    except Exception as e:
        logger.error(f"Error loading model: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to load model: {str(e)}")

def predict_skin_type(image_bytes: bytes) -> tuple:
    """Predict skin type from image bytes"""
    try:
        # Open and process image
        img = Image.open(BytesIO(image_bytes)).convert("RGB")
        img = ImageOps.exif_transpose(img)
        
        # Transform image
        x = val_transform(np.array(img)).unsqueeze(0).to(device)
        
        # Make prediction
        with torch.no_grad():
            logits = model(x)
            probs = F.softmax(logits, dim=1).cpu().numpy()[0]
            pred_idx = int(probs.argmax())
            pred_label = idx_to_class[pred_idx]
        
        # Convert probabilities to dict
        prob_dict = {idx_to_class[i]: float(prob) for i, prob in enumerate(probs)}
        
        return pred_label, float(probs[pred_idx]), prob_dict
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Prediction failed: {str(e)}")

async def seed_initial_recommendations():
    """Seed database with initial product recommendations"""
    try:
        initial_recommendations = [
            {
                "id": "rec_cleanser_cerave",
                "name": "CeraVe Nemlendirici Temizleyici",
                "description": "Ceramid içeren, hassas ciltler için geliştirilmiş gentle temizleyici",
                "skin_types": ["dry", "normal"],
                "category": "cleanser",
                "brand": "CeraVe",
                "price_range": "₺80-120",
                "ingredients": ["Ceramidler", "Hyaluronik Asit", "Niacinamide"],
                "benefits": ["Nem bariyerini korur", "24 saat nemlendirme", "Paraben free"],
                "usage_instructions": "Nemli cilde uygulayın, nazikçe masaj yapın ve ılık suyla durulayın.",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "active": True
            },
            {
                "id": "rec_cleanser_laroche",
                "name": "La Roche Posay Effaclar Gel",
                "description": "Yağlı ve akneye eğilimli ciltler için temizleyici jel",
                "skin_types": ["oily"],
                "category": "cleanser",
                "brand": "La Roche Posay",
                "price_range": "₺90-130",
                "ingredients": ["Zinc Pidolate", "Thermal Spring Water"],
                "benefits": ["Sebum kontrolü", "Gözenek temizliği", "pH dengeleyici"],
                "usage_instructions": "Sabah ve akşam nemli cilde uygulayın, köpürtün ve durulayın.",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "active": True
            },
            {
                "id": "rec_serum_ordinary",
                "name": "The Ordinary Hyaluronic Acid 2% + B5",
                "description": "Yoğun nemlendirme sağlayan hyaluronik asit serumu",
                "skin_types": ["dry", "normal", "oily"],
                "category": "serum",
                "brand": "The Ordinary",
                "price_range": "₺60-90",
                "ingredients": ["Hyaluronic Acid", "Vitamin B5", "Sodium Hyaluronate"],
                "benefits": ["Yoğun nemlendirme", "Cildi dolgunlaştırır", "Her cilt tipine uygun"],
                "usage_instructions": "Temiz cilde birkaç damla uygulayın, nemlendirici öncesi kullanın.",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "active": True
            },
            {
                "id": "rec_moisturizer_nivea",
                "name": "Nivea Soft Nemlendirici Krem",
                "description": "Günlük kullanım için hafif dokulu nemlendirici",
                "skin_types": ["normal", "dry"],
                "category": "moisturizer",
                "brand": "Nivea",
                "price_range": "₺25-40",
                "ingredients": ["Jojoba Oil", "Vitamin E"],
                "benefits": ["24 saat nemlendirme", "Hızlı emilim", "Yapışkan his yok"],
                "usage_instructions": "Temiz ve kuru cilde nazikçe uygulayın, masaj yapın.",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "active": True
            },
            {
                "id": "rec_sunscreen_vichy",
                "name": "Vichy Capital Soleil SPF 50+",
                "description": "Yüksek koruma faktörlü güneş kremi",
                "skin_types": ["normal", "oily", "dry"],
                "category": "sunscreen",
                "brand": "Vichy",
                "price_range": "₺120-160",
                "ingredients": ["Mexoryl SX", "Mexoryl XL", "Thermal Water"],
                "benefits": ["UVA/UVB koruması", "Su geçirmez", "Beyaz iz bırakmaz"],
                "usage_instructions": "Güneşe çıkmadan 30 dk önce cilde uygulayın, 2 saatte bir yenileyin.",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "active": True
            },
            {
                "id": "rec_toner_pixi",
                "name": "Pixi Glow Tonic",
                "description": "Glikolik asit içeren aydınlatıcı toner",
                "skin_types": ["oily", "normal"],
                "category": "toner",
                "brand": "Pixi",
                "price_range": "₺180-220",
                "ingredients": ["Glycolic Acid", "Aloe Vera", "Ginseng"],
                "benefits": ["Cilt dokusunu iyileştirir", "Gözenekleri temizler", "Parlaklık verir"],
                "usage_instructions": "Akşam temizlik sonrası pamuk ile cilde uygulayın, günde 1 kez.",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "active": True
            }
        ]
        
        await db.product_recommendations.insert_many(initial_recommendations)
        logger.info(f"Seeded {len(initial_recommendations)} initial product recommendations")
        
    except Exception as e:
        logger.error(f"Error seeding recommendations: {str(e)}")

# Authentication Routes
@api_router.post("/register", response_model=TokenResponse)
async def register(user_data: UserRegister):
    """Register a new user"""
    # Check if user already exists
    existing_user = await db.users.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(status_code=400, detail="Bu email adresi zaten kayıtlı")
    
    # Create new user
    hashed_password = hash_password(user_data.password)
    new_user = User(
        email=user_data.email,
        full_name=user_data.full_name
    )
    
    # Save to database
    user_dict = new_user.dict()
    user_dict["hashed_password"] = hashed_password
    
    await db.users.insert_one(user_dict)
    
    # Create token
    access_token = create_access_token(data={"sub": user_data.email})
    
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse(**new_user.dict())
    )

@api_router.post("/login", response_model=TokenResponse)
async def login(user_data: UserLogin):
    """Login user"""
    # Find user
    user = await db.users.find_one({"email": user_data.email})
    if not user or not verify_password(user_data.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="Geçersiz email veya şifre")
    
    # Update last login
    await db.users.update_one(
        {"email": user_data.email},
        {"$set": {"last_login": datetime.now(timezone.utc)}}
    )
    
    # Create token
    access_token = create_access_token(data={"sub": user_data.email})
    
    # Clean MongoDB document for Pydantic
    if '_id' in user:
        del user['_id']
    
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse(**user)
    )

@api_router.get("/me", response_model=UserResponse)
async def get_current_user_info(current_user: dict = Depends(get_current_user)):
    """Get current user information"""
    # Clean MongoDB document for Pydantic
    user_data = current_user.copy()
    if '_id' in user_data:
        del user_data['_id']
    return UserResponse(**user_data)

@api_router.get("/dashboard", response_model=DashboardStats)
async def get_dashboard_stats(current_user: dict = Depends(get_current_user)):
    """Get dashboard statistics"""
    user_id = current_user["id"]
    
    # Get analysis count
    total_analyses = await db.skin_analyses.count_documents({"user_id": user_id})
    
    # Get recent analyses
    recent_analyses_cursor = db.skin_analyses.find(
        {"user_id": user_id}
    ).sort("timestamp", -1).limit(5)
    
    recent_analyses = await recent_analyses_cursor.to_list(5)
    # Clean MongoDB documents for Pydantic
    cleaned_analyses = []
    for analysis in recent_analyses:
        clean_analysis = clean_mongo_doc(analysis)
        cleaned_analyses.append(SkinAnalysisResult(**clean_analysis))
    recent_analyses = cleaned_analyses
    
    return DashboardStats(
        total_analyses=total_analyses,
        credits_remaining=current_user["credits_remaining"],
        package_type=current_user["package_type"],
        recent_analyses=recent_analyses
    )

# Skin Analysis Routes
@api_router.post("/analyze-skin", response_model=SkinAnalysisResult)
async def analyze_skin(file: UploadFile = File(...), current_user: dict = Depends(get_current_user)):
    """Analyze uploaded skin image"""
    
    # Check if user has credits
    if current_user["credits_remaining"] <= 0:
        raise HTTPException(status_code=400, detail="Kredileriniz tükendi. Lütfen paket yükseltmesi yapın.")
    
    # Validate file type
    if not file.content_type.startswith('image/'):
        raise HTTPException(status_code=400, detail="Sadece resim dosyaları kabul edilir")
    
    # Check if model is loaded
    if model is None:
        raise HTTPException(status_code=500, detail="Model henüz yüklenmedi")
    
    try:
        # Read image bytes
        image_bytes = await file.read()
        
        # Predict skin type
        skin_type, confidence, probabilities = predict_skin_type(image_bytes)
        
        # Get static recommendations
        static_recommendations = SKIN_RECOMMENDATIONS.get(skin_type, {})
        
        # Get dynamic product recommendations from database
        product_recommendations = []
        try:
            if recommendation_engine:
                product_recommendations = await recommendation_engine.get_personalized_recommendations(
                    current_user["id"], skin_type, confidence
                )
        except Exception as e:
            logger.warning(f"Product recommendations failed: {str(e)}")
            product_recommendations = []
        
        # Combine both recommendation types
        recommendations = static_recommendations.copy()
        if product_recommendations:
            recommendations["product_recommendations"] = product_recommendations[:4]  # Limit to top 4
        
        # Convert image to base64 for PDF generation (if user has standard/premium)
        image_data = None
        if current_user["package_type"] in ["standard", "premium"]:
            image_data = base64.b64encode(image_bytes).decode('utf-8')
        
        # Create result
        result = SkinAnalysisResult(
            user_id=current_user["id"],
            skin_type=skin_type,
            confidence=confidence,
            probabilities=probabilities,
            recommendations=recommendations,
            image_data=image_data
        )
        
        # Save to database - convert to dict and ensure proper serialization
        result_dict = result.dict()
        result_dict['timestamp'] = result_dict['timestamp'].isoformat() if isinstance(result_dict['timestamp'], datetime) else result_dict['timestamp']
        insert_result = await db.skin_analyses.insert_one(result_dict)
        
        # Deduct credit
        await db.users.update_one(
            {"id": current_user["id"]},
            {"$inc": {"credits_remaining": -1}}
        )
        
        # Return original result (without MongoDB _id)
        return result
        
    except Exception as e:
        logger.error(f"Analysis error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Analiz hatası: {str(e)}")

@api_router.get("/analysis-history", response_model=List[SkinAnalysisResult])
async def get_analysis_history(current_user: dict = Depends(get_current_user)):
    """Get user's analysis history"""
    try:
        analyses = await db.skin_analyses.find(
            {"user_id": current_user["id"]}
        ).sort("timestamp", -1).limit(50).to_list(50)
        # Clean MongoDB documents for Pydantic
        cleaned_analyses = []
        for analysis in analyses:
            clean_analysis = clean_mongo_doc(analysis)
            cleaned_analyses.append(SkinAnalysisResult(**clean_analysis))
        return cleaned_analyses
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Geçmiş alınamadı: {str(e)}")

@api_router.get("/analysis/{analysis_id}/pdf")
async def download_analysis_pdf(analysis_id: str, token: str = None, current_user: dict = Depends(get_current_user)):
    """Download PDF report for specific analysis"""
    
    # Check if user has access to PDF feature
    if current_user["package_type"] == "demo":
        raise HTTPException(status_code=403, detail="PDF raporu için Standart veya Premium paket gereklidir")
    
    # Get analysis
    analysis_doc = await db.skin_analyses.find_one({
        "id": analysis_id,
        "user_id": current_user["id"]
    })
    
    if not analysis_doc:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı")
    
    # Clean MongoDB document for Pydantic
    if '_id' in analysis_doc:
        del analysis_doc['_id']
    analysis = SkinAnalysisResult(**analysis_doc)
    
    try:
        # Generate PDF
        pdf_buffer = generate_pdf_report(analysis, current_user["full_name"])
        pdf_content = pdf_buffer.getvalue()
        
        logger.info(f"Generated PDF size: {len(pdf_content)} bytes for analysis {analysis_id}")
        
        # Return PDF with proper headers
        return StreamingResponse(
            BytesIO(pdf_content),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename=dermavision_analiz_{analysis_id[:8]}.pdf",
                "Content-Length": str(len(pdf_content)),
                "Cache-Control": "no-cache",
                "Access-Control-Expose-Headers": "Content-Disposition"
            }
        )
        
    except Exception as e:
        logger.error(f"PDF generation error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"PDF oluşturulamadı: {str(e)}")

# Payment Routes
# ====== STRIPE PAYMENT ENDPOINTS ======

@api_router.post("/payment/create-checkout")
async def create_checkout_session(
    package_request: PaymentRequest, 
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    """Create Stripe checkout session for package purchase"""
    try:
        # Get frontend origin from request
        origin = request.headers.get("origin", "http://localhost:3000")
        
        # Initialize Stripe service with dynamic webhook URL
        host_url = str(request.base_url).rstrip('/')
        webhook_url = f"{host_url}/api/webhook/stripe"
        stripe_api_key = os.environ.get('STRIPE_API_KEY', 'sk_test_emergent')
        stripe_svc = StripeService(api_key=stripe_api_key, webhook_url=webhook_url)
        
        # Build success and cancel URLs
        success_url = f"{origin}/payment-success?session_id={{CHECKOUT_SESSION_ID}}"
        cancel_url = f"{origin}/payment-cancel"
        
        # Create checkout session
        session = await stripe_svc.create_checkout_session(
            package_id=package_request.package_type,
            user_id=current_user["id"],
            user_email=current_user["email"],
            success_url=success_url,
            cancel_url=cancel_url
        )
        
        # Get package info
        package_info = StripeService.get_package_info(package_request.package_type)
        
        # Create payment transaction record
        transaction = {
            "session_id": session.session_id,
            "user_id": current_user["id"],
            "user_email": current_user["email"],
            "package_id": package_request.package_type,
            "package_name": package_info["name"],
            "amount": package_info["price"],
            "currency": package_info["currency"],
            "credits": package_info["credits"],
            "payment_status": "pending",
            "status": "initiated",
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        
        await db.payment_transactions.insert_one(transaction)
        
        logger.info(f"Created checkout session {session.session_id} for user {current_user['id']}")
        
        return {
            "success": True,
            "checkout_url": session.url,
            "session_id": session.session_id
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Checkout creation error: {str(e)}")
        raise HTTPException(status_code=500, detail="Ödeme oturumu oluşturulamadı")

@api_router.get("/payment/checkout-status/{session_id}")
async def get_checkout_status(
    session_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    """Get Stripe checkout session status"""
    try:
        # Initialize Stripe service
        host_url = str(request.base_url).rstrip('/')
        webhook_url = f"{host_url}/api/webhook/stripe"
        stripe_api_key = os.environ.get('STRIPE_API_KEY', 'sk_test_emergent')
        stripe_svc = StripeService(api_key=stripe_api_key, webhook_url=webhook_url)
        
        # Get checkout status from Stripe
        status = await stripe_svc.get_checkout_status(session_id)
        
        # Check if we've already processed this payment
        transaction = await db.payment_transactions.find_one({"session_id": session_id})
        
        if not transaction:
            raise HTTPException(status_code=404, detail="Ödeme kaydı bulunamadı")
        
        # If payment is successful and not yet processed
        if status.payment_status == "paid" and transaction["payment_status"] != "paid":
            # Update user package and credits
            package_id = status.metadata.get("package_id")
            credits = int(status.metadata.get("credits", 0))
            
            await db.users.update_one(
                {"id": current_user["id"]},
                {
                    "$set": {
                        "package_type": package_id,
                        "credits_remaining": credits
                    }
                }
            )
            
            # Update transaction record
            await db.payment_transactions.update_one(
                {"session_id": session_id},
                {
                    "$set": {
                        "payment_status": "paid",
                        "status": "completed",
                        "completed_at": datetime.now(timezone.utc).isoformat()
                    }
                }
            )
            
            logger.info(f"Payment successful for user {current_user['id']}, package {package_id}, {credits} credits added")
        
        return {
            "status": status.status,
            "payment_status": status.payment_status,
            "amount_total": status.amount_total / 100,  # Convert from cents
            "currency": status.currency,
            "metadata": status.metadata
        }
        
    except Exception as e:
        logger.error(f"Checkout status error: {str(e)}")
        raise HTTPException(status_code=500, detail="Ödeme durumu alınamadı")

@api_router.post("/webhook/stripe")
async def stripe_webhook(request: Request):
    """Handle Stripe webhook events"""
    try:
        # Get raw body and signature
        body = await request.body()
        signature = request.headers.get("Stripe-Signature")
        
        if not signature:
            raise HTTPException(status_code=400, detail="Missing Stripe-Signature header")
        
        # Initialize Stripe service
        host_url = str(request.base_url).rstrip('/')
        webhook_url = f"{host_url}/api/webhook/stripe"
        stripe_api_key = os.environ.get('STRIPE_API_KEY', 'sk_test_emergent')
        stripe_svc = StripeService(api_key=stripe_api_key, webhook_url=webhook_url)
        
        # Handle webhook
        event = await stripe_svc.handle_webhook(body, signature)
        
        logger.info(f"Webhook received: {event['event_type']} for session {event['session_id']}")
        
        # Update transaction record based on event
        if event['payment_status'] in ['paid', 'complete']:
            transaction = await db.payment_transactions.find_one({"session_id": event['session_id']})
            
            if transaction and transaction.get("payment_status") != "paid":
                # Update user credits
                user_id = event['metadata'].get('user_id')
                package_id = event['metadata'].get('package_id')
                credits = int(event['metadata'].get('credits', 0))
                
                await db.users.update_one(
                    {"id": user_id},
                    {
                        "$set": {
                            "package_type": package_id,
                            "credits_remaining": credits
                        }
                    }
                )
                
                # Update transaction
                await db.payment_transactions.update_one(
                    {"session_id": event['session_id']},
                    {
                        "$set": {
                            "payment_status": "paid",
                            "status": "completed",
                            "completed_at": datetime.now(timezone.utc).isoformat()
                        }
                    }
                )
                
                logger.info(f"Webhook processed: User {user_id} upgraded to {package_id} with {credits} credits")
        
        return {"status": "success"}
        
    except Exception as e:
        logger.error(f"Webhook error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

# Package Management Routes (Updated)
@api_router.post("/upgrade-package/{package_type}")
async def upgrade_package(package_type: PackageType, current_user: dict = Depends(get_current_user)):
    """Direct package upgrade (for admin use)"""
    if package_type == PackageType.DEMO:
        raise HTTPException(status_code=400, detail="Demo paketine geçiş yapılamaz")
    
    # Update user package directly (admin function)
    await db.users.update_one(
        {"id": current_user["id"]},
        {
            "$set": {
                "package_type": package_type,
                "credits_remaining": PACKAGE_CREDITS[package_type]
            }
        }
    )
    
    return {"message": f"Paket {package_type.value} olarak güncellendi", "credits": PACKAGE_CREDITS[package_type]}

# Admin Routes
@api_router.get("/admin/dashboard")
async def get_admin_dashboard(current_user: dict = Depends(get_current_user)):
    """Get admin dashboard statistics"""
    # Check if user is admin (you can add admin role check here)
    if current_user.get("email") not in ["admin@dermavision.ai", "muratsimsek003@gmail.com"]:  # Replace with actual admin emails
        raise HTTPException(status_code=403, detail="Admin yetkisi gerekli")
    
    stats = await admin_service.get_dashboard_stats()
    return stats

@api_router.get("/admin/users")
async def get_admin_users(skip: int = 0, limit: int = 50, current_user: dict = Depends(get_current_user)):
    """Get users list for admin"""
    if current_user.get("email") not in ["admin@dermavision.ai", "muratsimsek003@gmail.com"]:
        raise HTTPException(status_code=403, detail="Admin yetkisi gerekli")
    
    users = await admin_service.get_users_list(skip, limit)
    return users

@api_router.get("/admin/user/{user_id}")
async def get_admin_user_details(user_id: str, current_user: dict = Depends(get_current_user)):
    """Get detailed user information"""
    if current_user.get("email") not in ["admin@dermavision.ai", "muratsimsek003@gmail.com"]:
        raise HTTPException(status_code=403, detail="Admin yetkisi gerekli")
    
    user = await admin_service.get_user_details(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
    
    return user

@api_router.put("/admin/user/{user_id}/package")
async def update_user_package_admin(user_id: str, update_data: AdminUserUpdate, current_user: dict = Depends(get_current_user)):
    """Update user package (admin only)"""
    if current_user.get("email") not in ["admin@dermavision.ai", "muratsimsek003@gmail.com"]:
        raise HTTPException(status_code=403, detail="Admin yetkisi gerekli")
    
    success = await admin_service.update_user_package(user_id, update_data.package_type, update_data.credits_remaining)
    if success:
        return {"message": "Kullanıcı paketi güncellendi"}
    else:
        raise HTTPException(status_code=400, detail="Güncelleme başarısız")

@api_router.get("/admin/logs")
async def get_admin_logs(skip: int = 0, limit: int = 100, current_user: dict = Depends(get_current_user)):
    """Get system logs"""
    if current_user.get("email") not in ["admin@dermavision.ai", "muratsimsek003@gmail.com"]:
        raise HTTPException(status_code=403, detail="Admin yetkisi gerekli")
    
    logs = await admin_service.get_system_logs(skip, limit)
    return logs

# Product Recommendations Routes
@api_router.post("/admin/recommendations")
async def create_product_recommendation(recommendation: ProductRecommendationCreate, current_user: dict = Depends(get_current_user)):
    """Create new product recommendation"""
    if current_user.get("email") not in ["admin@dermavision.ai", "muratsimsek003@gmail.com"]:
        raise HTTPException(status_code=403, detail="Admin yetkisi gerekli")
    
    rec_id = await admin_service.create_product_recommendation(recommendation.dict())
    if rec_id:
        return {"message": "Ürün önerisi oluşturuldu", "id": rec_id}
    else:
        raise HTTPException(status_code=400, detail="Ürün önerisi oluşturulamadı")

@api_router.get("/admin/recommendations")
async def get_all_product_recommendations(current_user: dict = Depends(get_current_user)):
    """Get all product recommendations for admin"""
    if current_user.get("email") not in ["admin@dermavision.ai", "muratsimsek003@gmail.com"]:
        raise HTTPException(status_code=403, detail="Admin yetkisi gerekli")
    
    recommendations = await admin_service.get_product_recommendations()
    return recommendations

@api_router.put("/admin/recommendations/{recommendation_id}")
async def update_product_recommendation(
    recommendation_id: str, 
    recommendation: ProductRecommendationCreate, 
    current_user: dict = Depends(get_current_user)
):
    """Update product recommendation"""
    if current_user.get("email") not in ["admin@dermavision.ai", "muratsimsek003@gmail.com"]:
        raise HTTPException(status_code=403, detail="Admin yetkisi gerekli")
    
    success = await admin_service.update_product_recommendation(recommendation_id, recommendation.dict())
    if success:
        return {"message": "Ürün önerisi güncellendi"}
    else:
        raise HTTPException(status_code=400, detail="Güncelleme başarısız")

@api_router.delete("/admin/recommendations/{recommendation_id}")
async def delete_product_recommendation(recommendation_id: str, current_user: dict = Depends(get_current_user)):
    """Delete product recommendation"""
    if current_user.get("email") not in ["admin@dermavision.ai", "muratsimsek003@gmail.com"]:
        raise HTTPException(status_code=403, detail="Admin yetkisi gerekli")
    
    success = await admin_service.delete_product_recommendation(recommendation_id)
    if success:
        return {"message": "Ürün önerisi silindi"}
    else:
        raise HTTPException(status_code=400, detail="Silme başarısız")

@api_router.get("/recommendations/{skin_type}")
async def get_recommendations(skin_type: str, current_user: dict = Depends(get_current_user)):
    """Get personalized product recommendations"""
    try:
        # Get user's latest analysis for confidence score
        latest_analysis = await db.skin_analyses.find_one(
            {"user_id": current_user["id"]},
            sort=[("timestamp", -1)]
        )
        
        confidence = latest_analysis.get("confidence", 0.8) if latest_analysis else 0.8
        
        recommendations = await recommendation_engine.get_personalized_recommendations(
            current_user["id"], skin_type, confidence
        )
        
        return recommendations
    except Exception as e:
        logger.error(f"Get recommendations error: {str(e)}")
        raise HTTPException(status_code=500, detail="Öneriler alınamadı")

@api_router.post("/recommendations/{recommendation_id}/interact")
async def track_recommendation_interaction(
    recommendation_id: str, 
    interaction_type: str,
    current_user: dict = Depends(get_current_user)
):
    """Track user interaction with recommendations"""
    await recommendation_engine.track_recommendation_interaction(
        current_user["id"], recommendation_id, interaction_type
    )
    return {"message": "Etkileşim kaydedildi"}

@api_router.get("/recommendations/trending")
async def get_trending_products():
    """Get trending products"""
    trending = await recommendation_engine.get_trending_products()
    return trending

# General Routes
@api_router.get("/")
async def root():
    return {"message": "DermaVision AI - Cilt Analizi Sistemi"}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    global admin_service, recommendation_engine, iyzico_service
    
    # Initialize services
    admin_service = AdminService(db)
    recommendation_engine = RecommendationEngine(db)
    
    # Initialize Iyzico service
    iyzico_api_key = os.environ.get('IYZICO_API_KEY')
    iyzico_secret_key = os.environ.get('IYZICO_SECRET_KEY')
    iyzico_base_url = os.environ.get('IYZICO_BASE_URL')
    iyzico_service = IyzicoService(iyzico_api_key, iyzico_secret_key, iyzico_base_url)
    
    # Load ML model
    await load_skin_model()
    
    # Seed initial product recommendations if collection is empty
    existing_recs = await db.product_recommendations.count_documents({})
    if existing_recs == 0:
        await seed_initial_recommendations()

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
