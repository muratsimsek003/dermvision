#!/usr/bin/env python3
"""
DermaVision AI Backend Testing Suite
Focus: Turkish character support in PDF generation and core functionality
"""

import requests
import json
import os
import base64
from io import BytesIO
from PIL import Image
import time
from datetime import datetime

# Get backend URL from frontend .env
def get_backend_url():
    try:
        with open('/app/frontend/.env', 'r') as f:
            for line in f:
                if line.startswith('REACT_APP_BACKEND_URL='):
                    return line.split('=')[1].strip()
    except:
        pass
    return "https://dermify.preview.emergentagent.com"

BASE_URL = get_backend_url()
API_URL = f"{BASE_URL}/api"

class DermaVisionTester:
    def __init__(self):
        self.session = requests.Session()
        self.auth_token = None
        self.user_data = None
        self.analysis_id = None
        
    def log(self, message, level="INFO"):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] [{level}] {message}")
        
    def create_test_image(self):
        """Create a simple test image for skin analysis"""
        # Create a simple RGB image (face-like)
        img = Image.new('RGB', (224, 224), color=(220, 180, 140))  # Skin tone
        buffer = BytesIO()
        img.save(buffer, format='JPEG')
        buffer.seek(0)
        return buffer.getvalue()
    
    def test_user_registration_turkish(self):
        """Test user registration with Turkish characters"""
        self.log("Testing user registration with Turkish name...")
        
        turkish_user = {
            "email": "ahmet.sahin.ozturk@test.com",
            "password": "TestPassword123!",
            "full_name": "Ahmet Şahin Öztürk"  # Turkish characters: ş, Ö
        }
        
        try:
            response = self.session.post(f"{API_URL}/register", json=turkish_user)
            
            if response.status_code == 200:
                data = response.json()
                self.auth_token = data.get('access_token')
                self.user_data = data.get('user')
                
                # Set authorization header
                self.session.headers.update({
                    'Authorization': f'Bearer {self.auth_token}'
                })
                
                self.log(f"✅ Registration successful for: {self.user_data['full_name']}")
                self.log(f"User ID: {self.user_data['id']}")
                self.log(f"Package: {self.user_data['package_type']}")
                self.log(f"Credits: {self.user_data['credits_remaining']}")
                return True
            else:
                self.log(f"❌ Registration failed: {response.status_code} - {response.text}", "ERROR")
                return False
                
        except Exception as e:
            self.log(f"❌ Registration error: {str(e)}", "ERROR")
            return False
    
    def test_login_turkish(self):
        """Test login with Turkish user"""
        self.log("Testing login with Turkish user...")
        
        login_data = {
            "email": "ahmet.sahin.ozturk@test.com",
            "password": "TestPassword123!"
        }
        
        try:
            response = self.session.post(f"{API_URL}/login", json=login_data)
            
            if response.status_code == 200:
                data = response.json()
                self.auth_token = data.get('access_token')
                self.user_data = data.get('user')
                
                # Set authorization header
                self.session.headers.update({
                    'Authorization': f'Bearer {self.auth_token}'
                })
                
                self.log(f"✅ Login successful for: {self.user_data['full_name']}")
                return True
            else:
                self.log(f"❌ Login failed: {response.status_code} - {response.text}", "ERROR")
                return False
                
        except Exception as e:
            self.log(f"❌ Login error: {str(e)}", "ERROR")
            return False
    
    def test_dashboard_data(self):
        """Test dashboard endpoint"""
        self.log("Testing dashboard data...")
        
        try:
            response = self.session.get(f"{API_URL}/dashboard")
            
            if response.status_code == 200:
                data = response.json()
                self.log(f"✅ Dashboard data retrieved successfully")
                self.log(f"Total analyses: {data.get('total_analyses', 0)}")
                self.log(f"Credits remaining: {data.get('credits_remaining', 0)}")
                self.log(f"Package type: {data.get('package_type', 'unknown')}")
                self.log(f"Recent analyses count: {len(data.get('recent_analyses', []))}")
                return True
            else:
                self.log(f"❌ Dashboard failed: {response.status_code} - {response.text}", "ERROR")
                return False
                
        except Exception as e:
            self.log(f"❌ Dashboard error: {str(e)}", "ERROR")
            return False
    
    def test_skin_analysis(self):
        """Test skin analysis with image upload"""
        self.log("Testing skin analysis...")
        
        try:
            # Create test image
            image_data = self.create_test_image()
            
            # Prepare multipart form data
            files = {
                'file': ('test_face.jpg', image_data, 'image/jpeg')
            }
            
            response = self.session.post(f"{API_URL}/analyze-skin", files=files)
            
            if response.status_code == 200:
                data = response.json()
                self.analysis_id = data.get('id')
                
                self.log(f"✅ Skin analysis successful")
                self.log(f"Analysis ID: {self.analysis_id}")
                self.log(f"Detected skin type: {data.get('skin_type')}")
                self.log(f"Confidence: {data.get('confidence', 0):.2%}")
                
                # Check probabilities
                probabilities = data.get('probabilities', {})
                self.log("Probabilities:")
                for skin_type, prob in probabilities.items():
                    self.log(f"  {skin_type}: {prob:.2%}")
                
                # Check recommendations
                recommendations = data.get('recommendations', {})
                if recommendations:
                    self.log(f"Recommendations available: {list(recommendations.keys())}")
                
                return True
            else:
                self.log(f"❌ Skin analysis failed: {response.status_code} - {response.text}", "ERROR")
                return False
                
        except Exception as e:
            self.log(f"❌ Skin analysis error: {str(e)}", "ERROR")
            return False
    
    def test_analysis_history(self):
        """Test analysis history endpoint"""
        self.log("Testing analysis history...")
        
        try:
            response = self.session.get(f"{API_URL}/analysis-history")
            
            if response.status_code == 200:
                data = response.json()
                self.log(f"✅ Analysis history retrieved successfully")
                self.log(f"Total analyses in history: {len(data)}")
                
                # Check for serialization issues
                for analysis in data:
                    if 'timestamp' in analysis:
                        timestamp = analysis['timestamp']
                        self.log(f"Timestamp format: {timestamp}")
                        # Verify it's a proper ISO string
                        try:
                            datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                            self.log("✅ Timestamp is properly formatted ISO string")
                        except:
                            self.log("❌ Timestamp format issue detected", "ERROR")
                    break  # Just check first one
                
                return True
            else:
                self.log(f"❌ Analysis history failed: {response.status_code} - {response.text}", "ERROR")
                return False
                
        except Exception as e:
            self.log(f"❌ Analysis history error: {str(e)}", "ERROR")
            return False
    
    def test_pdf_generation_turkish(self):
        """CRITICAL TEST: PDF generation with Turkish characters"""
        self.log("🔥 CRITICAL TEST: PDF generation with Turkish characters...")
        
        if not self.analysis_id:
            self.log("❌ No analysis ID available for PDF test", "ERROR")
            return False
        
        try:
            # First upgrade to standard package to access PDF feature
            upgrade_response = self.session.post(f"{API_URL}/upgrade-package/standard")
            if upgrade_response.status_code == 200:
                self.log("✅ Upgraded to standard package for PDF access")
            
            # Request PDF generation
            response = self.session.get(f"{API_URL}/analysis/{self.analysis_id}/pdf")
            
            if response.status_code == 200:
                # Check if we got PDF content
                content_type = response.headers.get('content-type', '')
                if 'application/pdf' in content_type:
                    pdf_size = len(response.content)
                    self.log(f"✅ PDF generated successfully")
                    self.log(f"PDF size: {pdf_size} bytes")
                    
                    # Save PDF for manual inspection
                    with open('/app/test_turkish_pdf.pdf', 'wb') as f:
                        f.write(response.content)
                    self.log("✅ PDF saved as /app/test_turkish_pdf.pdf for inspection")
                    
                    # Check Content-Disposition header for Turkish filename
                    content_disposition = response.headers.get('content-disposition', '')
                    self.log(f"Content-Disposition: {content_disposition}")
                    
                    return True
                else:
                    self.log(f"❌ PDF generation failed - wrong content type: {content_type}", "ERROR")
                    self.log(f"Response: {response.text[:500]}", "ERROR")
                    return False
            else:
                self.log(f"❌ PDF generation failed: {response.status_code} - {response.text}", "ERROR")
                return False
                
        except Exception as e:
            self.log(f"❌ PDF generation error: {str(e)}", "ERROR")
            return False
    
    def test_admin_product_recommendations(self):
        """Test admin panel product management"""
        self.log("Testing admin product recommendations...")
        
        # Test creating a product with Turkish description
        turkish_product = {
            "name": "Türk Gülü Nemlendirici",
            "description": "Türk gülü özü içeren, cildi besleyen ve nemlendiren krem. Kuru ciltler için özel formül.",
            "skin_types": ["dry", "normal"],
            "category": "moisturizer",
            "brand": "Türk Kozmetik",
            "price_range": "₺150-200",
            "ingredients": ["Türk Gülü Özü", "Hyaluronik Asit", "Şea Yağı"],
            "benefits": ["Yoğun nemlendirme", "Doğal gül kokusu", "Hassas ciltler için uygun"],
            "usage_instructions": "Temizlenmiş cilde sabah ve akşam nazikçe uygulayın."
        }
        
        try:
            response = self.session.post(f"{API_URL}/admin/recommendations", json=turkish_product)
            
            if response.status_code == 200:
                data = response.json()
                self.log(f"✅ Turkish product created successfully")
                self.log(f"Product ID: {data.get('id')}")
                return True
            elif response.status_code == 403:
                self.log("ℹ️ Admin access required for product management (expected)")
                return True  # This is expected behavior
            else:
                self.log(f"❌ Product creation failed: {response.status_code} - {response.text}", "ERROR")
                return False
                
        except Exception as e:
            self.log(f"❌ Product creation error: {str(e)}", "ERROR")
            return False
    
    def test_me_endpoint(self):
        """Test /me endpoint for user info"""
        self.log("Testing /me endpoint...")
        
        try:
            response = self.session.get(f"{API_URL}/me")
            
            if response.status_code == 200:
                data = response.json()
                self.log(f"✅ User info retrieved successfully")
                self.log(f"User name: {data.get('full_name')}")
                self.log(f"Email: {data.get('email')}")
                
                # Check for MongoDB ObjectId serialization issues
                if '_id' in data:
                    self.log("❌ MongoDB ObjectId found in response - serialization issue", "ERROR")
                    return False
                else:
                    self.log("✅ No MongoDB ObjectId serialization issues")
                
                return True
            else:
                self.log(f"❌ /me endpoint failed: {response.status_code} - {response.text}", "ERROR")
                return False
                
        except Exception as e:
            self.log(f"❌ /me endpoint error: {str(e)}", "ERROR")
            return False
    
    def run_comprehensive_test(self):
        """Run all tests in sequence"""
        self.log("🚀 Starting DermaVision AI Backend Comprehensive Testing")
        self.log(f"Backend URL: {BASE_URL}")
        self.log(f"API URL: {API_URL}")
        
        results = {}
        
        # Test 1: User Registration with Turkish characters (or login if exists)
        results['registration'] = self.test_user_registration_turkish()
        if not results['registration']:
            # Try login if registration failed (user might already exist)
            self.log("Registration failed, trying login...")
            results['registration'] = self.test_login_turkish()
        
        # Test 2: Dashboard data
        if results['registration']:
            results['dashboard'] = self.test_dashboard_data()
        
        # Test 3: User info endpoint
        if results['registration']:
            results['me_endpoint'] = self.test_me_endpoint()
        
        # Test 4: Skin analysis
        if results['registration']:
            results['skin_analysis'] = self.test_skin_analysis()
        
        # Test 5: Analysis history
        if results['registration']:
            results['analysis_history'] = self.test_analysis_history()
        
        # Test 6: CRITICAL - PDF generation with Turkish characters
        if results['registration'] and results.get('skin_analysis'):
            results['pdf_generation'] = self.test_pdf_generation_turkish()
        
        # Test 7: Admin product management
        if results['registration']:
            results['admin_products'] = self.test_admin_product_recommendations()
        
        # Summary
        self.log("\n" + "="*60)
        self.log("🏁 TEST SUMMARY")
        self.log("="*60)
        
        passed = 0
        total = len(results)
        
        for test_name, result in results.items():
            status = "✅ PASS" if result else "❌ FAIL"
            self.log(f"{test_name.upper()}: {status}")
            if result:
                passed += 1
        
        self.log(f"\nOverall: {passed}/{total} tests passed")
        
        if not results.get('pdf_generation'):
            self.log("\n🔥 CRITICAL: PDF generation with Turkish characters FAILED!")
            self.log("This is the main issue that needs to be fixed.")
        
        return results

if __name__ == "__main__":
    tester = DermaVisionTester()
    results = tester.run_comprehensive_test()